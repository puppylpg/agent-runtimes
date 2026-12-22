"""离线契约检查：MockTransport 代替模型服务，真实框架执行工具循环。"""

import asyncio
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
from agentscope.message import Msg, TextBlock, ThinkingBlock, ToolCallBlock, ToolResultBlock

from order_sdk import OrderAgentClient, OrderAgentConfig, OrderAgentError, OrderRequest
from order_sdk import _runtime
from order_sdk._tools import load_shared
from sdk_demo import answer_order_question


def expect_error(code: str, operation) -> None:
    try:
        operation()
    except OrderAgentError as error:
        assert error.code == code, error.code
    else:
        raise AssertionError(f"应当抛出 {code}")


async def expect_async_error(code: str, operation) -> None:
    try:
        await operation
    except OrderAgentError as error:
        assert error.code == code, error.code
    else:
        raise AssertionError(f"应当抛出 {code}")


def offline_model(config: OrderAgentConfig, *, hang: bool = False):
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
            assert sum(order["totalAmountCents"] for order in orders) == 42800
            message = {"role": "assistant", "content": "两笔演示订单合计 428 元。"}
            reason = "stop"
        return httpx.Response(200, json={
            "id": "offline-completion", "object": "chat.completion", "created": 0,
            "model": config.model,
            "choices": [{"index": 0, "message": message, "finish_reason": reason}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        })

    http_client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    # 保留真实 DeepSeek 适配器及参数，只替换 HTTP 传输。
    from openai import AsyncClient
    with patch("openai.AsyncClient", side_effect=lambda **kwargs: AsyncClient(http_client=http_client, **kwargs)):
        model = _runtime.create_model(config)
    return model, http_client, requests


async def check_sdk() -> None:
    # 只传虚构环境字典；不读 .env、真实 Key 或模型服务。
    config = OrderAgentConfig.from_env({
        "DEEPSEEK_API_KEY": "offline-check-only",
        "DEEPSEEK_MODEL": "offline-model",
        "DEEPSEEK_BASE_URL": "https://offline.invalid/v1",
    })
    assert config.model == "offline-model" and config.base_url == "https://offline.invalid/v1"
    assert "offline-check-only" not in repr(config)
    _, scenario = load_shared(config.shared_dir)
    request = OrderRequest(scenario["defaultPrompt"])
    for invalid in ({}, {"DEEPSEEK_API_KEY": " "}):
        try:
            OrderAgentConfig.from_env(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError("缺 Key 必须失败")

    model, http_client, requests = offline_model(config)
    with patch.object(_runtime, "create_model", return_value=model):
        # 真正调用业务消费者，再穿过 SDK → AgentScope → FunctionTool。
        result = await answer_order_question(request.question, config)
    assert result.answer == "两笔演示订单合计 428 元。"
    assert result.model == config.model and result.is_demo and len(result.tool_calls) == 2
    assert {event.result["orderId"] for event in result.tool_calls} == {"DEMO-1001", "DEMO-1002"}
    assert len(requests) == 2 and http_client.is_closed
    assert requests[0]["model"] == config.model

    model, http_client, requests = offline_model(config)
    with patch.object(_runtime, "create_model", return_value=model):
        client = OrderAgentClient(config)
        await expect_async_error("lifecycle", client.ask(request))
        async with client:
            for _ in range(2):
                answer = await client.ask(request)
                assert len(answer.tool_calls) == 2
        await client.aclose()  # 幂等关闭
        await expect_async_error("lifecycle", client.ask(request))
    assert http_client.is_closed and len(requests) == 4
    # 每个问题发两次请求，所以索引 2 对应第二个问题的首轮请求。
    assert not any(message["role"] == "tool" for message in requests[2]["messages"])

    # 只允许一次迭代就无法完成第二轮总结。SDK 应报告未完成，避免把中间文本当答案。
    limited = replace(config, max_iters=1)
    model, http_client, _ = offline_model(limited)
    with patch.object(_runtime, "create_model", return_value=model):
        await expect_async_error("incomplete", answer_order_question(request.question, limited))
    assert http_client.is_closed

    short = replace(config, run_timeout=0.02)
    model, http_client, _ = offline_model(short, hang=True)
    with patch.object(_runtime, "create_model", return_value=model):
        await expect_async_error("timeout", answer_order_question(request.question, short))
    assert http_client.is_closed

    # 配置的数据目录无法加载时，错误转换为业务异常，连接仍由上下文释放。
    with TemporaryDirectory(prefix="order-sdk-empty-") as directory:
        missing_data = replace(config, shared_dir=Path(directory))
        model, http_client, requests = offline_model(missing_data)
        with patch.object(_runtime, "create_model", return_value=model):
            await expect_async_error("execution", answer_order_question(request.question, missing_data))
        assert http_client.is_closed and not requests

    # 单独构造一条包含多种内容块的框架消息，验证最终回答提取和异常结束处理。
    base = Msg(name="test", role="assistant", finished_reason="completed", content=[
        ThinkingBlock(thinking="internal"), TextBlock(text="中间说明"),
        ToolCallBlock(id="local", name="get_order", input="{}"),
        ToolResultBlock(id="local", name="get_order", output="{}"),
        TextBlock(text="最终回答"),
    ])
    assert _runtime.completed_answer(base) == "最终回答"
    for status in ("error", "interrupted", "exceed_max_iters", None):
        expect_error("incomplete", lambda: _runtime.completed_answer(base.model_copy(update={"finished_reason": status})))
    expect_error("empty_answer", lambda: _runtime.completed_answer(base.model_copy(update={"content": []})))

    print("[检查通过] SDK 配置、业务消费者、真实 AgentScope 工具循环、独立请求、结果过滤、完成状态、超时与关闭；所有模型响应由内存 MockTransport 提供。")
