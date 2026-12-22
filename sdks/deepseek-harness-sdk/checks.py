"""本地模拟 Messages 流式响应。请求、工具调度和最终文本提取都经过真实 dsh。

第一轮固定请求两笔正常订单和两个错误用例，第二轮核对 dsh 发回的实际工具结果。
这能验证工具接入和协议转换。模型能否自行选择正确工具需要真实调用来验证。
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from threading import Thread

from shared.deepseek_config import load_deepseek
from shared.orders import ORDERS, SCENARIO

from agent import ORDER_TOOL, run_order_agent

CASES = ("DEMO-1001", "DEMO-1002", "DEMO-9999", "invalid")


def messages_stream(answer: str | None) -> bytes:
    """按 Messages 流式协议生成一轮回复。answer 为空时请求工具，有答案时返回文本。"""
    events = []

    def emit(kind, **fields):
        # 每个 Server-Sent Events 事件由 event 和 data 行组成，空行标记事件结束。
        data = json.dumps({"type": kind, **fields}, ensure_ascii=False)
        events.append(f"event: {kind}\ndata: {data}\n\n")

    emit("message_start", message={
        "id": "orders-answer" if answer else "orders-query", "model": "deepseek-flash",
        "role": "assistant", "type": "message", "content": [], "stop_reason": None,
        "usage": {"input_tokens": 100, "output_tokens": 0},
    })
    if answer:
        emit("content_block_start", index=0, content_block={"type": "text", "text": ""})
        emit("content_block_delta", index=0, delta={"type": "text_delta", "text": answer})
        emit("content_block_stop", index=0)
    else:
        # 每个工具调用占一个独立内容块，参数 JSON 随 input_json_delta 传输。
        # 本测试中每个订单号只查询一次，恰好可以把订单号用作唯一的调用 ID。
        for index, order_id in enumerate(CASES):
            emit("content_block_start", index=index, content_block={
                "type": "tool_use", "id": order_id, "name": ORDER_TOOL, "input": {},
            })
            emit("content_block_delta", index=index, delta={
                "type": "input_json_delta", "partial_json": json.dumps({"orderId": order_id}),
            })
            emit("content_block_stop", index=index)
    # tool_use 让 dsh 执行工具，end_turn 告诉它模型已给出这一轮的最终回答。
    emit("message_delta", delta={"stop_reason": "end_turn" if answer else "tool_use", "stop_sequence": None},
         usage={"output_tokens": 64})
    emit("message_stop")
    return "".join(events).encode()


def answer_from_tools(request: dict) -> str:
    """只用第二次请求带回的工具结果计算合计，原始订单表只用于核对。"""
    # 多个工具的完成顺序可能不同。按 tool_use_id 与上轮的调用配对。
    results = {}
    for message in request["messages"]:
        for block in message["content"]:
            if isinstance(block, dict) and block["type"] == "tool_result":
                content = block["content"]
                text = content if isinstance(content, str) else content[0]["text"]
                # dsh 给 MCP isError 内容加上可读的错误前缀。
                results[block["tool_use_id"]] = json.loads(text.removeprefix("Error: "))
    if set(results) != set(CASES):
        raise ValueError("没有收到四个对应的工具结果")
    lines = []
    total = 0
    for order_id in CASES[:2]:
        order = results[order_id]
        if order != {"isDemo": True, **ORDERS[order_id]}:
            raise ValueError(f"{order_id} 与共享订单不一致")
        total += order["totalAmountCents"]
        lines.append(f"{order_id}，{order['product']}，{order['totalAmountCents'] / 100:g} 元，{order['status']}。")
    if total != SCENARIO["expectedTotalAmountCents"]:
        raise ValueError("合计与共享场景不一致")
    if results["DEMO-9999"].get("error") != "ORDER_NOT_FOUND" or results["invalid"].get("error") != "INVALID_ORDER_ID":
        raise ValueError("未按约定返回订单错误")
    return "\n".join([*lines, f"两笔订单合计 {total / 100:g} 元。"])


def check_agent() -> None:
    print("[离线演示] 本机模拟模型响应，实际运行 DeepSeek Harness 和 MCP 工具。", flush=True)
    replies = []
    errors = []

    class Model(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            try:
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.path != "/anthropic/v1/messages" or len(replies) >= 2:
                    raise ValueError("意外的模型请求")
                if body["model"] != config.model or self.headers.get("x-api-key") != config.api_key:
                    raise ValueError("未使用离线配置中的模型或凭据")
                if not replies:
                    # 第一轮没有工具结果，先检查模型能看到的工具和指令是否符合预期。
                    names = [tool["name"] for tool in body["tools"]]
                    if names != [ORDER_TOOL]:
                        raise ValueError(f"工具列表不符 {names}")
                    if SCENARIO["systemPrompt"] not in json.dumps(body, ensure_ascii=False):
                        raise ValueError("共享系统提示词未生效")
                    answer = None
                else:
                    answer = answer_from_tools(body)
                response = messages_stream(answer)
                replies.append(answer)
            except Exception as error:
                # 请求在 HTTP 服务线程中处理。保留具体的断言错误，交给主线程报告。
                errors.append(error)
                self.send_error(400)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(response)))
            self.end_headers()
            self.wfile.write(response)

    # 只在回环地址接收本机请求。端口 0 让操作系统挑选空闲端口，便于并行运行检查。
    with ThreadingHTTPServer(("127.0.0.1", 0), Model) as server:
        config = load_deepseek({
            "DEEPSEEK_API_KEY": "offline-order-demo",
            "DEEPSEEK_MODEL": "deepseek-flash",
            "DEEPSEEK_BASE_URL": f"http://127.0.0.1:{server.server_port}/v1",
        })
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            result = run_order_agent(
                SCENARIO["defaultPrompt"], api_key=config.api_key, model=config.model,
                base_url=config.anthropic_base_url, timeout=30,
            )
        finally:
            server.shutdown()
            worker.join()
            if errors:
                raise errors[0]
    # 最后确认 SDK 取到的是模型第二轮返回的完整文本，避免只验证服务器收到了请求。
    if len(replies) != 2 or result != replies[-1]:
        raise RuntimeError("Harness 未正确返回最后一轮回答")
    print(f"\n[模拟模型的最终回答]\n{result}\n[检查通过] 订单查询和两个错误分支均符合预期。")
