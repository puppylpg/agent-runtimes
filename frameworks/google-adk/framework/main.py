"""逐轮执行手写的订单循环。"""

import json

from shared.deepseek_config import load_deepseek
from shared.google_adk.cli import run_cli


def show_order(name: str, arguments: dict, result: dict) -> None:
    print(f"[调用工具] {name} {json.dumps(arguments, ensure_ascii=False)}")
    print(f"[工具结果] {json.dumps(result, ensure_ascii=False)}")


async def ask(prompt: str) -> None:
    from .loop import run_order_agent
    from shared.google_adk.model import DeepSeekClient

    config = load_deepseek()
    print(f"[用户] {prompt}\n[Agent 已启动] model={config.model}")
    async with DeepSeekClient(
        api_key=config.api_key, base_url=config.base_url, timeout=60, max_retries=0,
    ) as client:
        answer = await run_order_agent(prompt, config.model, client, on_tool_result=show_order)
    print(f"\n[最终回答]\n{answer}")


async def check() -> None:
    from checks import check_framework

    await check_framework()


def main() -> None:
    run_cli("Google ADK 手写订单循环", ask, check)


if __name__ == "__main__":
    main()
