"""从模型和 Toolkit 开始，逐轮推进问答。"""

import asyncio

from shared.deepseek_config import load_deepseek
from shared.agentscope.cli import launch, parse_args, print_tool_event
from shared.agentscope.components import create_model

from .loop import run_loop


async def ask(question: str) -> str:
    config = load_deepseek()
    print(f"[用户] {question}\n[手写循环] model={config.model}")
    model = create_model(config)
    try:
        async with asyncio.timeout(180):
            return await run_loop(model, question, on_tool_event=print_tool_event)
    finally:
        await model.client.close()


def main() -> None:
    args = parse_args("用 AgentScope 手写订单查询循环")
    if args.mock_llm:
        from checks import check_framework
        asyncio.run(check_framework())
        return
    answer = asyncio.run(ask(args.prompt))
    print(f"\n[最终回答]\n{answer}")


if __name__ == "__main__":
    launch(main)
