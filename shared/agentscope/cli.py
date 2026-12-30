"""三个命令行入口共用的参数、输出格式和退出码。"""

import argparse
from collections.abc import Callable
import json
import sys
from typing import TYPE_CHECKING

from shared.orders import SCENARIO

if TYPE_CHECKING:
    from shared.agentscope.components import ToolEvent


def parse_args(description: str) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("prompt", nargs="*", help="自定义订单问题，省略时查询两笔演示订单并计算合计")
    parser.add_argument("--mock_llm", action="store_true", help="模拟模型回复，实际调用本地订单工具，无需 API Key")
    args = parser.parse_args()
    args.prompt = " ".join(args.prompt).strip() or SCENARIO["defaultPrompt"]
    return args


def print_tool_event(event: "ToolEvent") -> None:
    if event.phase == "started":
        print(f"[调用工具] {event.name} {json.dumps(event.arguments, ensure_ascii=False)}")
    else:
        print(f"[工具结果] {json.dumps(event.result, ensure_ascii=False)}")


def launch(main: Callable[[], None]) -> None:
    try:
        main()
    except KeyboardInterrupt:
        print("\n[已取消]", file=sys.stderr)
        sys.exit(130)
    except Exception as error:
        print(f"[失败] {error or type(error).__name__}", file=sys.stderr)
        sys.exit(1)
