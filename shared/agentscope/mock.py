"""用内存 HTTP 响应驱动 AgentScope 的模型适配器和真实订单工具。"""

import asyncio
from contextlib import contextmanager
import json
from unittest.mock import patch

import httpx2 as httpx

from shared.deepseek_config import DeepSeekConfig
from shared.orders import SCENARIO

TEST_ENV = {
    "DEEPSEEK_API_KEY": "offline-check-only",
    "DEEPSEEK_MODEL": "offline-model",
    "DEEPSEEK_BASE_URL": "https://offline.invalid/v1",
}


@contextmanager
def offline_http(config: DeepSeekConfig, *, hang: bool = False, truncated: bool = False):
    requests: list[dict] = []

    async def respond(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert str(request.url) == config.base_url + "/chat/completions"
        assert request.headers["authorization"] == f"Bearer {config.api_key}"
        assert body["thinking"] == {"type": "disabled"}
        requests.append(body)
        if hang:
            # 故意不返回结果，让外层的问答超时机制取消等待，检查异常转换和清理。
            await asyncio.Event().wait()
        # 根据请求中是否已有工具结果来决定响应。新问题应从头开始，
        # 如果上次对话的工具结果被带入，下面的轮数和事件数检查就会失败。
        tool_results = [message for message in body["messages"] if message["role"] == "tool"]
        if not tool_results:
            assert [tool["function"]["name"] for tool in body["tools"]] == ["get_order"]
            message = {
                "role": "assistant", "content": "查询订单中。",
                "tool_calls": [
                    {"id": f"offline-{order_id}", "type": "function", "function": {
                        "name": "get_order", "arguments": json.dumps({"orderId": order_id}),
                    }} for order_id in ("DEMO-1001", "DEMO-1002")
                ],
            }
            reason = "tool_calls"
        else:
            # 只有实际完成两次本地查询并正确回传金额，才会返回模拟的最终回答。
            orders = [json.loads(message["content"]) for message in tool_results]
            calls = [call for m in body["messages"] for call in m.get("tool_calls", [])]
            assert len(tool_results) == len(calls) == 2
            assert {call["id"] for call in calls} == {"offline-DEMO-1001", "offline-DEMO-1002"}
            for result, order in zip(tool_results, orders):
                assert result["tool_call_id"] == f"offline-{order['orderId']}"
            assert sum(order["totalAmountCents"] for order in orders) == SCENARIO["expectedTotalAmountCents"]
            text = "两笔演示订单合计 42" if truncated else "两笔演示订单合计 428 元。"
            message = {"role": "assistant", "content": text}
            reason = "length" if truncated else "stop"
        return httpx.Response(200, json={
            "id": "offline-completion", "object": "chat.completion", "created": 0,
            "model": config.model,
            "choices": [{"index": 0, "message": message, "finish_reason": reason}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        })

    http_client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    # 保留实际模型适配器和结束原因检查，只替换 HTTP 传输。
    with patch("shared.agentscope.components.DefaultAsyncHttpxClient", return_value=http_client):
        yield http_client, requests
