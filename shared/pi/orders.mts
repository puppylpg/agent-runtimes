// 各 TypeScript 示例共用订单数据和业务规则。Pi 只会收到本次查询的结果。
import data from "../orders.json" with { type: "json" };
import scenario from "../scenario.json" with { type: "json" };

export { scenario };
type Order = (typeof data)[keyof typeof data];
export const orders: Readonly<Record<string, Order>> = data;

export type OrderResult =
  | (Order & { isDemo: true })
  | { isDemo: true; error: "INVALID_ORDER_ID" | "ORDER_NOT_FOUND"; message: string };

export type LookupObserver = (callId: string, orderId: string, result: OrderResult) => void;

export function getOrder(orderId: string): OrderResult {
  if (typeof orderId !== "string" || !/^DEMO-[0-9]{4}$/.test(orderId)) {
    return {
      isDemo: true,
      error: "INVALID_ORDER_ID",
      message: "订单号格式应为 DEMO- 加四位数字，例如 DEMO-1001。",
    };
  }
  const order = orders[orderId];
  if (!order) {
    return {
      isDemo: true,
      error: "ORDER_NOT_FOUND",
      message: `未找到订单 ${orderId}。演示订单仅有 DEMO-1001 和 DEMO-1002。`,
    };
  }
  return { ...order, isDemo: true };
}
