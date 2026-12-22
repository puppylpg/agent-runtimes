// Package ordersdk 示范如何用 Eino ADK 封装订单查询 SDK。
// 对外只暴露业务配置、问题和结果。调用方可以参考 examples/sdk/main.go。
package ordersdk

import (
	"context"
	"fmt"
	"net/http"
	"net/url"
	"strings"
	"time"

	"github.com/puppylpg/agent-runtimes/frameworks/eino/internal/orderdemo"
	"github.com/cloudwego/eino-ext/components/model/openai"
	"github.com/cloudwego/eino/adk"
	"github.com/cloudwego/eino/components/tool"
	"github.com/cloudwego/eino/compose"
	"github.com/cloudwego/eino/schema"
)

// Config 由业务应用提供。库通过参数获取模型配置和共享数据目录。
type Config struct {
	APIKey    string
	BaseURL   string
	Model     string
	SharedDir string
	MaxTurns  int           // 单次 Run 的模型生成轮数上限，0 使用默认值 6。
	Timeout   time.Duration // 单次 Run 的总时限，0 使用默认值 3 分钟。
}

// Request 对应一次独立提问。多轮模型与工具交互由 SDK 管理。
type Request struct {
	Prompt string // 空字符串使用共享场景中的默认任务。
}

// ToolCall 将两个框架事件合成一条记录。ID 区分同一工具的多次调用。
type ToolCall struct {
	ID        string
	Name      string
	Arguments string // 模型生成的 JSON 参数。
	Result    string // 工具返回的 JSON。
}

// Response 同时提供给用户的回答和便于核对的工具调用记录。
type Response struct {
	Answer    string
	ToolCalls []ToolCall
}

// Client 持有配置和只读订单快照。每次 Run 组装独立的 Agent 与请求上下文。
type Client struct {
	config   Config
	orders   map[string]orderdemo.Order
	scenario orderdemo.Scenario
}

// New 校验配置并加载共享数据，不会发送模型请求。
func New(config Config) (*Client, error) {
	for _, field := range []struct{ name, value string }{
		{"APIKey", config.APIKey}, {"BaseURL", config.BaseURL},
		{"Model", config.Model}, {"SharedDir", config.SharedDir},
	} {
		if strings.TrimSpace(field.value) == "" {
			return nil, fmt.Errorf("ordersdk: Config.%s 不能为空", field.name)
		}
	}
	endpoint, err := url.Parse(config.BaseURL)
	if err != nil || endpoint.Host == "" || (endpoint.Scheme != "http" && endpoint.Scheme != "https") {
		return nil, fmt.Errorf("ordersdk: BaseURL 必须是 HTTP(S) API 根地址")
	}
	if config.MaxTurns < 0 || config.Timeout < 0 {
		return nil, fmt.Errorf("ordersdk: MaxTurns 和 Timeout 不能为负数")
	}
	if config.MaxTurns == 0 {
		config.MaxTurns = 6
	}
	if config.Timeout == 0 {
		config.Timeout = 3 * time.Minute
	}
	// 订单快照在创建 Client 时读取一次。文件后续发生变化时，重新 New 即可加载新数据。
	orders, scenario, err := orderdemo.Load(config.SharedDir)
	if err != nil {
		return nil, err
	}
	return &Client{config: config, orders: orders, scenario: scenario}, nil
}

// Run 封装框架组装、循环执行、超时和结果转换。
// 发生错误时可能已记录部分工具调用，调用方应先检查 error 再使用 Answer。
func (c *Client) Run(ctx context.Context, request Request) (Response, error) {
	var response Response
	// 如果调用方的截止时间更早，WithTimeout 会沿用较短的期限。已取消的请求直接返回。
	ctx, cancel := context.WithTimeout(ctx, c.config.Timeout)
	defer cancel()
	if err := ctx.Err(); err != nil {
		return response, err
	}
	prompt := strings.TrimSpace(request.Prompt)
	if prompt == "" {
		prompt = c.scenario.DefaultPrompt
	}
	// 以下组装步骤与直接入口的 agent.go 对应。每次 Run 都重新创建工具和 Agent，
	// 同一个 Client 上的两次提问共享订单数据，各自拥有独立的消息历史。
	orderTool, err := orderdemo.NewTool(c.orders)
	if err != nil {
		return response, fmt.Errorf("ordersdk: 创建工具: %w", err)
	}
	// 同一次 Run 内的模型请求可以复用连接。结束时释放空闲连接，无需调用方 Close。
	transport := &http.Transport{Proxy: http.ProxyFromEnvironment, ForceAttemptHTTP2: true}
	defer transport.CloseIdleConnections()
	model, err := openai.NewChatModel(ctx, &openai.ChatModelConfig{
		APIKey: c.config.APIKey, BaseURL: c.config.BaseURL, Model: c.config.Model,
		ExtraFields: map[string]any{"thinking": map[string]string{"type": "disabled"}},
		HTTPClient:  &http.Client{Transport: transport, Timeout: 60 * time.Second},
	})
	if err != nil {
		return response, fmt.Errorf("ordersdk: 创建模型: %w", err)
	}
	agent, err := adk.NewChatModelAgent(ctx, &adk.ChatModelAgentConfig{
		Name: "order_assistant", Description: "查询虚构的演示订单",
		Instruction: c.scenario.SystemPrompt, Model: model, MaxIterations: c.config.MaxTurns,
		ToolsConfig: adk.ToolsConfig{ToolsNodeConfig: compose.ToolsNodeConfig{
			Tools: []tool.BaseTool{orderTool},
		}},
	})
	if err != nil {
		return response, fmt.Errorf("ordersdk: 创建 Agent: %w", err)
	}
	runner := adk.NewRunner(ctx, adk.RunnerConfig{Agent: agent, EnableStreaming: false})
	events := runner.Query(ctx, prompt)
	// 同一轮可能两次请求 get_order，结果也可能乱序返回。用调用 ID 找回对应的切片下标，
	// 这样既能配对参数和结果，又能保留模型发出请求时的顺序。
	calls := make(map[string]int)
	for {
		event, ok := events.Next()
		if !ok {
			break
		}
		if event.Err != nil {
			// 优先保留取消或超时原因，让业务方可用 errors.Is 判断是否应停止等待。
			if ctx.Err() != nil {
				return response, ctx.Err()
			}
			return response, fmt.Errorf("ordersdk: Agent 执行失败: %w", event.Err)
		}
		if event.Output == nil || event.Output.MessageOutput == nil {
			continue
		}
		message, err := event.Output.MessageOutput.GetMessage()
		if err != nil {
			return response, fmt.Errorf("ordersdk: 读取消息: %w", err)
		}
		if message == nil {
			continue
		}
		switch message.Role {
		case schema.Assistant:
			for _, call := range message.ToolCalls {
				calls[call.ID] = len(response.ToolCalls)
				response.ToolCalls = append(response.ToolCalls, ToolCall{
					ID: call.ID, Name: call.Function.Name, Arguments: call.Function.Arguments,
				})
			}
			// 带工具请求的消息可能也有说明文字。仅将不再请求工具的回答作为候选答案。
			if len(message.ToolCalls) == 0 {
				response.Answer = strings.TrimSpace(message.Content)
			}
		case schema.Tool:
			index, ok := calls[message.ToolCallID]
			if !ok {
				return response, fmt.Errorf("ordersdk: 工具结果缺少对应调用 %q", message.ToolCallID)
			}
			response.ToolCalls[index].Result = message.Content
		}
	}
	if ctx.Err() != nil {
		return response, ctx.Err()
	}
	if response.Answer == "" {
		return response, fmt.Errorf("ordersdk: Agent 已结束，但没有返回最终回答")
	}
	return response, nil
}
