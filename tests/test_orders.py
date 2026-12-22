"""不安装任何 Agent SDK 也可以单独验证共享工具的行为。"""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from shared.orders import get_order, load_orders, lookup_order


class OrderToolTests(unittest.TestCase):
    def test_lookup_does_not_modify_next_result(self):
        result = get_order(orderId="DEMO-1001")
        result["status"] = "仅本次调用修改"
        self.assertEqual(get_order("DEMO-1001")["status"], "待发货")

    def test_invalid_and_unknown_are_different(self):
        for value in (None, 1001, "DEMO-1", "DEMO-１００１", "DEMO-1001\n"):
            with self.subTest(value=value):
                self.assertEqual(get_order(value)["error"], "INVALID_ORDER_ID")
        self.assertEqual(get_order("DEMO-9999")["error"], "ORDER_NOT_FOUND")

    def test_custom_orders_are_isolated(self):
        with TemporaryDirectory() as directory:
            data = {"DEMO-0007": {"orderId": "DEMO-0007", "product": "测试商品"}}
            (Path(directory) / "orders.json").write_text(json.dumps(data), encoding="utf-8")
            orders = load_orders(Path(directory))
        self.assertEqual(lookup_order("DEMO-0007", orders), {"isDemo": True, **data["DEMO-0007"]})
        self.assertEqual(get_order("DEMO-0007")["error"], "ORDER_NOT_FOUND")
        missing = lookup_order("DEMO-1001", orders)
        self.assertEqual(missing["error"], "ORDER_NOT_FOUND")
        self.assertNotIn("DEMO-0007", missing["message"])
