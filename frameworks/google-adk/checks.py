"""用内存 HTTP 响应验证三种入口的 ADK 消息转换、工具调度和终止逻辑。"""

from contextlib import asynccontextmanager
from dataclasses import replace
from functools import partial
import json
from unittest.mock import patch

import httpx

from shared.deepseek_config import load_deepseek
from shared.orders import ORDERS, SCENARIO

OFFLINE_ENV = {
    "DEEPSEEK_API_KEY": "offline-only",
    "DEEPSEEK_MODEL": "offline-model",
    "DEEPSEEK_BASE_URL": "https://offline.invalid/v1",
}
CASES = {"call_1": "DEMO-1001", "call_2": "DEMO-1002", "call_3": "DEMO-9999", "call_4": "invalid"}
PROMPT = SCENARIO["defaultPrompt"]
ANSWER = f"合计 {SCENARIO['expectedTotalAmountCents'] / 100:g} 元"


def offline_http(
    requests: list, *, duplicate_id: bool = False, truncated: bool = False,
) -> httpx.AsyncClient:
    def respond(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        requests.append(body)
        assert str(request.url) == "https://offline.invalid/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer offline-only"
        assert body["model"] == "offline-model" and body["thinking"] == {"type": "disabled"}
        assert [tool["function"]["name"] for tool in body["tools"]] == ["get_order"]
        messages = body["messages"]
        if len(requests) == 1:
            # 同一轮既有过程文字也有四个调用。只有工具结果全部回填后才能给出答案。
            assert any(m["role"] == "system" and SCENARIO["systemPrompt"] in m["content"]
                       for m in messages)
            assert any(m["role"] == "user" and PROMPT in m["content"] for m in messages)
            message = {"role": "assistant", "content": "正在查询", "tool_calls": [
                {"id": "same" if duplicate_id else call_id, "type": "function", "function": {
                    "name": "get_order", "arguments": json.dumps({"orderId": order_id}),
                }} for call_id, order_id in CASES.items()
            ]}
            reason = "tool_calls"
        else:
            # 调用 ID 和业务订单号是两回事。核对原始调用及回传结果，确认没有漏查、串单。
            assert len(requests) == 2
            calls = [call for m in messages for call in m.get("tool_calls", [])]
            assert len(calls) == len(CASES)
            assert {c["id"]: json.loads(c["function"]["arguments"])["orderId"] for c in calls} == CASES
            results = [m for m in messages if m["role"] == "tool"]
            assert len(results) == len(calls)
            replies = {m["tool_call_id"]: json.loads(m["content"]) for m in results}
            for call_id in ("call_1", "call_2"):
                assert replies[call_id] == {"isDemo": True, **ORDERS[CASES[call_id]]}
            assert replies["call_3"]["error"] == "ORDER_NOT_FOUND"
            assert replies["call_4"]["error"] == "INVALID_ORDER_ID"
            total = sum(replies[key]["totalAmountCents"] for key in ("call_1", "call_2"))
            assert total == SCENARIO["expectedTotalAmountCents"]
            message = {"role": "assistant", "content": "合计 42" if truncated else f"合计 {total / 100:g} 元"}
            reason = "length" if truncated else "stop"
        return httpx.Response(200, json={
            "id": "offline", "object": "chat.completion", "created": 0, "model": "offline-model",
            "choices": [{"index": 0, "message": message, "finish_reason": reason}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
        })

    return httpx.AsyncClient(transport=httpx.MockTransport(respond))


@asynccontextmanager
async def offline_client(*, duplicate_id: bool = False, truncated: bool = False):
    from framework.model import DeepSeekClient

    config = load_deepseek(OFFLINE_ENV)
    requests = []
    http = offline_http(requests, duplicate_id=duplicate_id, truncated=truncated)
    async with DeepSeekClient(
        api_key=config.api_key, base_url=config.base_url, http_client=http, max_retries=0,
    ) as client:
        yield config.model, client, requests
    assert http.is_closed


@asynccontextmanager
async def expect_truncation():
    # 模型给出了半截金额，ADK 会同时返回文本和 MAX_TOKENS。两条路径都必须拒绝。
    async with offline_client(truncated=True) as (model, client, requests):
        try:
            yield model, client
        except RuntimeError as error:
            assert "MAX_TOKENS" in str(error) and len(requests) == 2
        else:
            raise AssertionError("模型输出被截断，却仍然给出了最终答案。")


async def check_sdk() -> None:
    from sdk.agent import run_order_agent

    async with offline_client() as (model, client, requests):
        events = [event async for event in run_order_agent(PROMPT, model, client)]
    assert len(requests) == 2
    final = events[-1]
    assert final.is_final_response() and final.content and final.content.parts
    assert final.content.parts[0].text == ANSWER
    async with expect_truncation() as (model, client):
        async for _ in run_order_agent(PROMPT, model, client):
            pass
    print(f"[检查通过] ADK Runner 执行工具、回传结果并生成最终事件，{ANSWER}。已拒绝截断回复。")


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
    from framework.model import DeepSeekClient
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
