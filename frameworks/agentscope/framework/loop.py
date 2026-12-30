"""自己决定何时调模型、怎样回填工具结果，以及哪条消息能当最终回答。"""

import asyncio
from collections.abc import Callable
from pathlib import Path

from agentscope.message import (
    AssistantMsg, SystemMsg, ToolCallBlock, ToolCallState, ToolResultBlock,
    ToolResultState, UserMsg,
)
from agentscope.model import ChatResponse, DeepSeekChatModel, FinishedReason
from agentscope.state import AgentState
from agentscope.tool import Toolkit, ToolResponse

from shared.orders import SHARED_DIR, load_scenario
from shared.agentscope.components import LoopError, ToolEvent, build_toolkit


async def invoke(toolkit: Toolkit, call: ToolCallBlock, state: AgentState) -> ToolResultBlock:
    # 手写循环直接调 Toolkit，不经过 Agent.reply 的权限检查。这里只开放一个只读工具。
    if call.name != "get_order":
        raise LoopError("execution", f"不支持的工具：{call.name}")
    response = None
    async for chunk in toolkit.call_tool(call, state=state):
        # 忽略增量块，只把 Toolkit 累积好的完整结果写回一次。
        if isinstance(chunk, ToolResponse):
            response = chunk
    if response is None or response.state != ToolResultState.SUCCESS:
        raise LoopError("execution", f"工具 {call.name} 执行失败。")
    # 未知订单等业务错误也是有效查询结果，模型仍可据此回答。
    call.state = ToolCallState.FINISHED
    return ToolResultBlock(id=call.id, name=call.name, output=response.content, state=response.state)


async def run_loop(
    model: DeepSeekChatModel, question: str, *, max_iters: int = 6,
    shared_dir: Path = SHARED_DIR, on_tool_event: Callable[[ToolEvent], None] | None = None,
) -> str:
    # 每个问题都有独立的消息历史和工具状态，允许调用方复用同一个模型连接。
    toolkit = build_toolkit(on_tool_event, shared_dir=shared_dir)
    schemas = await toolkit.get_tool_schemas()
    state = AgentState()
    history = [
        SystemMsg(name="system", content=load_scenario(shared_dir)["systemPrompt"]),
        UserMsg(name="user", content=question),
    ]

    for _ in range(max_iters):
        reply = await model(messages=history, tools=schemas)
        if not isinstance(reply, ChatResponse) or not reply.is_last:
            raise LoopError("incomplete", "本例需要完整的非流式模型响应。")
        if reply.finished_reason == FinishedReason.INTERRUPTED:
            # AgentScope 模型会把任务取消转换为中断状态，恢复取消才能让 asyncio.timeout 生效。
            raise asyncio.CancelledError

        calls = [block for block in reply.content if isinstance(block, ToolCallBlock)]
        if not calls:
            answer = "\n".join(block.text for block in reply.content if block.type == "text").strip()
            if not answer:
                raise LoopError("empty_answer", "模型没有返回工具调用或最终文本。")
            return answer

        # 一条回复可以同时给出过渡文本和多个工具调用。先保留原始调用，再按 id 配对所有结果。
        if any(not call.id for call in calls) or len({call.id for call in calls}) != len(calls):
            raise LoopError("execution", "同一轮工具调用需要非空且唯一的 id。")
        turn = AssistantMsg(name="order_assistant", content=[*reply.content])
        for call in calls:
            turn.content.append(await invoke(toolkit, call, state))
        # AgentScope 的 DeepSeek 格式化器会将该消息拆成 assistant 和对应的多条 tool 消息。
        history.append(turn)

    raise LoopError("incomplete", f"达到 {max_iters} 轮模型调用上限，仍未得到最终回答。")
