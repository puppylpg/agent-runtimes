"""通过 Pi 的 RPC 接口演示订单查询。"""

import argparse
import asyncio
import sys

from shared.deepseek_config import load_deepseek
from shared.orders import SCENARIO

from agent import run_order_agent


def main() -> None:
    parser = argparse.ArgumentParser(description="Pi RPC 订单助手（Python）")
    parser.add_argument("prompt", nargs="*", help="订单问题，默认查询两笔订单并合计")
    parser.add_argument("--mock_llm", action="store_true", help="模拟模型回复，实际运行 Pi 和 MCP 工具，无需 API Key")
    args = parser.parse_args()
    if args.mock_llm:
        from checks import check_agent

        check_agent()
        return

    config = load_deepseek()
    prompt = " ".join(args.prompt).strip() or SCENARIO["defaultPrompt"]
    print(f"[用户] {prompt}\n[Pi RPC] model={config.model}", flush=True)
    answer = asyncio.run(run_order_agent(prompt, config))
    print(f"\n[最终回答]\n{answer}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[已取消]", file=sys.stderr)
        sys.exit(130)
    except Exception as error:
        print(f"[失败] {error}", file=sys.stderr)
        sys.exit(1)
