"""共享演示数据与 Claude Agent SDK 的进程内 MCP 工具。"""

import json
import re
from pathlib import Path
from typing import Any

from claude_agent_sdk import create_sdk_mcp_server, tool
from mcp.types import ToolAnnotations

PROJECT_DIR = Path(__file__).resolve().parent
SHARED_DIR = PROJECT_DIR.parent.parent / "shared"


def load_shared() -> tuple[dict[str, Any], dict[str, Any]]:
    """从脚本所在位置找到共享数据，避免启动目录或 Claude Code 的临时目录影响查找。"""
    orders = json.loads((SHARED_DIR / "orders.json").read_text(encoding="utf-8"))
    scenario = json.loads((SHARED_DIR / "scenario.json").read_text(encoding="utf-8"))
    if not orders or not scenario.get("systemPrompt") or not scenario.get("defaultPrompt"):
        raise ValueError("共享订单或场景配置为空")
    return orders, scenario


def create_order_server(orders: dict[str, Any]):
    """把订单表保存在闭包中。模型只需提供订单号，无法通过工具参数指定数据文件。"""
    # 1. @tool 把名称、用途和参数类型暴露给模型。只读等标记给客户端提供提示，
    #    真正允许哪些操作仍取决于下面的 Python 实现。
    @tool(
        "get_order",
        "根据订单号查询演示订单的商品、数量、金额和状态。金额单位为分。",
        {"orderId": str},
        annotations=ToolAnnotations(
            readOnlyHint=True, destructiveHint=False, openWorldHint=False
        ),
    )
    async def get_order(args: dict[str, Any]) -> dict[str, Any]:
        # 参数类型只能表达“字符串”。业务层还要区分格式错误与订单不存在，
        # 这样模型可以根据错误原因提示用户核对订单号。
        order_id = args["orderId"]
        if not re.fullmatch(r"DEMO-[0-9]{4}", order_id):
            result = {
                "isDemo": True,
                "error": "INVALID_ORDER_ID",
                "message": "订单号格式应为 DEMO- 加四位数字，例如 DEMO-1001。",
            }
        elif order_id not in orders:
            result = {
                "isDemo": True,
                "error": "ORDER_NOT_FOUND",
                "message": f"未找到订单 {order_id}。演示订单仅有 DEMO-1001 和 DEMO-1002。",
            }
        else:
            result = {"isDemo": True, **orders[order_id]}

        # SDK 接受包含文本块的工具结果。保留错误标志和错误详情，
        # 让运行时知道这次查询失败，同时给模型足够信息组织回答。
        return {
            "is_error": "error" in result,
            "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
        }

    # 2. 把工具注册到当前 Python 进程内的 MCP 服务，SDK 负责与 Claude Code 通信。
    return create_sdk_mcp_server(name="orders", version="1.0.0", tools=[get_order])
