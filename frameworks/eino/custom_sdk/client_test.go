// 使用外部测试包，从业务调用方的角度验证公开接口，不依赖 Client 的私有字段。
package customsdk_test

import (
	"context"
	"errors"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"github.com/puppylpg/agent-runtimes/frameworks/eino/custom_sdk"
)

func config(baseURL string) customsdk.Config {
	return customsdk.Config{
		APIKey: "offline-fixture", BaseURL: baseURL + "/v1", Model: "offline-fixture",
		SharedDir: "../../../shared", Timeout: time.Second,
	}
}

func TestNewRequiresExplicitSharedDir(t *testing.T) {
	cfg := config("http://127.0.0.1")
	cfg.SharedDir = ""
	if _, err := customsdk.New(cfg); err == nil || !strings.Contains(err.Error(), "SharedDir") {
		t.Fatalf("expected SharedDir validation, got %v", err)
	}
}

func TestRunRejectsModelFailureAndIncompleteAnswers(t *testing.T) {
	// 用本机 HTTP 服务覆盖两层失败。服务端拒绝请求时应保留原因，
	// 即使 HTTP 成功，空白或截断的回答也不能算作成功。
	for _, tc := range []struct {
		name, body, wantError string
		status                int
	}{
		{"model error", `{"error":{"message":"offline rejection","type":"invalid_request_error","code":"invalid_api_key"}}`, "offline rejection", http.StatusUnauthorized},
		{"empty answer", `{"id":"offline","object":"chat.completion","choices":[{"index":0,"message":{"role":"assistant","content":"  "},"finish_reason":"stop"}]}`, "没有返回最终回答", http.StatusOK},
		{"truncated answer", `{"id":"offline","object":"chat.completion","choices":[{"index":0,"message":{"role":"assistant","content":"两笔合计 42"},"finish_reason":"length"}]}`, "length", http.StatusOK},
	} {
		t.Run(tc.name, func(t *testing.T) {
			server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				w.Header().Set("Content-Type", "application/json")
				w.WriteHeader(tc.status)
				_, _ = w.Write([]byte(tc.body))
			}))
			defer server.Close()
			client, err := customsdk.New(config(server.URL))
			if err != nil {
				t.Fatal(err)
			}
			response, err := client.Run(context.Background(), customsdk.Request{})
			if err == nil || !strings.Contains(err.Error(), tc.wantError) || response.Answer != "" {
				t.Fatalf("expected %q with no answer, got %q, %v", tc.wantError, response.Answer, err)
			}
		})
	}
}

func TestRunPreservesCancellationAndDeadline(t *testing.T) {
	// 故意让响应慢于 SDK 的 20 毫秒时限，以便区分执行中超时与调用前主动取消。
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		select {
		case <-r.Context().Done():
		case <-time.After(200 * time.Millisecond):
		}
	}))
	defer server.Close()
	cfg := config(server.URL)
	cfg.Timeout = 20 * time.Millisecond
	client, err := customsdk.New(cfg)
	if err != nil {
		t.Fatal(err)
	}
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	if _, err := client.Run(ctx, customsdk.Request{}); !errors.Is(err, context.Canceled) {
		t.Fatalf("expected context.Canceled, got %v", err)
	}
	if _, err := client.Run(context.Background(), customsdk.Request{}); !errors.Is(err, context.DeadlineExceeded) {
		t.Fatalf("expected context.DeadlineExceeded, got %v", err)
	}
}
