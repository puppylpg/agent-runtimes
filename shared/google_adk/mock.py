"""用内存 HTTP 响应验证三种入口的 ADK 消息转换、工具调度和终止逻辑。"""

from contextlib import asynccontextmanager
import json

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
    from shared.google_adk.model import DeepSeekClient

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
