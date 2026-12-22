// Package orderdemo 定义三个入口共用的订单数据、查询规则和 Eino 工具。
package orderdemo

import (
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
)

// Order 对应 orders.json 中的一笔订单。金额按整数分存储和相加，展示时再换算成元。
type Order struct {
	OrderID          string `json:"orderId"`
	Product          string `json:"product"`
	Quantity         int    `json:"quantity"`
	TotalAmountCents int    `json:"totalAmountCents"`
	Currency         string `json:"currency"`
	Status           string `json:"status"`
}

// Scenario 将用户的默认问题与约束 Agent 行为的系统指令分开。
// ExpectedTotalAmountCents 只供离线校验使用，模型需要根据工具返回的金额算出合计。
type Scenario struct {
	DefaultPrompt            string `json:"defaultPrompt"`
	SystemPrompt             string `json:"systemPrompt"`
	ExpectedTotalAmountCents int    `json:"expectedTotalAmountCents"`
}

// GetOrderInput 是模型可以传入的全部参数。json 标签确定字段名 orderId，
// jsonschema 标签给模型补充格式示例。实际输入仍需在 Lookup 中校验。
type GetOrderInput struct {
	OrderID string `json:"orderId" jsonschema:"description=演示订单号，例如 DEMO-1001"`
}

// OrderResult 用嵌入的 *Order 将订单字段直接放在 JSON 顶层。
// 查询失败时该指针为 nil，结果只包含 isDemo、error、message，避免出现虚假的零元订单。
type OrderResult struct {
	IsDemo bool `json:"isDemo"`
	*Order
	Error   string `json:"error,omitempty"`
	Message string `json:"message,omitempty"`
}

// Load 按调用方指定的目录读取共享数据。三个入口都在 Agent 运行前完成文件读取。
func Load(dir string) (map[string]Order, Scenario, error) {
	var orders map[string]Order
	var scenario Scenario
	for name, target := range map[string]any{"orders.json": &orders, "scenario.json": &scenario} {
		path := filepath.Join(dir, name)
		data, err := os.ReadFile(path)
		if err != nil {
			return nil, scenario, fmt.Errorf("读取共享数据 %s: %w", path, err)
		}
		if err := json.Unmarshal(data, target); err != nil {
			return nil, scenario, fmt.Errorf("解析共享数据 %s: %w", path, err)
		}
	}
	if len(orders) == 0 || scenario.DefaultPrompt == "" || scenario.SystemPrompt == "" {
		return nil, scenario, fmt.Errorf("共享订单或场景配置为空")
	}
	return orders, scenario, nil
}

var validID = regexp.MustCompile(`^DEMO-\d{4}$`)

// Lookup 是普通 Go 函数，独立于模型和框架。先检查格式，再查订单是否存在，
// 这样调用方能区分需要更正的输入和格式正确但查不到的订单。
func Lookup(orders map[string]Order, orderID string) OrderResult {
	if !validID.MatchString(orderID) {
		return OrderResult{IsDemo: true, Error: "INVALID_ORDER_ID", Message: "订单号格式应为 DEMO- 加四位数字，例如 DEMO-1001。"}
	}
	order, ok := orders[orderID]
	if !ok {
		return OrderResult{IsDemo: true, Error: "ORDER_NOT_FOUND", Message: fmt.Sprintf("未找到订单 %s。演示订单仅有 DEMO-1001 和 DEMO-1002。", orderID)}
	}
	return OrderResult{IsDemo: true, Order: &order}
}
