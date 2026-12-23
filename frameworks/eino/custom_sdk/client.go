// Package customsdk 示范如何用 Eino 组件手写循环，再封装为订单查询 SDK。
// 对外只暴露业务配置、问题和结果。调用方可以参考 demo/app/app.go。
package customsdk

import (
	"context"
	"fmt"
	"net/url"
	"strings"
	"time"

	"github.com/cloudwego/eino/schema"

	"github.com/puppylpg/agent-runtimes/frameworks/eino/framework/loop"
	"github.com/puppylpg/agent-runtimes/frameworks/eino/internal/deepseek"
	"github.com/puppylpg/agent-runtimes/frameworks/eino/internal/orderdemo"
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

// ToolCall 保存一次调用的参数和结果。ID 区分同一工具的多次调用。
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

// Client 持有配置和只读订单快照。每次 Run 组装独立的模型与消息历史。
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
			return nil, fmt.Errorf("customsdk: Config.%s 不能为空", field.name)
		}
	}
	endpoint, err := url.Parse(config.BaseURL)
	if err != nil || endpoint.Host == "" || (endpoint.Scheme != "http" && endpoint.Scheme != "https") {
		return nil, fmt.Errorf("customsdk: BaseURL 必须是 HTTP(S) API 根地址")
	}
	if config.MaxTurns < 0 || config.Timeout < 0 {
		return nil, fmt.Errorf("customsdk: MaxTurns 和 Timeout 不能为负数")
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
	// 与 framework 命令共用工具和手写循环。业务方只传问题，无需处理 Eino 消息。
	orderTool, err := orderdemo.NewTool(c.orders)
	if err != nil {
		return response, fmt.Errorf("customsdk: 创建工具: %w", err)
	}
	chat, closeIdle, err := deepseek.NewModel(ctx, deepseek.Config{
		APIKey: c.config.APIKey, BaseURL: c.config.BaseURL, Model: c.config.Model,
	})
	if err != nil {
		return response, fmt.Errorf("customsdk: 创建模型: %w", err)
	}
	defer closeIdle()

	// 一次工具调用完成后立即记录结果。下一轮即使失败，已有的记录也能返回给调用方。
	record := func(call schema.ToolCall, result string) {
		response.ToolCalls = append(response.ToolCalls, ToolCall{
			ID: call.ID, Name: call.Function.Name, Arguments: call.Function.Arguments, Result: result,
		})
	}
	answer, err := loop.Run(ctx, chat, orderTool, c.scenario.SystemPrompt, prompt, c.config.MaxTurns, record)
	if ctx.Err() != nil {
		return response, ctx.Err()
	}
	if err != nil {
		return response, fmt.Errorf("customsdk: %w", err)
	}
	response.Answer = answer
	return response, nil
}
