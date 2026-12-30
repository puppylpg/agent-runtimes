"""业务代码只通过订单 SDK 提问，无需构造 ADK 消息或调度工具。"""

import json

from shared.google_adk.cli import run_cli

from custom_sdk import OrderAgentClient, OrderAgentConfig, OrderRequest, OrderResult


async def answer_order_question(question: str, config: OrderAgentConfig) -> OrderResult:
    async with OrderAgentClient(config) as client:
        return await client.ask(OrderRequest(question=question))


async def ask(prompt: str) -> None:
    config = OrderAgentConfig.from_env()
    print(f"[用户] {prompt}\n[订单 SDK 已启动] model={config.model}")
    result = await answer_order_question(prompt, config)
    # SDK 在问答完成后返回本次查询的完整记录。
    for call in result.tool_calls:
        print(f"[调用工具] {call.name} {json.dumps(call.arguments, ensure_ascii=False)}")
        print(f"[工具结果] {json.dumps(call.result, ensure_ascii=False)}")
    print(f"\n[最终回答]\n{result.answer}")


async def check() -> None:
    from checks import check_custom_sdk

    await check_custom_sdk()


def main() -> None:
    run_cli("通过订单 SDK 查询演示订单", ask, check)


if __name__ == "__main__":
    main()
