import type { AgentTool } from "@earendil-works/pi-agent-core";
import { contentText, createModels, validateToolCall, type Message } from "@earendil-works/pi-ai";
import { deepseekProvider } from "@earendil-works/pi-ai/providers/deepseek";
import { obj, str } from "@earendil-works/pi-schema";

import { createModel, finalAnswer, orderTool } from "../../../shared/pi/components.mts";
import type { DeepSeekConfig } from "../../../shared/pi/deepseek.mts";
import { scenario, type LookupObserver } from "../../../shared/pi/orders.mts";

export async function runLoop(
  question: string, config: DeepSeekConfig, onLookup: LookupObserver, maxTurns = 6,
): Promise<string> {
  const models = createModels();
  models.setProvider(deepseekProvider());
  const model = createModel(models, config);
  const parameters = obj({ orderId: str({ description: "订单号，例如 DEMO-1001" }) });
  const tool: AgentTool<typeof parameters> = orderTool(parameters, onLookup);
  const messages: Message[] = [{ role: "user", content: question, timestamp: Date.now() }];
  const seen = new Set<string>();
  const signal = AbortSignal.timeout(180_000);

  for (let turn = 0; turn < maxTurns; turn++) {
    // completeSimple 只请求一次模型。第二次到这里时，messages 已包含调用和对应的结果。
    const reply = await models.completeSimple(
      model, { systemPrompt: scenario.systemPrompt, tools: [tool], messages },
      // 不指定 reasoning 时，Pi 的 DeepSeek 适配器发送 thinking.type = "disabled"。
      { apiKey: config.apiKey, signal },
    );
    if (reply.stopReason !== "toolUse") return finalAnswer(reply.stopReason, contentText(reply.content));
    messages.push(reply);

    // 先校验整批调用，再执行。要合并查询或改变执行顺序，可以从这里改。
    const calls = reply.content.filter(part => part.type === "toolCall");
    if (!calls.length) throw new Error("模型要求使用工具，却没有给出调用。");
    const batch = calls.map(call => {
      if (!call.id.trim() || seen.has(call.id)) throw new Error("工具调用 ID 缺失或重复。");
      seen.add(call.id);
      return { call, args: validateToolCall([tool], call) };
    });
    for (const { call, args } of batch) {
      const result = await tool.execute(call.id, args, signal);
      messages.push({
        role: "toolResult", toolCallId: call.id, toolName: call.name,
        content: result.content, isError: result.isError ?? false, timestamp: Date.now(),
      });
    }
  }
  throw new Error(`调用模型 ${maxTurns} 轮后仍未得到最终回答。`);
}
