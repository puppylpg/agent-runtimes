"""Codex、DeepSeek Harness 和 Pi 共用的 stdio MCP 服务。

各运行时用对应示例的 Python 解释器启动 python -m shared.order_mcp。
标准输出承载协议消息，调试日志应写到标准错误。
"""

import json

from mcp.server.fastmcp import FastMCP
from mcp.types import CallToolResult, TextContent, ToolAnnotations

from . import orders

server = FastMCP("orders", log_level="ERROR")


# 参数类型生成模型可见的工具 schema，工具说明沿用共享函数的文档。
@server.tool(
    description=orders.get_order.__doc__,
    annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False),
)
def get_order(orderId: str) -> CallToolResult:
    result = orders.get_order(orderId)
    # MCP 用 isError 标记业务失败。保留 JSON 错误码，模型才能据此解释失败原因。
    return CallToolResult(
        isError="error" in result,
        content=[TextContent(type="text", text=json.dumps(result, ensure_ascii=False))],
    )


if __name__ == "__main__":
    server.run(transport="stdio")
