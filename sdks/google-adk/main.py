"""直接运行内置 Runner，消费框架事件。"""

from contextlib import aclosing
import json

from shared.deepseek_config import load_deepseek
from shared.google_adk.cli import run_cli


async def ask(prompt: str) -> None:
    from shared.google_adk.model import DeepSeekClient
    from agent import run_order_agent

    config = load_deepseek()
    print(f"[用户] {prompt}\n[Agent 已启动] model={config.model}")
    final_answer = None
    # 两个上下文按相反顺序退出。即使消费事件时抛出异常，aclosing 也会
    # 先关闭异步生成器、触发 Runner 的清理逻辑，然后再关闭网络客户端。
    async with (
        DeepSeekClient(
            api_key=config.api_key, base_url=config.base_url, timeout=60, max_retries=0,
        ) as client,
        aclosing(run_order_agent(prompt, config.model, client)) as events,
    ):
        async for event in events:
            # 这里只订阅事件并打印。Runner 已负责调度，若在此再次调用
            # get_order 就会让相同的工具请求执行两遍。
            for call in event.get_function_calls():
                print(f"[调用工具] {call.name} {json.dumps(call.args, ensure_ascii=False)}")
            for response in event.get_function_responses():
                print(f"[工具结果] {json.dumps(response.response, ensure_ascii=False)}")
            # 工具调用之前模型也可能输出说明文字，用 ADK 的事件标记筛选回答。
            if event.is_final_response() and event.content:
                # 不显示模型的 thought parts，只提取最终回答文本。
                final_answer = "".join(
                    part.text or ""
                    for part in event.content.parts or []
                    if not part.thought
                ).strip()
    if not final_answer:
        raise RuntimeError("Agent 已结束，但没有返回最终文本回答。")
    print(f"\n[最终回答]\n{final_answer}")


async def check() -> None:
    from checks import check_sdk

    await check_sdk()


def main() -> None:
    run_cli("Google ADK 内置 Runner 订单助手", ask, check)


if __name__ == "__main__":
    main()
