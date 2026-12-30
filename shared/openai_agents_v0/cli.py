"""三个命令行入口共用的参数和输出格式。业务 SDK 不依赖这里。"""

import argparse
import asyncio
import json
import sys
from collections.abc import Callable, Coroutine
from typing import Any

from shared.orders import SCENARIO


def print_lookup(order_id: str, result: dict[str, Any]) -> None:
    print(f"[调用工具] get_order {json.dumps({'orderId': order_id}, ensure_ascii=False)}")
    print(f"[工具结果] {json.dumps(result, ensure_ascii=False)}")


def launch(description: str, run: Callable[[str], Coroutine[Any, Any, str]]) -> None:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("prompt", nargs="*", help="自定义问题，省略时查询两笔演示订单")
    parser.add_argument("--mock_llm", action="store_true", help="模拟模型回复，实际调用本地订单工具，无需 API Key")
    args = parser.parse_args()
    try:
        if args.mock_llm:
            from .mock import check
            asyncio.run(check(run))
        else:
            answer = asyncio.run(run(" ".join(args.prompt).strip() or SCENARIO["defaultPrompt"]))
            print(f"\n[最终回答]\n{answer}")
    except KeyboardInterrupt:
        print("\n[已取消]", file=sys.stderr)
        sys.exit(130)
    except Exception as error:
        print(f"[失败] {error}", file=sys.stderr)
        sys.exit(1)
