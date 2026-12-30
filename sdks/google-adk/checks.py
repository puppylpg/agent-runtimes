"""用本地工具检查 Runner 的最终事件和输出截断处理。"""

from shared.google_adk.mock import ANSWER, PROMPT, expect_truncation, offline_client

from agent import run_order_agent


async def check_sdk() -> None:
    async with offline_client() as (model, client, requests):
        events = [event async for event in run_order_agent(PROMPT, model, client)]
    assert len(requests) == 2
    final = events[-1]
    assert final.is_final_response() and final.content and final.content.parts
    assert final.content.parts[0].text == ANSWER
    async with expect_truncation() as (model, client):
        async for _ in run_order_agent(PROMPT, model, client):
            pass
    print(f"[检查通过] ADK Runner 执行工具、回传结果并生成最终事件，{ANSWER}。已拒绝截断回复。")
