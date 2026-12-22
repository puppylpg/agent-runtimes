"""供 Codex 调用的本地 MCP 服务。标准输出承载协议消息，调试日志应写到标准错误。"""

import json
from pathlib import Path
import re

from mcp.server.fastmcp import FastMCP
from mcp.types import CallToolResult, TextContent, ToolAnnotations

SHARED_DIR = Path(__file__).resolve().parents[2] / "shared"
ORDERS = json.loads((SHARED_DIR / "orders.json").read_text(encoding="utf-8"))
SCENARIO = json.loads((SHARED_DIR / "scenario.json").read_text(encoding="utf-8"))
server = FastMCP("orders", log_level="ERROR")


def lookup_order(order_id: str) -> dict:
    """独立的业务查询逻辑。接入数据库时可以替换这里，同时保留下面的 MCP 接口。"""
    if not re.fullmatch(r"DEMO-[0-9]{4}", order_id):
        return {"isDemo": True, "error": "INVALID_ORDER_ID", "message": "订单号格式应为 DEMO- 加四位数字，例如 DEMO-1001。"}
    if order_id not in ORDERS:
        return {"isDemo": True, "error": "ORDER_NOT_FOUND", "message": f"未找到订单 {order_id}。演示订单仅有 DEMO-1001 和 DEMO-1002。"}
    return {"isDemo": True, **ORDERS[order_id]}


# FastMCP 根据函数名、类型注解和文档字符串生成工具定义。
# 参数名 orderId 也是模型在调用时必须填写的 JSON 字段名。
@server.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False))
def get_order(orderId: str) -> CallToolResult:
    """根据演示订单号（例如 DEMO-1001）查询商品、数量、金额和状态；金额单位为分。"""
    result = lookup_order(orderId)
    # 查询失败仍然是一条有效的 MCP 响应。通过 isError 和错误码告知模型，
    # 让它可以基于“未找到订单”等事实继续回答。
    return CallToolResult(
        isError="error" in result,
        content=[TextContent(type="text", text=json.dumps(result, ensure_ascii=False))],
    )


if __name__ == "__main__":
    # 入口脚本会导入 SCENARIO，只有把 tools.py 作为独立进程启动时才进入协议循环。
    server.run(transport="stdio")
