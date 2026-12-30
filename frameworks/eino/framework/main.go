// go run ./framework 使用底层模型与工具，自己管理消息历史和停止条件。
package main

import (
	"context"
	"fmt"
	"io"

	"github.com/cloudwego/eino/components/model"
	"github.com/cloudwego/eino/components/tool"
	"github.com/cloudwego/eino/schema"

	"github.com/puppylpg/agent-runtimes/frameworks/eino/framework/loop"
	"github.com/puppylpg/agent-runtimes/shared/eino/direct"
)

func main() {
	direct.Main("frameworks/eino", "./framework", run)
}

func run(ctx context.Context, chat model.ToolCallingChatModel, orderTool tool.InvokableTool,
	instruction, prompt string, out io.Writer,
) (string, error) {
	return loop.Run(ctx, chat, orderTool, instruction, prompt, 6, func(call schema.ToolCall, result string) {
		fmt.Fprintf(out, "[调用工具] %s %s\n[工具结果] %s\n", call.Function.Name, call.Function.Arguments, result)
	})
}
