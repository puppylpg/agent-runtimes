"""原生入口复用 SDK 内部的同一份订单工具，不复制数据与查询逻辑。"""

# 阅读工具实现时可从这里跳到 order_sdk/_tools.py。两个入口注册同一个
# get_order 函数，原生入口用 print_tool_event 观察调用，SDK 则通过回调收集结果。
from order_sdk._tools import build_toolkit, load_shared, print_tool_event

ORDERS, SCENARIO = load_shared()

__all__ = ["ORDERS", "SCENARIO", "build_toolkit", "print_tool_event"]
