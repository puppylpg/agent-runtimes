"""两个命令行示例用相同方式展示工具事件。SDK 调用方可以换成自己的回调。"""

import json

from order_sdk import ToolEvent


def print_tool_event(event: ToolEvent) -> None:
    # 每次查询有两条通知，SDK 最终结果里的 tool_calls 只记录完成的那一条。
    if event.phase == "started":
        print(f"[调用工具] {event.name} {json.dumps(event.arguments, ensure_ascii=False)}")
    else:
        print(f"[工具结果] {json.dumps(event.result, ensure_ascii=False)}")
