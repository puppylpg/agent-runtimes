// Package loop 用 Eino 的模型、消息和工具接口手写订单助手的 Agent Loop。
// 命令行和 customsdk 共用这段代码，各自决定怎样展示或记录工具调用。
package loop

import (
	"context"
	"fmt"
	"strings"

	"github.com/cloudwego/eino/components/model"
	"github.com/cloudwego/eino/components/tool"
	"github.com/cloudwego/eino/schema"
)

// Run 每次从一份新历史开始。maxTurns 统计模型生成次数，单轮可以查多笔订单。
func Run(ctx context.Context, chat model.ToolCallingChatModel, orderTool tool.InvokableTool,
	instruction, prompt string, maxTurns int, onTool func(schema.ToolCall, string),
) (string, error) {
	// 模型只看到工具的名称、描述和参数定义。真正的 Go 函数留在本地。
	info, err := orderTool.Info(ctx)
	if err != nil {
		return "", err
	}
	bound, err := chat.WithTools([]*schema.ToolInfo{info})
	if err != nil {
		return "", fmt.Errorf("绑定订单工具: %w", err)
	}
	history := []*schema.Message{schema.SystemMessage(instruction), schema.UserMessage(prompt)}
	for turn := 1; turn <= maxTurns; turn++ {
		if err := ctx.Err(); err != nil {
			return "", err
		}
		reply, err := bound.Generate(ctx, history)
		if err != nil {
			return "", fmt.Errorf("第 %d 轮模型请求: %w", turn, err)
		}
		if reply == nil || reply.Role != schema.Assistant {
			return "", fmt.Errorf("第 %d 轮缺少 assistant 消息", turn)
		}
		// 截断可能发生在金额中间，也可能发生在工具参数中。两种情况都应停下。
		if reply.ResponseMeta != nil && reply.ResponseMeta.FinishReason == "length" {
			return "", fmt.Errorf("第 %d 轮模型输出被截断（finish_reason=length）", turn)
		}
		// 有工具调用时的文本可能只是“正在查询”，等模型停止调用后再返回。
		if len(reply.ToolCalls) == 0 {
			answer := strings.TrimSpace(reply.Content)
			if answer == "" {
				return "", fmt.Errorf("Agent 已结束，但没有返回最终回答")
			}
			return answer, nil
		}

		// 先保留模型一次发出的所有调用，再依次追加结果。两次 get_order 同名，
		// 需要按模型给出的调用 ID 配对，不能靠函数名或订单号配对。
		history = append(history, reply)
		seen := make(map[string]bool)
		for _, call := range reply.ToolCalls {
			if err := ctx.Err(); err != nil {
				return "", err
			}
			if call.Function.Name != info.Name {
				return "", fmt.Errorf("未注册的工具 %q", call.Function.Name)
			}
			if call.ID == "" || seen[call.ID] {
				return "", fmt.Errorf("第 %d 轮的工具调用 ID 为空或重复: %q", turn, call.ID)
			}
			seen[call.ID] = true
			result, err := orderTool.InvokableRun(ctx, call.Function.Arguments)
			if err != nil {
				return "", fmt.Errorf("执行 %s: %w", info.Name, err)
			}
			history = append(history, schema.ToolMessage(result, call.ID, schema.WithToolName(info.Name)))
			if onTool != nil {
				onTool(call, result)
			}
		}
	}
	return "", fmt.Errorf("已达到 %d 轮模型调用上限，未获得最终回答", maxTurns)
}
