package main

import (
	"context"
	"fmt"
	"io"
	"net/http"
	"strings"
	"time"

	"github.com/puppylpg/agent-runtimes/frameworks/eino/internal/deepseek"
	"github.com/cloudwego/eino-ext/components/model/openai"
	"github.com/cloudwego/eino/adk"
	"github.com/cloudwego/eino/components/tool"
	"github.com/cloudwego/eino/compose"
	"github.com/cloudwego/eino/schema"
)

// runOrderAgent 将系统指令、用户问题分开传递。更换命令行问题时，订单查询规则保持不变。
func runOrderAgent(ctx context.Context, config deepseek.Config, instruction, prompt string, orderTool tool.BaseTool, out io.Writer) error {
	// 1. 接入模型。openai 包提供 Chat Completions 协议适配，BaseURL 指向 DeepSeek。
	// 每次 HTTP 请求最多等待 60 秒，多次请求仍要遵守外层 ctx 的总时限。
	transport := &http.Transport{Proxy: http.ProxyFromEnvironment, ForceAttemptHTTP2: true}
	defer transport.CloseIdleConnections()
	chatModel, err := openai.NewChatModel(ctx, &openai.ChatModelConfig{
		APIKey: config.APIKey, BaseURL: config.BaseURL, Model: config.Model,
		// 通过 ExtraFields 传入 DeepSeek 扩展参数。关闭思考模式后，
		// 工具执行完再请求模型时无需额外回传 reasoning_content。
		ExtraFields: map[string]any{"thinking": map[string]string{"type": "disabled"}},
		HTTPClient:  &http.Client{Transport: transport, Timeout: 60 * time.Second},
	})
	if err != nil {
		return fmt.Errorf("创建 ChatModel: %w", err)
	}
	// 2. 组装 Agent。模型看到工具的名称、描述和参数 schema，工具节点持有可执行的 Go 函数。
	// MaxIterations 限制模型生成的轮数。同一轮可以请求多次 get_order，例如分别查两笔订单。
	agent, err := adk.NewChatModelAgent(ctx, &adk.ChatModelAgentConfig{
		Name: "order_assistant", Description: "查询虚构的演示订单",
		Instruction: instruction, Model: chatModel, MaxIterations: 6,
		ToolsConfig: adk.ToolsConfig{ToolsNodeConfig: compose.ToolsNodeConfig{
			Tools: []tool.BaseTool{orderTool},
		}},
	})
	if err != nil {
		return fmt.Errorf("创建 Agent: %w", err)
	}

	// 3. Runner 启动 ChatModelAgent。Agent 会执行模型请求的工具，再把结果发给模型。
	// 关闭流式输出后仍能逐个读取事件，每条消息包含完整内容，无需自行拼接 token。
	runner := adk.NewRunner(ctx, adk.RunnerConfig{Agent: agent, EnableStreaming: false})
	events := runner.Query(ctx, prompt)
	finalAnswer := ""
	for {
		event, ok := events.Next()
		if !ok {
			break
		}
		if event.Err != nil {
			if ctx.Err() != nil {
				return ctx.Err()
			}
			return fmt.Errorf("Agent 执行失败: %w", event.Err)
		}
		// 有些事件只携带动作等控制信息。这里仅处理包含消息的事件。
		if event.Output == nil || event.Output.MessageOutput == nil {
			continue
		}
		message, err := event.Output.MessageOutput.GetMessage()
		if err != nil {
			return fmt.Errorf("读取 Agent 消息: %w", err)
		}
		if message == nil {
			continue
		}
		switch message.Role {
		case schema.Assistant:
			// Assistant 消息既可能要求调用工具，也可能直接给答案。
			// 此处只展示调用参数，重复执行工具会让同一条请求产生两次业务操作。
			for _, call := range message.ToolCalls {
				fmt.Fprintf(out, "[调用工具] %s %s\n", call.Function.Name, call.Function.Arguments)
			}
			if len(message.ToolCalls) == 0 {
				finalAnswer = strings.TrimSpace(message.Content)
			}
		case schema.Tool:
			// 这是工具返回给模型的原始 JSON。模型读完后可以继续查其他订单，也可以给出总结。
			fmt.Fprintf(out, "[工具结果] %s\n", message.Content)
		}
	}
	if ctx.Err() != nil {
		return ctx.Err()
	}
	if finalAnswer == "" {
		return fmt.Errorf("Agent 已结束，但没有返回最终回答")
	}
	fmt.Fprintf(out, "\n[最终回答]\n%s\n", finalAnswer)
	return nil
}
