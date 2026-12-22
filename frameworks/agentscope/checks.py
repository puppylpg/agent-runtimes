"""离线契约检查：MockTransport 代替模型服务，真实框架执行工具循环。"""

import asyncio
from contextlib import contextmanager
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import httpx2 as httpx
from agentscope.message import Msg, TextBlock, ThinkingBlock, ToolCallBlock, ToolResultBlock
from agentscope.state import AgentState
from agentscope.types import ReplyFinishedReason

from shared.deepseek_config import DeepSeekConfig, load_deepseek
from shared.orders import SCENARIO, load_scenario

from order_sdk import OrderAgentClient, OrderAgentConfig, OrderAgentError, OrderRequest
from demo.main import answer_order_question
from framework.components import LoopError, build_toolkit, create_model
from framework.loop import invoke, run_loop
from preset.agent import completed_answer

TEST_ENV = {
    "DEEPSEEK_API_KEY": "offline-check-only",
    "DEEPSEEK_MODEL": "offline-model",
    "DEEPSEEK_BASE_URL": "https://offline.invalid/v1",
}


async def expect_async_error(code: str, operation) -> None:
    try:
        await operation
    except OrderAgentError as error:
        assert error.code == code, error.code
    else:
        raise AssertionError(f"应当抛出 {code}")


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
    with patch("framework.components.DefaultAsyncHttpxClient", return_value=http_client):
        yield http_client, requests


async def check_sdk() -> None:
    # 只传虚构环境字典；不读 .env、真实 Key 或模型服务。
    config = OrderAgentConfig.from_env(TEST_ENV)
    assert config.model == "offline-model" and config.base_url == "https://offline.invalid/v1"
    assert "offline-check-only" not in repr(config)
    scenario = load_scenario(config.shared_dir)
    request = OrderRequest(scenario["defaultPrompt"])
    for invalid in ({}, {"DEEPSEEK_API_KEY": " "}):
        try:
            OrderAgentConfig.from_env(invalid)
        except ValueError:
            pass
        else:
            raise AssertionError("缺 Key 必须失败")

    with offline_http(config) as (http_client, requests):
        # 真正调用业务消费者，再穿过 SDK → AgentScope → FunctionTool。
        result = await answer_order_question(request.question, config)
    assert result.answer == "两笔演示订单合计 428 元。"
    assert result.model == config.model and result.is_demo and len(result.tool_calls) == 2
    ids = {event.result["orderId"] for event in result.tool_calls if event.result is not None}
    assert ids == {"DEMO-1001", "DEMO-1002"}
    assert len(requests) == 2 and http_client.is_closed
    assert requests[0]["model"] == config.model

    with offline_http(config) as (http_client, requests):
        events = []
        client = OrderAgentClient(config, on_tool_event=events.append)
        await expect_async_error("lifecycle", client.ask(request))
        async with client:
            for _ in range(2):
                events.clear()
                answer = await client.ask(request)
                assert [event.phase for event in events] == ["started", "completed"] * 2
                assert answer.tool_calls == tuple(events[1::2])
        await client.aclose()  # 幂等关闭
        await expect_async_error("lifecycle", client.ask(request))
    assert http_client.is_closed and len(requests) == 4
    # 每个问题发两次请求，所以索引 2 对应第二个问题的首轮请求。
    assert not any(message["role"] == "tool" for message in requests[2]["messages"])

    # 只允许一次迭代就无法完成第二轮总结。SDK 应报告未完成，避免把中间文本当答案。
    limited = replace(config, max_iters=1)
    with offline_http(limited) as (http_client, requests):
        await expect_async_error("incomplete", answer_order_question(request.question, limited))
    assert http_client.is_closed and len(requests) == 1

    with offline_http(config, truncated=True) as (http_client, requests):
        async with OrderAgentClient(config) as client:
            await expect_async_error("incomplete", client.ask(request))
    assert http_client.is_closed and len(requests) == 2

    short = replace(config, run_timeout=0.02)
    with offline_http(short, hang=True) as (http_client, requests):
        await expect_async_error("timeout", answer_order_question(request.question, short))
    assert http_client.is_closed

    # 配置的数据目录无法加载时，错误转换为业务异常，连接仍由上下文释放。
    with TemporaryDirectory(prefix="order-sdk-empty-") as directory:
        missing_data = replace(config, shared_dir=Path(directory))
        with offline_http(missing_data) as (http_client, requests):
            await expect_async_error("execution", answer_order_question(request.question, missing_data))
        assert http_client.is_closed and not requests

    print("[检查通过] demo → order_sdk → 手写循环，覆盖请求隔离、工具记录、轮数上限、超时与关闭。")


async def check_framework() -> None:
    from framework.main import ask

    config = load_deepseek(TEST_ENV)
    question = SCENARIO["defaultPrompt"]
    with offline_http(config) as (client, requests), patch("framework.main.load_deepseek", return_value=config):
        answer = await ask(question)
    assert answer == "两笔演示订单合计 428 元。"
    assert len(requests) == 2 and client.is_closed
    assert [m["role"] for m in requests[1]["messages"]] == ["system", "user", "assistant", "tool", "tool"]
    # 第一轮还有工具调用时，不能把“查询订单中”当作最终回答或越过上限继续请求。
    with offline_http(config) as (client, requests):
        model = create_model(config)
        try:
            with TestCase().assertRaises(LoopError) as caught:
                await run_loop(model, question, max_iters=1)
            assert caught.exception.code == "incomplete" and len(requests) == 1
        finally:
            await model.client.close()
    # 最后一条消息有文本，但金额被截成了“42”。不能把它当作完成的 428 元回答。
    with offline_http(config, truncated=True) as (client, requests):
        model = create_model(config)
        try:
            with TestCase().assertRaisesRegex(LoopError, "length") as caught:
                await run_loop(model, question)
            assert caught.exception.code == "incomplete" and len(requests) == 2
        finally:
            await model.client.close()
    print("[检查通过] 手写循环，验证了调用 ID、工具结果回传、最终回答、截断及轮数上限。")


async def check_preset() -> None:
    from preset.main import ask

    await check_tools()
    config = load_deepseek(TEST_ENV)
    with offline_http(config) as (client, requests), patch("preset.main.load_deepseek", return_value=config):
        answer = await ask(SCENARIO["defaultPrompt"])
    assert answer == "两笔演示订单合计 428 元。"
    assert len(requests) == 2 and client.is_closed

    # 单独构造一条包含多种内容块的框架消息，验证最终回答提取和异常结束处理。
    base = Msg(name="test", role="assistant", finished_reason=ReplyFinishedReason.COMPLETED, content=[
        ThinkingBlock(thinking="internal"), TextBlock(text="中间说明"),
        ToolCallBlock(id="local", name="get_order", input="{}"),
        ToolResultBlock(id="local", name="get_order", output="{}"),
        TextBlock(text="最终回答"),
    ])
    assert completed_answer(base) == "最终回答"
    for status in ("error", "interrupted", "exceed_max_iters", None):
        with TestCase().assertRaisesRegex(RuntimeError, "未完成任务"):
            completed_answer(base.model_copy(update={"finished_reason": status}))
    with TestCase().assertRaisesRegex(RuntimeError, "没有返回最终文本"):
        completed_answer(base.model_copy(update={"content": []}))
    print("[检查通过] Agent.reply 内置循环，验证了工具回传、最终回答过滤和异常结束状态。")


async def check_tools() -> None:
    toolkit = build_toolkit()
    # 从模型能看到的工具定义入手，检查 Python 函数是否按预期名称注册。
    schemas = await toolkit.get_tool_schemas()
    if [item["function"]["name"] for item in schemas] != ["get_order"]:
        raise RuntimeError("工具注册结果不符合预期。")

    async def lookup(order_id: str) -> dict:
        # 手工构造模型发出的调用请求。id 关联一次调用和对应结果，
        # name 用来定位函数，input 则是序列化的函数参数。
        call = ToolCallBlock(id=f"check-{order_id}", name="get_order", input=json.dumps({"orderId": order_id}))
        result = await invoke(toolkit, call, AgentState())
        assert result.id == call.id and isinstance(result.output, list)
        return json.loads("".join(block.text for block in result.output if block.type == "text"))

    first = await lookup("DEMO-1001")
    second = await lookup("DEMO-1002")
    missing = await lookup("DEMO-9999")
    invalid = await lookup("invalid")
    if first.get("orderId") != "DEMO-1001" or second.get("orderId") != "DEMO-1002":
        raise RuntimeError("订单工具未返回预期订单。")
    if first["totalAmountCents"] + second["totalAmountCents"] != SCENARIO["expectedTotalAmountCents"]:
        raise RuntimeError("共享订单金额与预期合计不一致。")
    if missing.get("error") != "ORDER_NOT_FOUND" or invalid.get("error") != "INVALID_ORDER_ID":
        raise RuntimeError("订单工具错误路径检查失败。")
    print("[检查通过] Toolkit 调度、两笔订单、合计 428 元、未知订单和非法格式；未调用模型。")
