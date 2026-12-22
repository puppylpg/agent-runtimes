"""把共享订单查询适配成 AgentScope 工具，并通过回调通知两个示例入口。"""

from collections.abc import Callable
import json
from pathlib import Path

from agentscope.tool import FunctionTool, Toolkit

from shared.orders import SHARED_DIR, get_order as shared_get_order, load_orders, lookup_order

from .models import ToolEvent


def build_toolkit(
    on_tool_event: Callable[[ToolEvent], None] | None = None, *, shared_dir: Path = SHARED_DIR,
) -> Toolkit:
    orders = load_orders(shared_dir)

    # FunctionTool 从签名提取参数，工具说明与其他适配器共用。
    # 数据和回调保存在闭包里，这样模型只需填写 orderId，无权指定读取哪个文件。
    def get_order(orderId: str) -> str:
        arguments = {"orderId": orderId}
        if on_tool_event:
            on_tool_event(ToolEvent("started", "get_order", arguments.copy()))
        # 订单号校验、商品查询和错误码都由六个 Python 项目共用的函数处理。
        result = lookup_order(orderId, orders)
        # 同一笔结果有两个去向。把 JSON 文本交还模型，同时把字典副本发给
        # 观察者，业务程序就可以直接访问金额、状态或错误码，无需解析终端输出。
        output = json.dumps(result, ensure_ascii=False)
        if on_tool_event:
            on_tool_event(ToolEvent("completed", "get_order", arguments.copy(), result.copy()))
        return output

    # 这个查询只读取内存里的订单。若换成修改订单的操作，需要重新评估权限和并发安全。
    tool = FunctionTool(
        get_order, description=shared_get_order.__doc__, is_read_only=True, is_concurrency_safe=True,
    )
    return Toolkit(tools=[tool])
