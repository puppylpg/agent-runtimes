"""检查 ADK 手写循环与自封装 SDK 的限制、工具回传及连接释放。"""

from dataclasses import replace
from functools import partial
from unittest.mock import patch

from shared.google_adk.mock import (
    ANSWER, CASES, OFFLINE_ENV, PROMPT, expect_truncation, offline_client, offline_http,
)


async def check_framework() -> None:
    from framework.loop import CallLimitExceeded, run_order_agent

    async with offline_client() as (model, client, requests):
        answer = await run_order_agent(PROMPT, model, client)
        assert len(requests) == 2 and answer == ANSWER
        requests.clear()
        try:
            await run_order_agent(PROMPT, model, client, max_llm_calls=1)
        except CallLimitExceeded:
            assert len(requests) == 1
        else:
            raise AssertionError("手写循环没有遵守模型调用上限。")

    async with offline_client(duplicate_id=True) as (model, client, requests):
        try:
            await run_order_agent(PROMPT, model, client)
        except RuntimeError as error:
            assert "ID 缺失或重复" in str(error) and len(requests) == 1
        else:
            raise AssertionError("手写循环接受了重复调用 ID。")
    async with expect_truncation() as (model, client):
        await run_order_agent(PROMPT, model, client)
    print(f"[检查通过] 手写循环按 ID 回传四笔查询，{ANSWER}。已验证重复 ID、截断回复和调用上限。")


async def check_custom_sdk() -> None:
    from demo.main import answer_order_question
    from shared.google_adk.model import DeepSeekClient
    from custom_sdk import OrderAgentConfig, OrderAgentError

    config = OrderAgentConfig.from_env(OFFLINE_ENV)
    requests = []
    for limit in (2, 1):
        requests.clear()
        http = offline_http(requests)
        # 只替换网络，业务 demo 仍通过公开接口创建和关闭客户端。
        with patch("custom_sdk.client.DeepSeekClient", partial(DeepSeekClient, http_client=http)):
            try:
                result = await answer_order_question(PROMPT, replace(config, max_llm_calls=limit))
            except OrderAgentError as error:
                assert limit == 1 and error.code == "limit"
            else:
                assert limit == 2 and result.answer == ANSWER and result.model == config.model
                assert len(result.tool_calls) == len(CASES)
                assert [call.arguments["orderId"] for call in result.tool_calls] == list(CASES.values())
                assert result.tool_calls[-1].result["error"] == "INVALID_ORDER_ID"
            assert http.is_closed and len(requests) == limit
    print(f"[检查通过] 订单 SDK 返回答案和工具记录，{ANSWER}。超限异常已转换，连接已释放。")
