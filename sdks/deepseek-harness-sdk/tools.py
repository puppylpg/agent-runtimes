"""只读订单 MCP 服务。标准输出承载 MCP 协议消息，调试日志应写到标准错误。"""

import json
from pathlib import Path
import re

from mcp.server.fastmcp import FastMCP
from mcp.types import CallToolResult, TextContent, ToolAnnotations

# 工具进程由 dsh 在临时工作目录中启动。按脚本位置定位共享数据，方便不同入口复用。
PROJECT_DIR = Path(__file__).resolve().parent
SHARED_DIR = PROJECT_DIR.parents[1] / "shared"
ORDERS = json.loads((SHARED_DIR / "orders.json").read_text(encoding="utf-8"))
SCENARIO = json.loads((SHARED_DIR / "scenario.json").read_text(encoding="utf-8"))
server = FastMCP("orders", log_level="ERROR")


# FastMCP 用函数名、参数注解和文档字符串生成模型能看到的工具定义。
# readOnlyHint 描述工具用途，真正的只读行为取决于下面的实现。
@server.tool(annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False))
def get_order(orderId: str) -> CallToolResult:
    """按订单号（如 DEMO-1001）查询虚构订单的商品、数量、金额（分）与状态。"""
    if not re.fullmatch(r"DEMO-[0-9]{4}", orderId):
        data = {"error": "INVALID_ORDER_ID", "message": "订单号格式应为 DEMO- 加四位数字，例如 DEMO-1001。"}
    elif orderId not in ORDERS:
        data = {"error": "ORDER_NOT_FOUND", "message": f"未找到订单 {orderId}。演示订单仅有 DEMO-1001 和 DEMO-1002。"}
    else:
        data = ORDERS[orderId]
    # 把查询失败作为有效的工具结果返回。调用方可以区分订单号格式有误、
    # 订单不存在等业务问题与 MCP 进程退出、协议中断等运行问题。
    return CallToolResult(
        isError="error" in data,
        content=[TextContent(type="text", text=json.dumps({"isDemo": True, **data}, ensure_ascii=False))],
    )


if __name__ == "__main__":
    # 只有 dsh 将这个文件作为脚本启动时才进入服务循环，导入场景数据时无需启动服务。
    server.run(transport="stdio")
