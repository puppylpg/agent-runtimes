import { Agent, type AgentTool } from "@earendil-works/pi-agent-core";
import { contentText, createModels } from "@earendil-works/pi-ai";
import { deepseekProvider } from "@earendil-works/pi-ai/providers/deepseek";
import { obj, str } from "@earendil-works/pi-schema";

import { createModel, finalAnswer, orderTool } from "../../shared/pi/components.mts";
import type { DeepSeekConfig } from "../../shared/pi/deepseek.mts";
import { scenario, type LookupObserver } from "../../shared/pi/orders.mts";

export async function runOrderAgent(
  question: string, config: DeepSeekConfig, onLookup: LookupObserver,
): Promise<string> {
  const models = createModels();
  models.setProvider(deepseekProvider());
  const model = createModel(models, config);
  const parameters = obj({ orderId: str({ description: "订单号，例如 DEMO-1001" }) });
  const tool: AgentTool<typeof parameters> = orderTool(parameters, onLookup);
  let turns = 0;
  const agent = new Agent({
    initialState: {
      systemPrompt: scenario.systemPrompt, model, thinkingLevel: "off", tools: [tool],
    },
    streamFn: models.streamSimple.bind(models),
    getApiKey: () => config.apiKey,
    finishTurn({ message }) {
      // 截断时 Pi 可能把不完整的工具调用作为错误回填。这里直接结束，避免继续请求。
      turns++;
      if (message.stopReason === "length" || turns >= 6) return { action: "end" };
    },
  });

  const timer = setTimeout(() => agent.abort(), 180_000);
  try {
    // prompt 内部负责调度工具、回填调用 ID、继续请求模型。应用只读取最后的助手消息。
    await agent.prompt(question);
    const last = agent.state.messages.findLast(message => message.role === "assistant");
    if (!last) throw new Error("Pi 没有返回助手消息。");
    if (last.stopReason === "toolUse") throw new Error("Pi 达到模型调用轮数上限。");
    return finalAnswer(last.stopReason, contentText(last.content));
  } finally {
    clearTimeout(timer);
  }
}
