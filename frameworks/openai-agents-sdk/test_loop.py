"""验证手写循环的退出条件和订单 SDK 的请求隔离。"""

import unittest
from unittest.mock import patch

from agents.testing import ScriptedModel, assistant_message, function_call

from openai import AsyncOpenAI
from openai.types.chat import ChatCompletion

from shared.openai_agents_v0.components import DeepSeekClient, create_model, order_tool
from framework.loop import run_loop
from custom_sdk import OrderAgentClient, OrderAgentConfig, OrderAgentError, OrderRequest


def query(call_id: str):
    return function_call("get_order", {"orderId": "DEMO-1001"}, call_id=call_id)


class LoopTests(unittest.IsolatedAsyncioTestCase):
    async def test_limit_counts_model_rounds(self):
        model = ScriptedModel([[query("a"), query("b")], [query("c")]])
        with self.assertRaisesRegex(RuntimeError, "2 轮"):
            await run_loop("查订单", model, order_tool(), max_turns=2)
        model.assert_complete()

    async def test_invalid_model_outputs(self):
        for output, message in [
            ([], "最终文本"),
            ([function_call("unknown", {}, call_id="a")], "未注册"),
            ([query("a"), query("a")], "ID"),
        ]:
            with self.subTest(message=message), self.assertRaisesRegex(RuntimeError, message):
                await run_loop("查订单", ScriptedModel([output]), order_tool())

    async def test_truncated_answer_is_not_a_total(self):
        partial = ChatCompletion.model_validate({
            "id": "test", "object": "chat.completion", "created": 1, "model": "offline",
            "choices": [{"index": 0, "finish_reason": "length",
                         "message": {"role": "assistant", "content": "两单合计 4"}}],
        })
        with patch.object(AsyncOpenAI, "post", return_value=partial):
            async with DeepSeekClient(api_key="offline", base_url="https://offline.invalid") as client:
                with self.assertRaisesRegex(RuntimeError, "截断"):
                    await run_loop("查订单", create_model(client, "offline"), order_tool())

    async def test_sdk_reports_limit(self):
        config = OrderAgentConfig(api_key="offline", base_url="https://offline.invalid", max_turns=1)
        with patch("custom_sdk.client.create_model", return_value=ScriptedModel([[query("a")]])):
            async with OrderAgentClient(config) as client:
                with self.assertRaises(OrderAgentError) as error:
                    await client.ask(OrderRequest("查订单"))
                self.assertEqual(error.exception.code, "limit")

    async def test_sdk_reuses_connection_only(self):
        config = OrderAgentConfig.from_env({"DEEPSEEK_API_KEY": "offline", "DEEPSEEK_BASE_URL": "https://offline.invalid"})
        client = OrderAgentClient(config)
        request = OrderRequest("请查 DEMO-1001")
        model = ScriptedModel([
            [query("a")], [assistant_message("已查询")], [assistant_message("请提供订单号")],
        ])
        with patch("custom_sdk.client.create_model", return_value=model):
            async with client:
                first = await client.ask(request)
                second = await client.ask(OrderRequest("查一笔订单"))
        self.assertEqual(first.answer, "已查询")
        self.assertEqual([row.order_id for row in first.tool_calls], ["DEMO-1001"])
        self.assertEqual(second.tool_calls, ())
        self.assertEqual(model.calls[-1].input, [{"role": "user", "content": "查一笔订单"}])
        with self.assertRaises(OrderAgentError):
            await client.ask(request)
