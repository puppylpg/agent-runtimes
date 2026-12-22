"""将共享的订单查询函数接入 Claude Agent SDK 的进程内 MCP 服务。"""

import json
from typing import Any

from claude_agent_sdk import create_sdk_mcp_server, tool
from mcp.types import ToolAnnotations

from shared.orders import get_order


# @tool 的第一个参数决定模型看到的工具名。Claude SDK 把参数打包成字典交给回调。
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
    return create_sdk_mcp_server(name="orders", version="1.0.0", tools=[claude_get_order])
