"""只模拟 Chat Completions 服务。Pi、MCP 服务、订单查询和两次 HTTP 请求都实际执行。"""

import asyncio
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from threading import Thread
from typing import Any

from shared.deepseek_config import load_deepseek
from shared.orders import ORDERS, SCENARIO

from agent import ORDER_TOOL, run_order_agent, text_content

# 四次调用共用一个工具，靠 ID 匹配查询结果，不依赖完成顺序。
CASES = {
    "call_keyboard": "DEMO-1001",
    "call_mouse": "DEMO-1002",
    "call_missing": "DEMO-9999",
    "call_invalid": "invalid",
}


def completion_stream(model: str, answer: str | None) -> bytes:
    """第一轮让 Pi 调用工具，第二轮返回根据实际工具结果算出的答案。"""
    if answer is None:
        calls = [
            {
                "index": index, "id": call_id, "type": "function",
                "function": {"name": ORDER_TOOL, "arguments": json.dumps({"orderId": order_id})},
            }
            for index, (call_id, order_id) in enumerate(CASES.items())
        ]
        delta = {"tool_calls": calls}
        reason = "tool_calls"
    else:
        delta = {"content": answer}
        reason = "stop"

    def chunk(data: dict[str, Any], finish: str | None = None) -> str:
        event = {
            "id": "chatcmpl-order", "object": "chat.completion.chunk", "model": model,
            "choices": [{"index": 0, "delta": data, "finish_reason": finish}],
        }
        return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return (chunk({"role": "assistant", **delta}) + chunk({}, reason) + "data: [DONE]\n\n").encode()


def answer_from_tools(messages: list[dict[str, Any]]) -> str:
    """核对第二次请求里的调用记录和结果，金额只取自 Pi 回填的消息。"""
    calls = [call for msg in messages if msg["role"] == "assistant" for call in msg["tool_calls"]]
    requested = {call["id"]: json.loads(call["function"]["arguments"])["orderId"] for call in calls}
    if requested != CASES or len(calls) != len(CASES):
        raise ValueError("第二次请求没有保留原始工具调用")
    outputs = [msg for msg in messages if msg["role"] == "tool"]
    results = {msg["tool_call_id"]: json.loads(msg["content"]) for msg in outputs}
    if results.keys() != CASES.keys() or len(outputs) != len(CASES):
        raise ValueError("工具结果的调用 ID 有缺失或重复")
    if results["call_missing"].get("error") != "ORDER_NOT_FOUND":
        raise ValueError("未正确处理不存在的订单")
    if results["call_invalid"].get("error") != "INVALID_ORDER_ID":
        raise ValueError("未正确处理非法订单号")

    lines = []
    total = 0
    for call_id in ("call_keyboard", "call_mouse"):
        order = results[call_id]
        order_id = CASES[call_id]
        if order != {**ORDERS[order_id], "isDemo": True}:
            raise ValueError(f"{order_id} 与共享订单不一致")
        total += order["totalAmountCents"]
        lines.append(f"{order_id}，{order['product']}，{order['totalAmountCents'] / 100:g} 元，{order['status']}。")
    if total != SCENARIO["expectedTotalAmountCents"]:
        raise ValueError("合计与共享场景不一致")
    return "\n".join([*lines, f"两笔订单合计 {total / 100:g} 元。"])


def check_agent() -> None:
    print("[离线演示] 启动 Pi 和订单 MCP 服务，用本机模拟模型查验两次请求。", flush=True)
    replies = []
    errors = []

    class Model(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: object) -> None:
            pass

        def do_POST(self) -> None:
            try:
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.path != "/v1/chat/completions" or len(replies) >= 2:
                    raise ValueError("意外的模型请求")
                if self.headers.get("Authorization") != f"Bearer {config.api_key}" or body["model"] != config.model:
                    raise ValueError("未使用离线配置中的模型或凭据")
                if not body["stream"] or body["thinking"] != {"type": "disabled"}:
                    raise ValueError("应使用流式响应和非思考模式")
                if [tool["function"]["name"] for tool in body["tools"]] != [ORDER_TOOL]:
                    raise ValueError("应只向模型提供订单工具")
                messages = body["messages"]
                if not replies:
                    if (
                        [msg["role"] for msg in messages] != ["system", "user"]
                        or SCENARIO["systemPrompt"] not in messages[0]["content"]
                        or text_content(messages[1]) != SCENARIO["defaultPrompt"]
                    ):
                        raise ValueError("未使用共享提示词或默认问题")
                    answer = None
                else:
                    answer = answer_from_tools(messages)
                response = completion_stream(config.model, answer)
                replies.append(answer)
            except Exception as error:
                errors.append(error)
                self.send_error(400)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(response)))
            self.end_headers()
            self.wfile.write(response)

    with ThreadingHTTPServer(("127.0.0.1", 0), Model) as server:
        config = load_deepseek({
            "DEEPSEEK_API_KEY": "offline-order-demo",
            "DEEPSEEK_BASE_URL": f"http://127.0.0.1:{server.server_port}/v1",
        })
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            result = asyncio.run(run_order_agent(SCENARIO["defaultPrompt"], config, timeout=30))
        finally:
            server.shutdown()
            worker.join()
            if errors:
                raise errors[0]
    if len(replies) != 2 or result != replies[-1]:
        raise RuntimeError("Pi 未正确返回最后一轮回答")
    print(f"\n[模拟模型的最终回答]\n{result}\n[检查通过] 四次调用按 ID 配对正确，两个错误分支符合预期。")
