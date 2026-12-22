"""将同一个模型和工具交给 Agent.reply。"""

import asyncio

from shared.deepseek_config import load_deepseek

from cli import launch, parse_args
from framework.components import create_model
from .agent import run_preset


async def ask(question: str) -> str:
    config = load_deepseek()
    print(f"[用户] {question}\n[内置循环] model={config.model}")
    model = create_model(config)
    try:
        return await run_preset(model, question)
    finally:
        await model.client.close()


def main() -> None:
    args = parse_args("用 AgentScope 内置循环查询订单")
    if args.check:
        from checks import check_preset
        asyncio.run(check_preset())
        return
    answer = asyncio.run(ask(args.prompt))
    print(f"\n[最终回答]\n{answer}")


if __name__ == "__main__":
    launch(main)
