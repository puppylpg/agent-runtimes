"""手写循环和内置循环共用的模型与只读工具。"""

from collections.abc import Callable
from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any, Literal

from agentscope.credential import DeepSeekCredential
from agentscope.message import TextBlock
from agentscope.model import DeepSeekChatModel
from agentscope.tool import FunctionTool, ToolChunk, Toolkit
from httpx2 import Response
from openai import DefaultAsyncHttpxClient
from pydantic import SecretStr

from shared.deepseek_config import DeepSeekConfig
from shared.orders import SHARED_DIR, get_order as shared_get_order, load_orders, lookup_order


class LoopError(RuntimeError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


async def check_completion(response: Response) -> None:
    # AgentScope 2.0.12 的 DeepSeek 适配器只保留 completed/interrupted。
    # 在非流式响应被转换前，拒绝截断的金额和工具参数。
    if not response.is_success:
        return  # HTTP 错误交给模型客户端处理。
    await response.aread()
    choices = response.json().get("choices")
    if choices and choices[0].get("finish_reason") in {"length", "content_filter"}:
        raise LoopError("incomplete", f"模型回复不完整（{choices[0]['finish_reason']}）。")


def create_model(config: DeepSeekConfig, *, request_timeout: float = 60) -> DeepSeekChatModel:
    http_client = DefaultAsyncHttpxClient(timeout=request_timeout)
    http_client.event_hooks["response"].append(check_completion)
    # DeepSeekChatModel 负责在 AgentScope 消息和 Chat Completions 请求之间转换。
    # 关闭思考模式后，工具调用的后续请求无需额外携带 reasoning_content。
    return DeepSeekChatModel(
        credential=DeepSeekCredential(api_key=SecretStr(config.api_key), base_url=config.base_url),
        model=config.model,
        parameters=DeepSeekChatModel.Parameters(thinking_enable=False),
        stream=False,
        # 模型适配器和底层客户端都可能重试。示例关闭两层自动重试，方便定位首次失败。
        max_retries=0,
        client_kwargs={"http_client": http_client, "timeout": request_timeout, "max_retries": 0},
    )


@dataclass(frozen=True)
class ToolEvent:
    # started 时只有参数，completed 时 result 中才有查询结果或业务错误。
    phase: Literal["started", "completed"]
    name: str
    arguments: dict[str, Any]
    result: dict[str, Any] | None = None


def build_toolkit(
    on_tool_event: Callable[[ToolEvent], None] | None = None, *, shared_dir: Path = SHARED_DIR,
) -> Toolkit:
    orders = load_orders(shared_dir)

    # FunctionTool 从签名提取参数，工具说明与其他适配器共用。
    # 数据和回调保存在闭包里，这样模型只需填写 orderId，无权指定读取哪个文件。
    def get_order(orderId: str) -> ToolChunk:
        arguments = {"orderId": orderId}
        if on_tool_event:
            on_tool_event(ToolEvent("started", "get_order", arguments.copy()))
        # 各 Python 示例共用 lookup_order 校验订单号、查询商品并返回错误码。
        result = lookup_order(orderId, orders)
        # 同一笔结果有两个去向。把 JSON 文本交还模型，同时把字典副本发给
        # 观察者，业务程序就可以直接访问金额、状态或错误码，无需解析终端输出。
        output = json.dumps(result, ensure_ascii=False)
        if on_tool_event:
            on_tool_event(ToolEvent("completed", "get_order", arguments.copy(), result.copy()))
        return ToolChunk(content=[TextBlock(text=output)])

    # 这个查询只读取内存里的订单。若换成修改订单的操作，需要重新评估权限和并发安全。
    tool = FunctionTool(
        get_order, description=shared_get_order.__doc__, is_read_only=True, is_concurrency_safe=True,
    )
    return Toolkit(tools=[tool])
