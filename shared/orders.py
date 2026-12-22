"""订单查询的业务规则。这里不依赖模型、SDK、MCP 或终端输出。"""

import json
from pathlib import Path
import re

SHARED_DIR = Path(__file__).resolve().parent


def load_orders(shared_dir: Path = SHARED_DIR) -> dict:
    """调用方可传入自己的数据目录，例如 AgentScope 订单 SDK 的 shared_dir。"""
    orders = json.loads((Path(shared_dir) / "orders.json").read_text(encoding="utf-8"))
    if not orders:
        raise ValueError("共享订单为空")
    return orders


def load_scenario(shared_dir: Path = SHARED_DIR) -> dict:
    scenario = json.loads((Path(shared_dir) / "scenario.json").read_text(encoding="utf-8"))
    if not scenario.get("systemPrompt") or not scenario.get("defaultPrompt"):
        raise ValueError("场景缺少系统指令或默认问题")
    return scenario


# 默认数据只在进程启动时加载一次。模型看到的工具定义只有 orderId 这一个参数，
# 不能通过工具调用选择数据目录或直接拿到整个订单表。
ORDERS = load_orders()
SCENARIO = load_scenario()


def lookup_order(order_id: str, orders: dict) -> dict:
    """针对指定的订单表查询，业务错误也作为结构化结果返回给调用者。"""
    if not isinstance(order_id, str) or not re.fullmatch(r"DEMO-[0-9]{4}", order_id):
        return {
            "isDemo": True,
            "error": "INVALID_ORDER_ID",
            "message": "订单号格式应为 DEMO- 加四位数字，例如 DEMO-1001。",
        }
    if order_id not in orders:
        # 只为内置演示数据提示可用订单号，避免把自定义订单表中的编号透露给模型。
        message = f"未找到订单 {order_id}。"
        if orders.keys() == ORDERS.keys():
            message += "演示订单仅有 DEMO-1001 和 DEMO-1002。"
        return {
            "isDemo": True,
            "error": "ORDER_NOT_FOUND",
            "message": message,
        }
    # 各适配器可以修改返回的字典，下一次查询仍能拿到原始订单。
    return {**orders[order_id], "isDemo": True}


def get_order(orderId: str) -> dict:
    """根据订单号（如 DEMO-1001）查询演示订单的商品、数量、金额和状态，金额单位为分。"""
    return lookup_order(orderId, ORDERS)
