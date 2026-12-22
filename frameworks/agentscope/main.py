# 原生入口。运行完整的订单问答，或用 --check 单独验证 Toolkit 调度。

import argparse
import asyncio
import json
import sys

from shared.orders import SCENARIO, load_scenario

from order_sdk import OrderAgentConfig


async def check_tools() -> None:
    from agentscope.message import ToolCallBlock, ToolResultState
    from agentscope.state import AgentState
    from agentscope.tool import ToolResponse

    from display import print_tool_event
    from order_sdk._tools import build_toolkit

    toolkit = build_toolkit(print_tool_event)
    # 从模型能看到的工具定义入手，检查 Python 函数是否按预期名称注册。
    schemas = await toolkit.get_tool_schemas()
    if [item["function"]["name"] for item in schemas] != ["get_order"]:
        raise RuntimeError("工具注册结果不符合预期。")

    async def invoke(order_id: str) -> dict:
        # 手工构造模型发出的调用请求。id 关联一次调用和对应结果，
        # name 用来定位函数，input 则是序列化的函数参数。
        call = ToolCallBlock(id=f"check-{order_id}", name="get_order", input=json.dumps({"orderId": order_id}))
        response = None
        # 经过实际 Toolkit 调度层，覆盖参数解码、FunctionTool 包装和结果累积。
        async for chunk in toolkit.call_tool(call, state=AgentState()):
            if isinstance(chunk, ToolResponse):
                response = chunk
        # 这里先检查框架是否执行成功。订单不存在仍属于一次执行成功的查询，
        # 它在返回内容里带有业务错误码，交给下方的用例单独核对。
        if response is None or response.state != ToolResultState.SUCCESS:
            raise RuntimeError(f"工具执行失败：{order_id}")
        return json.loads("".join(block.text for block in response.content if block.type == "text"))

    first = await invoke("DEMO-1001")
    second = await invoke("DEMO-1002")
    missing = await invoke("DEMO-9999")
    invalid = await invoke("invalid")
    if first.get("orderId") != "DEMO-1001" or second.get("orderId") != "DEMO-1002":
        raise RuntimeError("订单工具未返回预期订单。")
    if first["totalAmountCents"] + second["totalAmountCents"] != SCENARIO["expectedTotalAmountCents"]:
        raise RuntimeError("共享订单金额与预期合计不一致。")
    if missing.get("error") != "ORDER_NOT_FOUND" or invalid.get("error") != "INVALID_ORDER_ID":
        raise RuntimeError("订单工具错误路径检查失败。")
    print("[检查通过] Toolkit 调度、两笔订单、合计 428 元、未知订单和非法格式；未调用模型。")


def main() -> None:
    parser = argparse.ArgumentParser(description="AgentScope 2.0 订单查询 Agent 示例")
    parser.add_argument("prompt", nargs="*", help="自定义问题；省略时查询两笔演示订单并计算合计")
    parser.add_argument("--check", action="store_true", help="无需 API Key 的本地工具检查，不调用模型")
    args = parser.parse_args()
    if args.check:
        asyncio.run(check_tools())
        return

    config = OrderAgentConfig.from_env()
    prompt = " ".join(args.prompt).strip() or load_scenario(config.shared_dir)["defaultPrompt"]

    from agent import run_order_agent

    print(f"[用户] {prompt}\n[Agent 已启动] model={config.model}")
    answer = asyncio.run(run_order_agent(prompt, config))
    print(f"\n[最终回答]\n{answer}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[已取消]", file=sys.stderr)
        sys.exit(130)
    except Exception as error:
        print(f"[失败] {error}", file=sys.stderr)
        sys.exit(1)
