package app

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"strings"

	"github.com/puppylpg/agent-runtimes/frameworks/eino/custom_sdk"
	"github.com/puppylpg/agent-runtimes/frameworks/eino/internal/check"
	"github.com/puppylpg/agent-runtimes/frameworks/eino/internal/orderdemo"
)

// checkSDK 只替换模型端点，使用相同的 SDK 公开接口运行手写循环。
func checkSDK(ctx context.Context, sharedDir string, out io.Writer) error {
	orders, scenario, err := orderdemo.Load(sharedDir)
	if err != nil {
		return err
	}
	server := check.NewServer(orders)
	defer server.Close()

	response, err := ask(ctx, customsdk.Config{
		APIKey: "offline-fixture", BaseURL: server.URL + "/v1", Model: "offline-fixture", SharedDir: sharedDir,
	}, "")
	if err != nil {
		return err
	}
	// 服务端已验证模型收到的消息，这里再从业务端验证 SDK 转换后的记录和回答。
	if len(response.ToolCalls) != 4 {
		return fmt.Errorf("SDK 没有返回四次工具调用记录")
	}
	for i, call := range response.ToolCalls {
		var args orderdemo.GetOrderInput
		var result orderdemo.OrderResult
		if call.ID != fmt.Sprintf("call_%d", i+1) || call.Name != "get_order" ||
			json.Unmarshal([]byte(call.Arguments), &args) != nil || json.Unmarshal([]byte(call.Result), &result) != nil {
			return fmt.Errorf("SDK 工具记录的 ID、名称、参数或结果不符合预期")
		}
		want := orderdemo.Lookup(orders, args.OrderID)
		if !result.IsDemo || result.Error != want.Error ||
			(want.Order != nil && (result.Order == nil || *result.Order != *want.Order)) {
			return fmt.Errorf("调用 %s 的参数和结果未配对", call.ID)
		}
	}
	if !strings.Contains(response.Answer, fmt.Sprintf("%g 元", float64(scenario.ExpectedTotalAmountCents)/100)) {
		return fmt.Errorf("SDK 最终答案与共享金额不一致")
	}
	fmt.Fprintf(out, "[SDK 消费者检查通过] 离线模拟模型响应 → 手写 Eino 循环 → get_order → SDK Response，%s\n未调用真实模型。\n", response.Answer)
	return nil
}
