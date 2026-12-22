package check

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"strings"

	"github.com/puppylpg/agent-runtimes/frameworks/eino/internal/orderdemo"
	"github.com/puppylpg/agent-runtimes/frameworks/eino/ordersdk"
)

// SDK 用本机 HTTP 服务模拟两轮 Chat Completions 响应。
// 从 ordersdk.Client 到 Eino 的工具调度都走真实代码，只有模型的决策由测试预设。
func SDK(ctx context.Context, sharedDir string, out io.Writer) error {
	orders, scenario, err := orderdemo.Load(sharedDir)
	if err != nil {
		return err
	}
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/v1/chat/completions" {
			http.Error(w, "unexpected path", http.StatusNotFound)
			return
		}
		var request struct {
			Model    string
			Thinking struct{ Type string }
			Messages []struct {
				Role       string `json:"role"`
				Content    string `json:"content"`
				ToolCallID string `json:"tool_call_id"`
			} `json:"messages"`
			Tools []struct {
				Function struct{ Name string } `json:"function"`
			} `json:"tools"`
		}
		if err := json.NewDecoder(r.Body).Decode(&request); err != nil {
			http.Error(w, err.Error(), http.StatusBadRequest)
			return
		}
		if request.Model != "offline-fixture" || request.Thinking.Type != "disabled" || r.Header.Get("Authorization") != "Bearer offline-fixture" {
			http.Error(w, "unexpected DeepSeek configuration", http.StatusBadRequest)
			return
		}
		if len(request.Tools) != 1 || request.Tools[0].Function.Name != "get_order" {
			http.Error(w, "expected get_order only", http.StatusBadRequest)
			return
		}
		// 通过下一次请求的 messages 检查框架是否把查询结果送回了模型。
		// 消息中的 tool_call_id 应与上一轮发出的调用 ID 一一对应。
		results := make(map[string]orderdemo.OrderResult)
		for _, message := range request.Messages {
			if message.Role == "tool" {
				var result orderdemo.OrderResult
				if err := json.Unmarshal([]byte(message.Content), &result); err != nil {
					http.Error(w, err.Error(), http.StatusBadRequest)
					return
				}
				results[message.ToolCallID] = result
			}
		}
		message := map[string]any{"role": "assistant"}
		finishReason := "stop"
		if len(results) == 0 {
			// 第一轮发出四次调用。在本例中借用订单号作为调用 ID，便于第二轮核对。
			// 实际模型通常会分配自己的 ID，SDK 应将它视为独立标识。
			calls := make([]map[string]any, 0, 4)
			for _, id := range []string{"DEMO-1001", "DEMO-1002", "DEMO-9999", "invalid"} {
				args, _ := json.Marshal(orderdemo.GetOrderInput{OrderID: id})
				calls = append(calls, map[string]any{
					"id": id, "type": "function",
					"function": map[string]any{"name": "get_order", "arguments": string(args)},
				})
			}
			message["tool_calls"] = calls
			finishReason = "tool_calls"
		} else {
			total := 0
			for _, id := range []string{"DEMO-1001", "DEMO-1002"} {
				result := results[id]
				if !result.IsDemo || result.Order == nil || *result.Order != orders[id] {
					http.Error(w, "unexpected order result", http.StatusBadRequest)
					return
				}
				total += result.TotalAmountCents
			}
			if len(results) != 4 || results["DEMO-9999"].Error != "ORDER_NOT_FOUND" || results["invalid"].Error != "INVALID_ORDER_ID" {
				http.Error(w, "unexpected business error result", http.StatusBadRequest)
				return
			}
			// 第二轮根据实际工具结果计算金额，返回一条没有 tool_calls 的最终回答。
			message["content"] = fmt.Sprintf("两笔演示订单合计 %g 元。", float64(total)/100)
		}
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(map[string]any{
			"id": "offline-response", "object": "chat.completion", "model": "offline-fixture",
			"choices": []any{map[string]any{"index": 0, "message": message, "finish_reason": finishReason}},
		})
	}))
	defer server.Close()

	client, err := ordersdk.New(ordersdk.Config{
		APIKey: "offline-fixture", BaseURL: server.URL + "/v1", Model: "offline-fixture", SharedDir: sharedDir,
	})
	if err != nil {
		return err
	}
	response, err := client.Run(ctx, ordersdk.Request{})
	if err != nil {
		return err
	}
	// 服务端已验证模型收到的消息，这里再从业务端验证 SDK 转换后的记录和回答。
	if len(response.ToolCalls) != 4 {
		return fmt.Errorf("SDK 没有返回四次工具调用记录")
	}
	for _, call := range response.ToolCalls {
		if call.Name != "get_order" || !json.Valid([]byte(call.Arguments)) || !json.Valid([]byte(call.Result)) {
			return fmt.Errorf("SDK 工具记录缺少参数或结果")
		}
	}
	if !strings.Contains(response.Answer, fmt.Sprintf("%g 元", float64(scenario.ExpectedTotalAmountCents)/100)) {
		return fmt.Errorf("SDK 最终答案与共享金额不一致")
	}
	fmt.Fprintf(out, "[SDK 消费者检查通过] 离线模拟模型响应 → 实际 Eino 循环 → get_order → SDK Response；%s\n未调用真实模型。\n", response.Answer)
	return nil
}
