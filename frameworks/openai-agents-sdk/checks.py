"""模拟模型网络请求，保留真实的适配器、工具、手写循环或 Runner 和 SDK。"""

import json
import os
from collections.abc import Awaitable, Callable
from unittest.mock import patch

from openai import AsyncOpenAI
from openai.types.chat import ChatCompletion

from shared.orders import SCENARIO, get_order


async def check(run: Callable[[str], Awaitable[str]]) -> None:
    # 一次模型回复请求两笔订单，再分别检查订单不存在和非法编号。
    for order_ids in (["DEMO-1001", "DEMO-1002"], ["DEMO-9999"], ["invalid"]):
        calls = [
            {"id": f"call_{i}", "type": "function", "function": {
                "name": "get_order", "arguments": json.dumps({"orderId": order_id}),
            }}
            for i, order_id in enumerate(order_ids)
        ]
        expected = [get_order(order_id) for order_id in order_ids]
        if len(expected) == 2:
            total = sum(row["totalAmountCents"] for row in expected)
            if total != SCENARIO["expectedTotalAmountCents"]:
                raise RuntimeError("演示订单合计金额不符合预期。")
            final = f"合计 {total / 100:g} 元"
        else:
            final = expected[0]["error"]

        async def respond(path, *, body, options, **kwargs):
            if path != "/chat/completions" or options["extra_json"]["thinking"] != {"type": "disabled"}:
                raise RuntimeError("DeepSeek 请求路径或思考模式有误。")
            if [t["function"]["name"] for t in body["tools"]] != ["get_order"]:
                raise RuntimeError("未正确注册 get_order。")
            messages = body["messages"]
            if messages[-1]["role"] == "user":
                message = {"role": "assistant", "content": None, "tool_calls": calls}
                reason = "tool_calls"
            else:
                # 模型能按调用 ID 取回每个结果。检查传入的消息，防止仅凭预设回答通过。
                outputs = [m for m in messages if m["role"] == "tool"]
                returned = {m["tool_call_id"]: json.loads(m["content"]) for m in outputs}
                requested = [c for m in messages for c in m.get("tool_calls", [])]
                if requested != calls or len(outputs) != len(calls) or returned != {
                    call["id"]: row for call, row in zip(calls, expected, strict=True)
                }:
                    raise RuntimeError("下一轮请求缺少原始调用或工具结果，或 ID 配对有误。")
                message = {"role": "assistant", "content": final}
                reason = "stop"
            return ChatCompletion.model_validate({
                "id": "offline", "object": "chat.completion", "model": "offline", "created": 1,
                "choices": [{"index": 0, "message": message, "finish_reason": reason}],
            })

        env = {"DEEPSEEK_API_KEY": "offline", "DEEPSEEK_MODEL": "offline",
               "DEEPSEEK_BASE_URL": "https://offline.invalid"}
        with patch.dict(os.environ, env), patch.object(AsyncOpenAI, "post", side_effect=respond) as post:
            answer = await run("查询 " + " 和 ".join(order_ids))
            if post.await_count != 2 or answer != final:
                raise RuntimeError("模型轮数或最终回答有误。")
        print(f"[模拟回答] {answer}")
    print("[检查通过] 多工具回填、合计 428 元、未知订单和非法格式，未请求真实模型。")
