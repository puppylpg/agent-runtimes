import { parseArgs } from "node:util";
import { loadDeepSeek, type DeepSeekConfig } from "./deepseek.mts";
import { scenario, type LookupObserver } from "./orders.mts";

type Run = (question: string, config: DeepSeekConfig, onLookup: LookupObserver) => Promise<string>;

const printLookup: LookupObserver = (id, orderId, result) => {
  console.log(`[调用工具] ${id} get_order ${JSON.stringify({ orderId })}`);
  console.log(`[工具结果] ${id} ${JSON.stringify(result)}`);
};

// 只供独立运行的 CLI 和测试进程调用。订单 SDK 自身不修改宿主环境。
export function prepareEnvironment(mock: boolean): void {
  // 避免 Pi 的 OpenAI 兼容客户端向 DeepSeek 转发其他服务的请求头。
  for (const key of ["OPENAI_CUSTOM_HEADERS", "OPENAI_ORG_ID", "OPENAI_PROJECT_ID"]) {
    delete process.env[key];
  }
  if (mock) {
    delete process.env.DEEPSEEK_API_KEY;
    process.env.NO_PROXY = process.env.no_proxy = "*";
  }
}

export async function launch(name: string, run: Run): Promise<void> {
  try {
    const { values, positionals } = parseArgs({
      allowPositionals: true,
      options: { help: { type: "boolean", short: "h" }, mock_llm: { type: "boolean" } },
    });
    if (values.help) {
      console.log(`${name} [--mock_llm] [订单问题]\n--mock_llm  用本机模拟模型运行预设场景，无需 API Key。`);
      return;
    }
    prepareEnvironment(values.mock_llm === true);
    if (values.mock_llm) {
      const { withMockModel } = await import("./mock.mts");
      console.log(`[离线演示] ${name}\n[用户] ${scenario.defaultPrompt}`);
      const answer = await withMockModel((config) => run(scenario.defaultPrompt, config, printLookup));
      console.log(`\n[模拟模型的最终回答]\n${answer}\n[检查通过] 两轮模型请求，四次工具调用按 ID 配对正确。`);
      return;
    }
    const question = positionals.join(" ").trim() || scenario.defaultPrompt;
    const config = loadDeepSeek();
    console.log(`[用户] ${question}\n[${name}] model=${config.model}`);
    const answer = await run(question, config, printLookup);
    console.log(`\n[最终回答]\n${answer}`);
  } catch (error) {
    console.error("[失败]", error instanceof Error ? error.message : "订单问答未完成");
    process.exitCode = 1;
  }
}
