"""同一份订单数据由仓库 shared/ 提供，工具只做本地只读查询。"""

import json
from pathlib import Path
import re

SHARED_DIR = Path(__file__).resolve().parents[2] / "shared"
ORDERS = json.loads((SHARED_DIR / "orders.json").read_text(encoding="utf-8"))
SCENARIO = json.loads((SHARED_DIR / "scenario.json").read_text(encoding="utf-8"))


# agent.py 把这个普通函数交给 FunctionTool。参数名 orderId 是模型构造
# 调用时使用的字段名，参数类型和下面的说明帮助模型给出符合格式的值。
def get_order(orderId: str) -> dict:
    """根据订单号查询演示订单的商品、数量、金额和状态，金额单位为分。

    Args:
        orderId: 演示订单号，例如 DEMO-1001。

    Returns:
        订单详情，或者包含 error 与 message 的错误信息。
    """
    # 来自模型的输入仍需业务校验。返回字典即可，ADK 会把它包装成函数响应。
    # error 字段让模型区分两种处理方式，提示用户纠正格式，或说明没有对应订单。
    if not isinstance(orderId, str) or not re.fullmatch(r"DEMO-[0-9]{4}", orderId):
        return {
            "isDemo": True,
            "error": "INVALID_ORDER_ID",
            "message": "订单号格式应为 DEMO- 加四位数字，例如 DEMO-1001。",
        }
    if orderId not in ORDERS:
        return {
            "isDemo": True,
            "error": "ORDER_NOT_FOUND",
            "message": f"未找到订单 {orderId}。演示订单仅有 DEMO-1001 和 DEMO-1002。",
        }
    return {"isDemo": True, **ORDERS[orderId]}
