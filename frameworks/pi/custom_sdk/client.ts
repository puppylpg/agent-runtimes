// 业务方只需知道订单问题、回答和查询记录。消息历史与 Pi 工具对象由手写循环管理。
import type { DeepSeekConfig } from "../../../shared/pi/deepseek.mts";
import type { OrderResult } from "../../../shared/pi/orders.mts";
import { runLoop } from "../framework/loop.ts";

export type OrderAgentConfig = DeepSeekConfig & { maxTurns?: number };
export type OrderLookup = { callId: string; orderId: string; result: OrderResult };
export type OrderAnswer = { answer: string; model: string; lookups: OrderLookup[] };

export class OrderAgentClient {
  #config: OrderAgentConfig;

  constructor(config: OrderAgentConfig) {
    const maxTurns = config.maxTurns ?? 6;
    if (!Number.isSafeInteger(maxTurns) || maxTurns < 1) throw new Error("maxTurns 必须是正整数。");
    this.#config = { ...config, maxTurns };
  }

  async ask(question: string): Promise<OrderAnswer> {
    if (!question.trim()) throw new Error("订单问题不能为空。");
    // 同一个客户端可以多次提问，每次调用的查询记录相互独立。
    const lookups: OrderLookup[] = [];
    const answer = await runLoop(
      question, this.#config,
      (callId, orderId, result) => lookups.push({ callId, orderId, result }),
      this.#config.maxTurns,
    );
    return { answer, model: this.#config.model, lookups };
  }
}
