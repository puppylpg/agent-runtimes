package orderdemo

import (
	"context"

	"github.com/cloudwego/eino/components/tool"
	"github.com/cloudwego/eino/components/tool/utils"
)

// NewTool 将业务查询函数适配成 Eino 工具，三个入口复用同一份实现。
func NewTool(orders map[string]Order) (tool.InvokableTool, error) {
	// InferTool 从函数签名推导参数 schema。订单表通过闭包传入，模型只需提供订单号。
	// 调用时 Eino 将 JSON 参数解码为 GetOrderInput，再将返回的 OrderResult 编码为 JSON。
	return utils.InferTool("get_order", "根据订单号查询演示订单的商品、数量、金额和状态。金额单位为分。",
		func(_ context.Context, input GetOrderInput) (OrderResult, error) {
			// 查不到订单也是模型需要解释的业务结果。返回 nil error 让模型能继续作答。
			// 若改接数据库，应将这里的 context 传给查询，并用 Go error 报告连接等故障。
			return Lookup(orders, input.OrderID), nil
		})
}
