// 与 shared/deepseek_config.py 一致。由命令行入口读一次，模型和工具不读取终端配置。
export type DeepSeekConfig = Readonly<{ apiKey: string; model: string; baseUrl: string }>;

export function loadDeepSeek(env: NodeJS.ProcessEnv = process.env): DeepSeekConfig {
  const apiKey = env.DEEPSEEK_API_KEY?.trim();
  if (!apiKey) throw new Error("未设置 DEEPSEEK_API_KEY。请先设置环境变量，或使用 --mock_llm。");

  const model = env.DEEPSEEK_MODEL?.trim() || "deepseek-flash";
  const base = (env.DEEPSEEK_BASE_URL?.trim() || "https://api.deepseek.com").replace(/\/+$/, "");
  const url = URL.parse(base);
  if (!url || !["https:", "http:"].includes(url.protocol) || url.username || url.password ||
      url.search || url.hash || /\/(chat\/completions|responses|messages)$/.test(url.pathname)) {
    throw new Error("DEEPSEEK_BASE_URL 应填写 API 根地址，例如 https://api.deepseek.com。");
  }

  // 兼容 Messages 示例使用的地址。自建网关可能依赖 /v1 前缀。
  let baseUrl = base.replace(/\/anthropic(?:\/v1)?$/, "");
  if (url.hostname === "api.deepseek.com") baseUrl = baseUrl.replace(/\/v1$/, "");
  return { apiKey, model, baseUrl };
}
