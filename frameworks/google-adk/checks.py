"""用本地模拟的 Chat Completions 响应验证真实的 ADK 工具循环。"""

import json

import httpx

from agent import DeepSeekClient, run_order_agent
from shared.deepseek_config import load_deepseek
from shared.orders import ORDERS, SCENARIO


async def check() -> None:
    config = load_deepseek({
        "DEEPSEEK_API_KEY": "offline-only",
        "DEEPSEEK_MODEL": "offline-model",
        "DEEPSEEK_BASE_URL": "https://offline.invalid/v1",
    })
    cases = ("DEMO-1001", "DEMO-1002", "DEMO-9999", "invalid")
    requests = []

    def respond(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        requests.append(body)
        assert str(request.url) == "https://offline.invalid/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer offline-only"
        assert body["model"] == config.model and body["thinking"] == {"type": "disabled"}
        assert [tool["function"]["name"] for tool in body["tools"]] == ["get_order"]
        if len(requests) == 1:
            # 第一轮同时请求四次查询，覆盖有效、缺失和格式错误的订单号。
            # 为便于核对，这些模拟调用直接拿各自的订单号作为唯一调用 ID。
            assert any(m["role"] == "system" and SCENARIO["systemPrompt"] in m["content"]
                       for m in body["messages"])
            message = {"role": "assistant", "tool_calls": [
                {"id": order_id, "type": "function", "function": {
                    "name": "get_order", "arguments": json.dumps({"orderId": order_id}),
                }} for order_id in cases
            ]}
            reason = "tool_calls"
        else:
            # 第二轮检查真正回传给模型的消息。按 tool_call_id 配对，
            # 即使同一轮里的工具完成顺序变化，仍能逐笔核对返回值。
            replies = {m["tool_call_id"]: json.loads(m["content"])
                       for m in body["messages"] if m["role"] == "tool"}
            assert set(replies) == set(cases)
            for order_id in cases[:2]:
                assert replies[order_id] == {"isDemo": True, **ORDERS[order_id]}
            assert replies["DEMO-9999"]["error"] == "ORDER_NOT_FOUND"
            assert replies["invalid"]["error"] == "INVALID_ORDER_ID"
            total = sum(replies[order_id]["totalAmountCents"] for order_id in cases[:2])
            assert total == SCENARIO["expectedTotalAmountCents"]
            message = {"role": "assistant", "content": f"合计 {total / 100:g} 元"}
            reason = "stop"
        return httpx.Response(200, json={
            "id": "offline", "object": "chat.completion", "created": 0, "model": config.model,
            "choices": [{"index": 0, "message": message, "finish_reason": reason}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120},
        })

    # 用内存响应替换网络收发，保留真实消息转换、工具执行和事件生成过程。
    http = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    async with DeepSeekClient(
        api_key=config.api_key, base_url=config.base_url, http_client=http, max_retries=0,
    ) as client:
        events = [event async for event in run_order_agent(SCENARIO["defaultPrompt"], config.model, client)]
    assert http.is_closed and len(requests) == 2
    assert events[-1].is_final_response()
    assert events[-1].content.parts[0].text == f"合计 {SCENARIO['expectedTotalAmountCents'] / 100:g} 元"
    print(f"[检查通过] ADK + DeepSeek 请求、工具调度和错误路径，{events[-1].content.parts[0].text}。模型响应由本地模拟。")
