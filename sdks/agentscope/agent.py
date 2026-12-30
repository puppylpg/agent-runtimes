"""由 AgentScope 自带的 Agent.reply 推进模型和工具之间的循环。"""

import asyncio

from agentscope.agent import Agent, ReActConfig
from agentscope.message import Msg, UserMsg
from agentscope.model import DeepSeekChatModel
from agentscope.permission import PermissionContext, PermissionMode
from agentscope.state import AgentState

from shared.orders import SCENARIO
from shared.agentscope.cli import print_tool_event
from shared.agentscope.components import build_toolkit


def build_agent(model: DeepSeekChatModel) -> Agent:
    # 模型负责选择动作，Toolkit 保存可执行的函数，AgentState 保存本次对话的状态。
    # 这三个对象在这里组装，直到调用 reply() 时才会开始向模型提问。
    return Agent(
        name="order_assistant",
        system_prompt=SCENARIO["systemPrompt"],
        model=model,
        toolkit=build_toolkit(print_tool_event),
        # 本例只有只读查询。DONT_ASK 会拒绝仍需人工确认的操作，避免命令行等待输入。
        state=AgentState(permission_context=PermissionContext(mode=PermissionMode.DONT_ASK)),
        # 每次迭代里模型可以发起多个查询。限制迭代次数，防止反复调用工具。
        react_config=ReActConfig(max_iters=6),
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
        raise RuntimeError(f"Agent 未完成任务（{result.finished_reason}）：{detail}")
    answer = final_text(result)
    if not answer:
        raise RuntimeError("Agent 已结束，但没有返回最终文本回答。")
    return answer


async def run_with_sdk(model: DeepSeekChatModel, question: str) -> str:
    agent = build_agent(model)
    # 对照 frameworks/agentscope/framework/loop.py 中每次只请求一次模型的 await model(...)。
    # 这里由同一 Python 进程中的 Agent 反复调模型和 Toolkit，返回的消息可包含多次查询。
    async with asyncio.timeout(180) as timeout:
        result = await agent.reply(UserMsg(name="user", content=question))
    # 框架可能把超时造成的取消转换成一条中断消息。
    if timeout.expired():
        raise TimeoutError("Agent 执行超过 180 秒。")
    return completed_answer(result)
