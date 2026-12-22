"""唯一的订单工具实现；原生入口和 SDK 共同注册它。"""

from collections.abc import Callable
import json
from pathlib import Path
import re

from agentscope.tool import FunctionTool, Toolkit

from .models import DEFAULT_SHARED_DIR, ToolEvent

def load_shared(shared_dir: Path = DEFAULT_SHARED_DIR) -> tuple[dict, dict]:
    directory = Path(shared_dir)
    orders = json.loads((directory / "orders.json").read_text(encoding="utf-8"))
    scenario = json.loads((directory / "scenario.json").read_text(encoding="utf-8"))
    return orders, scenario


def lookup_order(order_id: str, orders: dict) -> dict:
    # 独立的业务函数便于单测。校验失败时返回可读的错误信息，让模型能解释查询结果。
    if not isinstance(order_id, str) or not re.fullmatch(r"DEMO-[0-9]{4}", order_id):
        return {"isDemo": True, "error": "INVALID_ORDER_ID", "message": "订单号格式应为 DEMO- 加四位数字，例如 DEMO-1001。"}
    if order_id not in orders:
        return {"isDemo": True, "error": "ORDER_NOT_FOUND", "message": f"未找到订单 {order_id}。演示订单仅有 DEMO-1001 和 DEMO-1002。"}
    return {"isDemo": True, **orders[order_id]}


def print_tool_event(event: ToolEvent) -> None:
    if event.phase == "started":
        print(f"[调用工具] {event.name} {json.dumps(event.arguments, ensure_ascii=False)}")
    else:
        print(f"[工具结果] {json.dumps(event.result, ensure_ascii=False)}")


def build_toolkit(on_tool_event: Callable[[ToolEvent], None] | None = None, *, shared_dir: Path = DEFAULT_SHARED_DIR) -> Toolkit:
    orders, _ = load_shared(shared_dir)

    # FunctionTool 会从签名和 docstring 提取工具说明及参数 schema。
    # 数据和回调保存在闭包里，这样模型只需填写 orderId，无权指定读取哪个文件。
    def get_order(orderId: str) -> str:
        """根据订单号查询演示订单的商品、数量、金额和状态，金额单位为分。

        Args:
            orderId: 演示订单号，例如 DEMO-1001。
        """
        arguments = {"orderId": orderId}
        if on_tool_event:
            on_tool_event(ToolEvent("started", "get_order", arguments.copy()))
        result = lookup_order(orderId, orders)
        # 同一笔结果有两个去向。把 JSON 文本交还模型，同时把字典副本发给
        # 观察者，业务程序就可以直接访问金额、状态或错误码，无需解析终端输出。
        output = json.dumps(result, ensure_ascii=False)
        if on_tool_event:
            on_tool_event(ToolEvent("completed", "get_order", arguments.copy(), result.copy()))
        return output

    # 这个查询只读取内存里的订单。若换成修改订单的操作，需要重新评估权限和并发安全。
    return Toolkit(tools=[FunctionTool(get_order, is_read_only=True, is_concurrency_safe=True)])
