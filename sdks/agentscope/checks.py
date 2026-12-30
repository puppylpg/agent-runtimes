"""检查 Agent.reply 的工具调度、最终文本和结束状态。"""

from collections.abc import Awaitable, Callable
import os
from unittest import TestCase
from unittest.mock import patch

from agentscope.message import Msg, TextBlock, ThinkingBlock, ToolCallBlock, ToolResultBlock
from agentscope.types import ReplyFinishedReason

from shared.agentscope.mock import TEST_ENV, offline_http
from shared.deepseek_config import load_deepseek
from shared.orders import SCENARIO

from agent import completed_answer


async def check_sdk(ask: Callable[[str], Awaitable[str]]) -> None:
    config = load_deepseek(TEST_ENV)
    with offline_http(config) as (client, requests), patch.dict(os.environ, TEST_ENV):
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
