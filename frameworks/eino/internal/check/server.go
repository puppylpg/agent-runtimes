package check

import (
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"

	"github.com/puppylpg/agent-runtimes/frameworks/eino/internal/orderdemo"
)

// NewServer 模拟两轮 Chat Completions。三个入口都使用真实的 Eino 模型适配器和订单工具。
func NewServer(orders map[string]orderdemo.Order) *httptest.Server {
	// 同一个函数被调用四次。调用 ID 与订单号无关，用于检验结果回填是否准确。
	ids := []string{"DEMO-1001", "DEMO-1002", "DEMO-9999", "invalid"}
	return httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/v1/chat/completions" {
			http.Error(w, "unexpected path", http.StatusNotFound)
			return
		}
		var request struct {
			Model    string
			Thinking struct{ Type string }
			Messages []struct {
				Role       string                `json:"role"`
				Content    string                `json:"content"`
				ToolCallID string                `json:"tool_call_id"`
				ToolCalls  []struct{ ID string } `json:"tool_calls"`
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
		var requested []string
		for _, message := range request.Messages {
			if message.Role == "assistant" {
				for _, call := range message.ToolCalls {
					requested = append(requested, call.ID)
				}
			}
			if message.Role == "tool" {
				var result orderdemo.OrderResult
				if err := json.Unmarshal([]byte(message.Content), &result); err != nil {
					http.Error(w, err.Error(), http.StatusBadRequest)
					return
				}
				if _, found := results[message.ToolCallID]; found {
					http.Error(w, "duplicate tool result", http.StatusBadRequest)
					return
				}
				results[message.ToolCallID] = result
			}
		}
		message := map[string]any{"role": "assistant"}
		finishReason := "stop"
		if len(results) == 0 && len(requested) == 0 {
			calls := make([]map[string]any, 0, len(ids))
			for i, id := range ids {
				args, _ := json.Marshal(orderdemo.GetOrderInput{OrderID: id})
				calls = append(calls, map[string]any{
					"id": fmt.Sprintf("call_%d", i+1), "type": "function",
					"function": map[string]any{"name": "get_order", "arguments": string(args)},
				})
			}
			message["tool_calls"] = calls
			finishReason = "tool_calls"
		} else {
			if len(results) != len(ids) || len(requested) != len(ids) {
				http.Error(w, "missing calls or results", http.StatusBadRequest)
				return
			}
			for i, id := range requested {
				if id != fmt.Sprintf("call_%d", i+1) {
					http.Error(w, "unexpected assistant tool call ID", http.StatusBadRequest)
					return
				}
			}
			total := 0
			for i, id := range ids[:2] {
				result := results[requested[i]]
				if !result.IsDemo || result.Order == nil || *result.Order != orders[id] {
					http.Error(w, "unexpected order result", http.StatusBadRequest)
					return
				}
				total += result.TotalAmountCents
			}
			if results[requested[2]].Error != "ORDER_NOT_FOUND" || results[requested[3]].Error != "INVALID_ORDER_ID" {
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
}
