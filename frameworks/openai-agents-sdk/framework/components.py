"""手写循环和内置 Runner 共用相同的模型设置与订单工具。"""

import json
from collections.abc import Callable
from typing import Any

from agents import FunctionTool, ModelSettings, OpenAIChatCompletionsModel, function_tool
from openai import AsyncOpenAI
from openai.types.chat import ChatCompletion

from shared import orders

LookupObserver = Callable[[str, dict[str, Any]], None]


class DeepSeekClient(AsyncOpenAI):
    """在适配器丢弃 finish_reason 前检查回复是否完整。"""

    async def post(self, path: str, **kwargs: Any) -> Any:
        response = await super().post(path, **kwargs)
        if isinstance(response, ChatCompletion) and response.choices:
            if response.choices[0].finish_reason == "length":
                raise RuntimeError("模型输出已截断，无法确认完整的订单回答。")
        return response


def create_model(client: AsyncOpenAI, model: str) -> OpenAIChatCompletionsModel:
    # SDK 内部使用统一的消息类型，由这个适配器收发 Chat Completions 请求。
    return OpenAIChatCompletionsModel(model=model, openai_client=client)


def model_settings() -> ModelSettings:
    # 使用 DeepSeek 非思考模式，下一轮无需额外回传 reasoning_content。
    return ModelSettings(extra_body={"thinking": {"type": "disabled"}})


def order_tool(on_lookup: LookupObserver | None = None) -> FunctionTool:
    # 参数名与类型决定工具 schema。业务错误由查询函数返回，框架异常交给调用者处理。
    @function_tool(strict_mode=False, description_override=orders.get_order.__doc__, failure_error_function=None)
    async def get_order(orderId: str) -> str:
        result = orders.get_order(orderId)
        output = json.dumps(result, ensure_ascii=False)
        if on_lookup is not None:
            on_lookup(orderId, result)
        return output

    return get_order
