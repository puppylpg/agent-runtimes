import { launch } from "../../../shared/pi/cli.mts";
import { OrderAgentClient } from "../custom_sdk/client.ts";

await launch("Pi · 业务方调用订单 SDK", async (question, config, printLookup) => {
  const client = new OrderAgentClient(config);
  const { answer, lookups } = await client.ask(question);
  for (const { callId, orderId, result } of lookups) {
    printLookup(callId, orderId, result);
  }
  return answer;
});
