package deepseek

import (
	"context"
	"net/http"
	"time"

	"github.com/cloudwego/eino-ext/components/model/openai"
)

// NewModel 给手写循环和 ADK 提供同一款 Chat Completions 适配器。
// 同一次问答复用连接，调用方在问答结束时调用返回的清理函数。
func NewModel(ctx context.Context, config Config) (*openai.ChatModel, func(), error) {
	transport := &http.Transport{Proxy: http.ProxyFromEnvironment, ForceAttemptHTTP2: true}
	chat, err := openai.NewChatModel(ctx, &openai.ChatModelConfig{
		APIKey: config.APIKey, BaseURL: config.BaseURL, Model: config.Model,
		// 关闭思考模式，DeepSeek 在后续请求中不要求回传 reasoning_content。
		ExtraFields: map[string]any{"thinking": map[string]string{"type": "disabled"}},
		HTTPClient:  &http.Client{Transport: transport, Timeout: 60 * time.Second},
	})
	return chat, transport.CloseIdleConnections, err
}
