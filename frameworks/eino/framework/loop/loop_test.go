package loop_test

import (
	"context"
	"encoding/json"
	"fmt"
	"strings"
	"testing"

	"github.com/cloudwego/eino/schema"

	"github.com/puppylpg/agent-runtimes/frameworks/eino/framework/loop"
	"github.com/puppylpg/agent-runtimes/frameworks/eino/internal/check"
	"github.com/puppylpg/agent-runtimes/frameworks/eino/internal/deepseek"
	"github.com/puppylpg/agent-runtimes/frameworks/eino/internal/orderdemo"
)

// 第一轮模型发出四个调用。第二轮只有收到原始调用和四条正确配对的结果才会成功。
func TestRunPairsCallsAndLimitsModelTurns(t *testing.T) {
	orders, scenario, err := orderdemo.Load("../../../../shared")
	if err != nil {
		t.Fatal(err)
	}
	orderTool, err := orderdemo.NewTool(orders)
	if err != nil {
		t.Fatal(err)
	}
	server := check.NewServer(orders)
	defer server.Close()
	ctx := context.Background()
	chat, closeIdle, err := deepseek.NewModel(ctx, deepseek.Config{
		APIKey: "offline-fixture", BaseURL: server.URL + "/v1", Model: "offline-fixture",
	})
	if err != nil {
		t.Fatal(err)
	}
	defer closeIdle()

	for _, turns := range []int{1, 2} {
		t.Run(fmt.Sprintf("maxTurns=%d", turns), func(t *testing.T) {
			count := 0
			record := func(call schema.ToolCall, result string) {
				count++
				if call.ID != fmt.Sprintf("call_%d", count) || !json.Valid([]byte(result)) {
					t.Errorf("unexpected call %q result %q", call.ID, result)
				}
			}
			answer, err := loop.Run(ctx, chat, orderTool, scenario.SystemPrompt, scenario.DefaultPrompt, turns, record)
			if count != 4 {
				t.Fatalf("expected four tool calls, got %d (err=%v)", count, err)
			}
			if turns == 1 {
				if err == nil || !strings.Contains(err.Error(), "上限") || answer != "" {
					t.Fatalf("expected turn limit before final answer, got %q, %v", answer, err)
				}
			} else if err != nil || !strings.Contains(answer, "428 元") {
				t.Fatalf("expected total from both orders, got %q, %v", answer, err)
			}
		})
	}
}
