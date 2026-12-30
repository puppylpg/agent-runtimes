"""将共享的订单查询函数接入 Claude Agent SDK 的进程内 MCP 服务。"""

import json
from typing import Any

from claude_agent_sdk import create_sdk_mcp_server, tool
from mcp.types import ToolAnnotations

from shared.orders import get_order


# @tool 注册的是 MCP 服务内的短名称。Claude Code 向模型暴露的完整名称是
# mcp__orders__get_order，SDK 按服务名找到 orders，再把参数字典交给回调。
@tool(
    "get_order",
    get_order.__doc__,
    {"orderId": str},
    annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False),
)
async def claude_get_order(args: dict[str, Any]) -> dict[str, Any]:
    result = get_order(args["orderId"])
    # 订单号校验和查询已经完成。这里只把业务结果转成 Claude SDK 接受的文本块和错误标志。
    return {
        "is_error": "error" in result,
        "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
    }


def create_order_server():
    # Claude Code 经 stdout 发来 mcp_message，SDK 在这里注册的服务上执行工具，
    # 再把结果写回子进程的 stdin。整个过程无需单独启动订单服务进程。
    return create_sdk_mcp_server(name="orders", version="1.0.0", tools=[claude_get_order])
