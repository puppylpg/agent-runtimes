import assert from "node:assert/strict";
import { test } from "node:test";

import { prepareEnvironment } from "../../shared/pi/cli.mts";
import { loadDeepSeek } from "../../shared/pi/deepseek.mts";
import { withMockModel } from "../../shared/pi/mock.mts";
import { getOrder, scenario } from "../../shared/pi/orders.mts";
import { OrderAgentClient } from "./custom_sdk/client.ts";

prepareEnvironment(true);

test("TypeScript 查单与共享数据约定一致", () => {
  const first = getOrder("DEMO-1001");
  assert(!("error" in first));
  first.status = "本次改动";
  assert.notDeepEqual(getOrder("DEMO-1001"), first);
  for (const id of ["DEMO-1", "DEMO-１００１", "DEMO-1001\n"]) {
    const result = getOrder(id);
    assert("error" in result && result.error === "INVALID_ORDER_ID");
  }
  const missing = getOrder("DEMO-9999");
  assert("error" in missing && missing.error === "ORDER_NOT_FOUND");
});

test("兼容共享配置，保留自建网关的路径前缀", () => {
  const env = { DEEPSEEK_API_KEY: "test", DEEPSEEK_MODEL: "my-model" };
  assert.throws(() => loadDeepSeek({}), /DEEPSEEK_API_KEY/);
  const load = (url: string) => loadDeepSeek({ ...env, DEEPSEEK_BASE_URL: url });
  assert.equal(load("https://api.deepseek.com/v1").baseUrl, "https://api.deepseek.com");
  assert.equal(load("https://example.org/team/v1/").baseUrl, "https://example.org/team/v1");
  assert.equal(load("https://example.org/team/anthropic/v1").baseUrl, "https://example.org/team");
  for (const url of ["file:///tmp", "https://example.org/chat/completions", "https://user:pw@example.org"]) {
    assert.throws(() => load(url), /DEEPSEEK_BASE_URL/);
  }
});

test("订单 SDK 按调用 ID 记录结果，保留错误码，返回最后一条回答", async () => {
  await withMockModel(async config => {
    const client = new OrderAgentClient(config);
    await assert.rejects(client.ask("  "), /不能为空/);
    const { answer, lookups, model } = await client.ask(scenario.defaultPrompt);
    assert.equal(model, config.model);
    assert.equal(lookups.length, 4);
    assert.equal(new Set(lookups.map(item => item.callId)).size, 4);
    for (const { orderId, result } of lookups) assert.deepEqual(result, getOrder(orderId));
    return answer;
  });
});

test("订单 SDK 用完一轮预算后不会继续请求模型", async () => {
  await assert.rejects(withMockModel(async config => {
    assert.throws(() => new OrderAgentClient({ ...config, maxTurns: 0 }), /正整数/);
    const client = new OrderAgentClient({ ...config, maxTurns: 1 });
    return (await client.ask(scenario.defaultPrompt)).answer;
  }), /调用模型 1 轮/);
});
