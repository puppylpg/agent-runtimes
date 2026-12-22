// Package check 为两个命令行入口提供离线检查，独立于公开 SDK。
package check

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"sort"

	"github.com/puppylpg/agent-runtimes/frameworks/eino/internal/orderdemo"
	"github.com/cloudwego/eino/components/tool"
)

// Tool 模拟模型发出的 JSON 参数，直接走 Eino 工具的调用入口。
// 相比只测试 Lookup，这里还覆盖了参数解码、函数执行和结果编码。
func Tool(ctx context.Context, orderTool tool.InvokableTool, orders map[string]orderdemo.Order, scenario orderdemo.Scenario, out io.Writer) error {
	ids := make([]string, 0, len(orders))
	for id := range orders {
		ids = append(ids, id)
	}
	// Go map 的遍历顺序不固定，排序后方便对照不同演示的输出。
	sort.Strings(ids)
	total := 0
	for _, id := range append(ids, "DEMO-9999", "invalid") {
		args, _ := json.Marshal(orderdemo.GetOrderInput{OrderID: id})
		result, err := orderTool.InvokableRun(ctx, string(args))
		if err != nil {
			return fmt.Errorf("本地工具检查 %s: %w", id, err)
		}
		var parsed orderdemo.OrderResult
		if err := json.Unmarshal([]byte(result), &parsed); err != nil {
			return err
		}
		if !parsed.IsDemo {
			return fmt.Errorf("工具结果缺少 isDemo 标记")
		}
		if order, ok := orders[id]; ok {
			if parsed.Order == nil || *parsed.Order != order || parsed.Error != "" {
				return fmt.Errorf("订单 %s 的工具结果与共享数据不一致", id)
			}
			total += parsed.TotalAmountCents
		} else {
			want := "ORDER_NOT_FOUND"
			if id == "invalid" {
				want = "INVALID_ORDER_ID"
			}
			if parsed.Error != want || parsed.Message == "" || parsed.Order != nil {
				return fmt.Errorf("订单 %s 的错误结果不符合预期", id)
			}
		}
		fmt.Fprintf(out, "[检查工具] get_order %s => %s\n", args, result)
	}
	if total != scenario.ExpectedTotalAmountCents {
		return fmt.Errorf("订单合计 %d 分，场景期望 %d 分", total, scenario.ExpectedTotalAmountCents)
	}
	fmt.Fprintf(out, "[直接构建检查通过] 本地工具调度、错误路径、合计 %g 元；未调用模型。\n", float64(total)/100)
	return nil
}
