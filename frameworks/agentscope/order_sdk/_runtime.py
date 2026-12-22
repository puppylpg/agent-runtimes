"""框架组装层：权限、工具、模型、循环限制和框架消息转换。"""

import asyncio
from collections.abc import Callable
from pathlib import Path

from agentscope.agent import Agent, ReActConfig
from agentscope.credential import DeepSeekCredential
from agentscope.message import Msg, UserMsg
from agentscope.model import DeepSeekChatModel
from agentscope.permission import PermissionContext, PermissionMode
from agentscope.state import AgentState

from shared.orders import SHARED_DIR, load_scenario

from ._tools import build_toolkit
from .models import OrderAgentConfig, OrderAgentError, ToolEvent


def create_model(config: OrderAgentConfig) -> DeepSeekChatModel:
    # DeepSeekChatModel 负责在 AgentScope 消息和 Chat Completions 请求之间转换。
    # 关闭思考模式后，工具调用的后续请求无需额外携带 reasoning_content。
    return DeepSeekChatModel(
        credential=DeepSeekCredential(api_key=config.api_key, base_url=config.base_url),
        model=config.model,
        parameters=DeepSeekChatModel.Parameters(thinking_enable=False),
        stream=False,
        # 模型适配器和底层客户端都可能重试。示例关闭两层自动重试，方便定位首次失败。
        max_retries=0,
        client_kwargs={"timeout": config.request_timeout, "max_retries": 0},
    )


def build_agent(
    model: DeepSeekChatModel, *, max_iters: int = 6, shared_dir: Path = SHARED_DIR,
    on_tool_event: Callable[[ToolEvent], None] | None = None,
) -> Agent:
    # 对照原生入口 agent.py。SDK 统一选择角色、权限和工具，再把调用方传入的
    # 迭代上限、数据目录和事件回调应用到这一次会话中。
    scenario = load_scenario(shared_dir)
    return Agent(
        name="order_assistant",
        system_prompt=scenario["systemPrompt"],
        model=model,
        toolkit=build_toolkit(on_tool_event, shared_dir=shared_dir),
        state=AgentState(permission_context=PermissionContext(mode=PermissionMode.DONT_ASK)),
        react_config=ReActConfig(max_iters=max_iters),
    )


def final_text(message: Msg) -> str:
    # 一条消息可能依次包含“正在查询”、工具调用、查询结果和“合计 428 元”。
    # 每次遇到工具边界就丢弃之前的说明，只保留最后一次工具交互之后的文本块。
    text_parts = []
    for block in message.content:
        if block.type in ("tool_call", "tool_result"):
            text_parts.clear()
        elif block.type == "text":
            text_parts.append(block.text)
    return "\n".join(text_parts).strip()


def completed_answer(result: Msg) -> str:
    # 达到迭代上限时消息里也可能有文本。先检查结束原因，再提取用户可见的回答。
    if result.finished_reason != "completed":
        detail = result.error.message if result.error else ""
        raise OrderAgentError("incomplete", f"Agent 未完成任务（{result.finished_reason}）：{detail}")
    answer = final_text(result)
    if not answer:
        raise OrderAgentError("empty_answer", "Agent 已结束，但没有返回最终文本回答。")
    return answer


async def run_agent(agent: Agent, question: str, timeout_seconds: float) -> str:
    try:
        async with asyncio.timeout(timeout_seconds) as timeout:
            result = await agent.reply(UserMsg(name="user", content=question))
        # AgentScope 可能把取消转换成 interrupted，而不是抛出 CancelledError。
        if timeout.expired():
            raise TimeoutError
    except TimeoutError as error:
        raise OrderAgentError("timeout", f"Agent 执行超过 {timeout_seconds:g} 秒。") from error
    return completed_answer(result)
