"""手写订单 Agent Loop。ADK 负责转换消息和执行工具，应用决定每轮怎么走。"""

from collections.abc import Callable
from contextlib import aclosing
from typing import Any

from google.adk.agents.invocation_context import InvocationContext, new_invocation_context_id
from google.adk.integrations.openai import OpenAILlm
from google.adk.models.llm_request import LlmRequest
from google.adk.sessions import InMemorySessionService
from google.adk.tools import FunctionTool, ToolContext
from google.genai import types

from shared.orders import SCENARIO, get_order
from shared.google_adk.model import DeepSeekClient, require_complete


class CallLimitExceeded(RuntimeError):
    """达到模型调用上限时仍没有最终答案。"""


async def run_order_agent(
    prompt: str,
    model: str,
    client: DeepSeekClient,
    *,
    max_llm_calls: int = 6,
    on_tool_result: Callable[[str, dict[str, Any], dict[str, Any]], None] | None = None,
) -> str:
    llm = OpenAILlm(model=model, client=client)
    question = types.Content(role="user", parts=[types.Part(text=prompt)])
    request = LlmRequest(model=model, contents=[question])
    request.append_instructions([SCENARIO["systemPrompt"]])
    # 同时生成发给模型的工具声明和本地调度表 request.tools_dict。
    request.append_tools([FunctionTool(get_order)])

    # ToolContext 需要一次独立的调用上下文。对话历史由下面的 request.contents 保存。
    sessions = InMemorySessionService()
    invocation = InvocationContext(
        invocation_id=new_invocation_context_id(),
        session_service=sessions,
        session=await sessions.create_session(app_name="order_demo", user_id="demo-user"),
        user_content=question,
    )

    for _ in range(max_llm_calls):
        # 非流式 OpenAILlm 每次只产出一条完整的回复。
        async with aclosing(llm.generate_content_async(request, stream=False)) as responses:
            response = await anext(responses)
        require_complete(response)
        if not response.content or not response.content.parts:
            raise RuntimeError("模型未返回消息。")

        parts = response.content.parts
        calls = [part.function_call for part in parts if part.function_call]
        if not calls:
            answer = "".join(part.text or "" for part in parts if not part.thought).strip()
            if not answer:
                raise RuntimeError("模型未返回最终文本。")
            return answer

        # 带有工具调用的消息即使有文字也还没结束。先保留模型的原始调用，
        # 再按每次调用的 id 回传结果，同一轮可以有多笔订单。
        request.contents.append(response.content)
        call_ids = {call.id for call in calls if call.id}
        if len(call_ids) != len(calls):
            raise RuntimeError("工具调用 ID 缺失或重复。")
        replies: list[types.Part] = []
        for call in calls:
            if not call.name or call.name not in request.tools_dict:
                raise RuntimeError(f"工具未注册（{call.name}）。")
            tool = request.tools_dict[call.name]
            args = call.args or {}
            result = await tool.run_async(
                args=args, tool_context=ToolContext(invocation, function_call_id=call.id),
            )
            if on_tool_result:
                on_tool_result(call.name, args, result)
            reply = types.FunctionResponse(id=call.id, name=call.name, response=result)
            replies.append(types.Part(function_response=reply))
        request.contents.append(types.Content(role="user", parts=replies))

    raise CallLimitExceeded(f"模型调用已达 {max_llm_calls} 次，仍未得到最终答案。")
