package agent_test

import (
	"context"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"github.com/puppylpg/agent-runtimes/frameworks/eino/internal/deepseek"
	"github.com/puppylpg/agent-runtimes/frameworks/eino/internal/orderdemo"
	"github.com/puppylpg/agent-runtimes/frameworks/eino/preset/agent"
)

// 检查 ADK 传出的完整事件，防止把截断的金额当成正常答案。
func TestRunRejectsTruncatedAnswer(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		io.WriteString(w, `{"id":"offline","object":"chat.completion","choices":[{"index":0,"message":{"role":"assistant","content":"两笔合计 42"},"finish_reason":"length"}]}`)
	}))
	defer server.Close()
	ctx := context.Background()
	chat, closeIdle, err := deepseek.NewModel(ctx, deepseek.Config{
		APIKey: "offline-fixture", BaseURL: server.URL + "/v1", Model: "offline-fixture",
	})
	if err != nil {
		t.Fatal(err)
	}
	defer closeIdle()
	orderTool, err := orderdemo.NewTool(nil)
	if err != nil {
		t.Fatal(err)
	}
	answer, err := agent.Run(ctx, chat, orderTool, "查询订单", "合计多少钱？", io.Discard)
	if err == nil || !strings.Contains(err.Error(), "length") || answer != "" {
		t.Fatalf("expected truncation error with no answer, got %q, %v", answer, err)
	}
}
