"""手写循环和内置 Runner 共用的 DeepSeek 适配。"""

from google.adk.models.llm_response import LlmResponse
from google.genai import types
from openai import AsyncOpenAI


def require_complete(response: LlmResponse) -> None:
    """ADK 会保留因长度上限而截断的文字，此时 error_code 也可能为空。"""
    if response.error_code:
        raise RuntimeError(f"{response.error_code}: {response.error_message}")
    if response.finish_reason not in (None, types.FinishReason.STOP):
        raise RuntimeError(f"模型回复不完整（{response.finish_reason.value}），请检查输出限制。")


class DeepSeekClient(AsyncOpenAI):
    """ADK 2.15 的 OpenAILlm 未开放 extra_body，在发送前补充 DeepSeek 参数。"""

    async def post(self, path, *, body=None, **kwargs):
        if path == "/chat/completions" and isinstance(body, dict):
            # 只为这个端点构造新的请求体，原样保留 ADK 生成的 messages 和 tools。
            # 非思考模式下，多轮工具调用无需额外回传 reasoning_content。
            body = {**body, "thinking": {"type": "disabled"}}
        return await super().post(path, body=body, **kwargs)
