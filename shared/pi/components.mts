import type { DeepSeekConfig } from "./deepseek.mts";
import { getOrder, type LookupObserver } from "./orders.mts";

// 每个示例从自己的依赖中加载 Pi。网关可能给模型起了内置目录里没有的别名。
export function createModel<T>(
  models: { getModel(provider: string, id: string): T | undefined },
  config: DeepSeekConfig,
) {
  const template = models.getModel("deepseek", config.model) ?? models.getModel("deepseek", "deepseek-flash");
  if (!template) throw new Error("Pi 缺少 DeepSeek 模型配置。");
  return { ...template, id: config.model, baseUrl: config.baseUrl, maxTokens: 4096 };
}

// AgentTool 同时包含模型可见的工具定义和本地 execute 函数。
export function orderTool<Schema extends object>(parameters: Schema, onLookup: LookupObserver) {
  return {
    name: "get_order",
    label: "查询订单",
    description: "根据订单号查询演示订单的商品、数量、金额和状态，金额单位为分。",
    parameters,
    async execute(callId: string, { orderId }: { orderId: string }) {
      const result = getOrder(orderId);
      onLookup(callId, orderId, result);
      return {
        content: [{ type: "text" as const, text: JSON.stringify(result) }],
        details: result,
        isError: "error" in result,
      };
    },
  };
}

export function finalAnswer(stopReason: string, content: string): string {
  if (stopReason !== "stop") throw new Error(`模型未正常结束（${stopReason}）。`);
  const text = content.trim();
  if (!text) throw new Error("模型没有返回最终文本。");
  return text;
}
