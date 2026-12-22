"""将共享的演示订单查询函数注册为 SDK function tool。"""

import json
import re
from pathlib import Path
from typing import Any

from agents import function_tool

SHARED_DIR = Path(__file__).resolve().parents[2] / "shared"
ORDERS = json.loads((SHARED_DIR / "orders.json").read_text(encoding="utf-8"))
SCENARIO = json.loads((SHARED_DIR / "scenario.json").read_text(encoding="utf-8"))


def lookup_order(order_id: str) -> dict[str, Any]:
    """本地业务函数；实际项目可替换为数据库或业务 API 查询。"""
    # 类型标注只约束输入是字符串。格式是否有效、订单是否存在由业务代码判断。
    # 将两类错误作为数据返回，模型就能据此提醒用户检查订单号。
    if not re.fullmatch(r"DEMO-[0-9]{4}", order_id):
        return {
            "isDemo": True,
            "error": "INVALID_ORDER_ID",
            "message": "订单号格式应为 DEMO- 加四位数字，例如 DEMO-1001。",
        }
    if order_id not in ORDERS:
        return {
            "isDemo": True,
            "error": "ORDER_NOT_FOUND",
            "message": f"未找到订单 {order_id}。演示订单仅有 DEMO-1001 和 DEMO-1002。",
        }
    return {"isDemo": True, **ORDERS[order_id]}


# 装饰器根据函数名、参数类型和 docstring 生成模型可见的工具说明与 JSON Schema。
# 参数名 orderId 会原样出现在调用参数中，进入函数后再交给本地查询逻辑。
# DeepSeek 的严格工具模式需要单独的 Beta 地址，这里使用标准接口。
@function_tool(strict_mode=False)
async def get_order(orderId: str) -> str:
    """查询演示订单的商品、数量、金额和状态，金额单位为分。

    Args:
        orderId: 演示订单号，例如 DEMO-1001 或 DEMO-1002。
    """
    print(f"[调用工具] get_order {json.dumps({'orderId': orderId}, ensure_ascii=False)}")
    # 终端输出方便人观察，Runner 通过返回值拿到下一轮要发给模型的 JSON 文本。
    result = json.dumps(lookup_order(orderId), ensure_ascii=False)
    print(f"[工具结果] {result}")
    return result
