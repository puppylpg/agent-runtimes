import { contentText, InMemoryCredentialStore } from "@earendil-works/pi-ai";
import {
  createAgentSession, createExtensionRuntime, defineTool, ModelRuntime,
  type ResourceLoader, SessionManager, SettingsManager,
} from "@earendil-works/pi-coding-agent";
import { obj, str, type Static } from "@earendil-works/pi-schema";

import type { DeepSeekConfig } from "../../shared/pi/deepseek.mts";
import { getOrder, type LookupObserver, scenario } from "../../shared/pi/orders.mts";

function orderTool(onLookup: LookupObserver) {
  const parameters = obj({ orderId: str() });
  return defineTool({
    name: "get_order",
    label: "查询订单",
    description: "根据订单号查询演示订单的商品、数量、金额和状态，金额单位为分。",
    parameters,
    async execute(callId, { orderId }: Static<typeof parameters>) {
      // Pi 直接回调同一进程中的函数。查询结果和调用 ID 由会话负责配对。
      const result = getOrder(orderId);
      onLookup(callId, orderId, result);
      return {
        content: [{ type: "text", text: JSON.stringify(result) }],
        details: result,
        isError: "error" in result,
      };
    },
  });
}

// 显式提供会话资源，跳过默认的用户扩展、项目指令和技能发现。
function orderResources(): ResourceLoader {
  const runtime = createExtensionRuntime();
  return {
    getSystemPrompt: () => scenario.systemPrompt,
    getSystemPromptSource: () => undefined,
    getAppendSystemPrompt: () => [],
    getAppendSystemPromptSources: () => [],
    getExtensions: () => ({ extensions: [], errors: [], runtime }),
    getSkills: () => ({ skills: [], diagnostics: [] }),
    getPrompts: () => ({ prompts: [], diagnostics: [] }),
    getThemes: () => ({ themes: [], diagnostics: [] }),
    getAgentsFiles: () => ({ agentsFiles: [] }),
    extendResources() {},
    async reload() {},
  };
}

export async function runOrderAgent(
  question: string, config: DeepSeekConfig, onLookup: LookupObserver,
): Promise<string> {
  const modelRuntime = await ModelRuntime.create({
    credentials: new InMemoryCredentialStore(), modelsPath: null, refreshOnCreate: false,
  });
  try {
    await modelRuntime.setRuntimeApiKey("deepseek", config.apiKey);
    // 自建网关可以另取模型名。沿用 Pi 的 DeepSeek 协议配置，实际请求使用传入的 ID 和地址。
    const template = modelRuntime.getModel("deepseek", config.model)
      ?? modelRuntime.getModel("deepseek", "deepseek-flash");
    if (!template) throw new Error("Pi 缺少 DeepSeek 模型配置。");
    const { session } = await createAgentSession({
      modelRuntime,
      model: { ...template, id: config.model, name: config.model, baseUrl: config.baseUrl, maxTokens: 4096 },
      thinkingLevel: "off",
      sessionManager: SessionManager.inMemory("/orders"), // Pi 会把工作目录加入提示词，使用虚拟路径。
      settingsManager: SettingsManager.inMemory({ retry: { enabled: false }, cacheWarming: "off" }),
      resourceLoader: orderResources(),
      tools: ["get_order"],
      customTools: [orderTool(onLookup)],
    });

    const timer = setTimeout(() => void session.abort(), 180_000);
    try {
      // 一次 prompt 可能产生多次模型请求。下一次请求由会话内的 Agent Loop 发出。
      await session.prompt(question);
      const last = session.messages.at(-1);
      if (last?.role !== "assistant" || last.stopReason !== "stop") {
        throw new Error("Pi 未正常完成问答，请检查模型配置或请求是否超时。");
      }
      const answer = contentText(last.content, "").trim();
      if (!answer) throw new Error("Pi 未返回最终文本。");
      return answer;
    } finally {
      clearTimeout(timer);
      session.dispose();
    }
  } finally {
    await modelRuntime.dispose();
  }
}
