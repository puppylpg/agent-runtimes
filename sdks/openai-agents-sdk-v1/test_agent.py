"""真实执行 Rust 循环和本地工具，只有模型回复由 SDK 的测试服务器提供。"""

import unittest

from openai_agents import codex

from agent import create_agent, run_order_agent
from checks import offline_model, tool_results
from shared.orders import SCENARIO


class OrderAgentTests(unittest.IsolatedAsyncioTestCase):
    async def test_two_model_steps_then_answer(self):
        # --mock_llm 在一个回复中发出两次调用，这里测试模型分开请求两笔订单。
        with offline_model() as (model, config):
            model.call("get_order", {"orderId": "DEMO-1002"}, call_id="mouse")
            model.call("get_order", {"orderId": "DEMO-1001"}, call_id="keyboard")
            model.reply("合计 428 元")
            seen = []
            result = await run_order_agent(
                SCENARIO["defaultPrompt"], config, lambda key, order: seen.append((key, order["status"])),
            )
            self.assertEqual(seen, [("DEMO-1002", "已发货"), ("DEMO-1001", "待发货")])
            self.assertEqual(len(model.requests), 3)
            self.assertEqual(tool_results(model.requests[1])["mouse"]["orderId"], "DEMO-1002")
            self.assertEqual(tool_results(model.requests[2])["keyboard"]["orderId"], "DEMO-1001")
            self.assertEqual(result.output_text, "合计 428 元")

    async def test_business_errors_return_to_model(self):
        for order_id, error in [("DEMO-9999", "ORDER_NOT_FOUND"), ("123", "INVALID_ORDER_ID")]:
            with self.subTest(order_id=order_id), offline_model() as (model, config):
                model.call("get_order", {"orderId": order_id}, call_id="missing")
                model.reply("请核对订单号。")
                await run_order_agent(f"查询 {order_id}", config)
                self.assertEqual(tool_results(model.requests[1])["missing"]["error"], error)

    async def test_max_turns_limits_model_calls(self):
        # 一次推理可以触发工具。max_turns=1 在尝试第二次推理时才阻止运行。
        with offline_model() as (model, config):
            model.call("get_order", {"orderId": "DEMO-1001"})
            seen = []
            agent = create_agent(config, lambda key, order: seen.append(key))
            with self.assertRaises(codex.MaxTurnsExceeded):
                await agent.run("查询 DEMO-1001", environment=None, max_turns=1)
            self.assertEqual(seen, ["DEMO-1001"])
            self.assertEqual(len(model.requests), 1)


if __name__ == "__main__":
    unittest.main()
