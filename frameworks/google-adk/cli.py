"""三个入口复用参数解析和错误输出。各自的运行逻辑见对应目录的 main.py。"""

import argparse
import asyncio
from collections.abc import Callable, Coroutine
import sys
from typing import Any

from shared.orders import SCENARIO


def run_cli(
    description: str,
    ask: Callable[[str], Coroutine[Any, Any, None]],
    check: Callable[[], Coroutine[Any, Any, None]],
) -> None:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("prompt", nargs="*", help="自定义问题，省略时查询两笔演示订单")
    parser.add_argument("--check", action="store_true", help="用模拟模型响应检查完整调用链，无需 Key")
    args = parser.parse_args()
    prompt = " ".join(args.prompt).strip() or SCENARIO["defaultPrompt"]
    try:
        asyncio.run(check() if args.check else ask(prompt))
    except KeyboardInterrupt:
        print("\n[已取消]", file=sys.stderr)
        sys.exit(130)
    except Exception as error:
        sys.exit(f"[失败] {error}")
