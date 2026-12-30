// 仅替换模型服务。两套循环和内嵌会话都通过 Pi 的 Chat Completions 适配器发出 HTTP 请求。
import assert from "node:assert/strict";
import { once } from "node:events";
import { createServer } from "node:http";
import { loadDeepSeek, type DeepSeekConfig } from "./deepseek.mts";
import { orders, scenario, type OrderResult } from "./orders.mts";

const cases = [
  ["call_keyboard", "DEMO-1001"],
  ["call_mouse", "DEMO-1002"],
  ["call_missing", "DEMO-9999"],
  ["call_invalid", "invalid"],
] as const;

const calls = cases.map(([id, orderId]) => ({
  id, type: "function",
  function: { name: "get_order", arguments: JSON.stringify({ orderId }) },
}));

type Message = { role: string; content: string; tool_calls?: typeof calls; tool_call_id?: string };

// 只按调用 ID 配对。即使两次查单的完成顺序相反，也能检查金额有没有配错。
function answerFromTools(messages: Message[]): string {
  const assistant = messages.find((m) => m.role === "assistant");
  assert.deepEqual(assistant?.tool_calls, calls, "第二次请求应保留模型提出的四次调用");
  const outputs = messages.filter((m) => m.role === "tool");
  assert.equal(outputs.length, cases.length);
  const results = new Map(outputs.map((m) => [m.tool_call_id, JSON.parse(m.content) as OrderResult]));
  const lines = [];
  let total = 0;
  for (const [id, orderId] of cases) {
    const result = results.get(id);
    assert(result?.isDemo, `缺少 ${id} 的订单结果`);
    if (id === "call_missing" || id === "call_invalid") {
      assert("error" in result);
      assert.equal(result.error, id === "call_missing" ? "ORDER_NOT_FOUND" : "INVALID_ORDER_ID");
      continue;
    }
    assert(!("error" in result));
    assert.deepEqual(result, { ...orders[orderId], isDemo: true });
    total += result.totalAmountCents;
    lines.push(`${orderId}，${result.product}，${result.totalAmountCents / 100} 元，${result.status}。`);
  }
  assert.equal(total, scenario.expectedTotalAmountCents);
  return [...lines, `两笔订单合计 ${total / 100} 元。`].join("\n");
}

function completionStream(model: string, answer?: string): string {
  function chunk(delta: object, finish: string | null = null) {
    const data = {
      id: "chatcmpl-order", object: "chat.completion.chunk", model,
      choices: [{ index: 0, delta, finish_reason: finish }],
    };
    return `data: ${JSON.stringify(data)}\n\n`;
  }
  const delta = answer
    ? { content: answer }
    : { content: "我先查一下。", tool_calls: calls.map((call, index) => ({ ...call, index })) };
  return chunk({ role: "assistant", ...delta }) + chunk({}, answer ? "stop" : "tool_calls") + "data: [DONE]\n\n";
}

export async function withMockModel(run: (config: DeepSeekConfig) => Promise<string>): Promise<string> {
  let requests = 0;
  let expected: string | undefined;
  let failure: unknown;
  const server = createServer(async (req, res) => {
    try {
      assert.equal(req.method, "POST");
      assert.equal(req.url, "/v1/chat/completions");
      assert(req.headers.authorization === `Bearer ${config.apiKey}`, "未使用离线凭据");
      let data = "";
      for await (const part of req.setEncoding("utf8")) data += part;
      const body = JSON.parse(data);
      assert.equal(body.model, config.model);
      assert.equal(body.stream, true);
      assert.equal(body.thinking?.type, "disabled");
      assert.equal(body.tools.length, 1);
      assert.equal(body.tools[0].function.name, "get_order");
      assert.deepEqual(body.tools[0].function.parameters.required, ["orderId"]);
      if (++requests === 1) {
        const [system, user] = body.messages;
        assert.equal(body.messages.length, 2);
        assert(system.role === "system" && system.content.includes(scenario.systemPrompt));
        assert.equal(user.role, "user");
        assert.equal(typeof user.content === "string" ? user.content : user.content[0].text, scenario.defaultPrompt);
      } else {
        assert.equal(requests, 2, "工具回填后应该直接返回最终回答");
        expected = answerFromTools(body.messages);
      }
      res.writeHead(200, { "Content-Type": "text/event-stream" });
      res.end(completionStream(config.model, expected));
    } catch (error) {
      failure ??= error;
      res.writeHead(400).end();
    }
  });
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  const address = server.address();
  assert(address && typeof address === "object");
  const config = loadDeepSeek({
    DEEPSEEK_API_KEY: "offline-order-demo",
    DEEPSEEK_BASE_URL: `http://127.0.0.1:${address.port}/v1`,
  });
  try {
    const result = await run(config);
    assert.equal(requests, 2);
    assert.equal(result, expected, "只应返回最后一轮回答");
    return result;
  } finally {
    server.close();
    if (failure) throw failure;
  }
}
