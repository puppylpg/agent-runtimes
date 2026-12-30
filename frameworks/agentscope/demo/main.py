"""业务消费者：不导入 AgentScope，使用自有订单 SDK 的配置/请求/结果接口。"""

import asyncio

from shared.agentscope.cli import launch, parse_args, print_tool_event

from custom_sdk import OrderAgentClient, OrderAgentConfig, OrderRequest, OrderResult


async def answer_order_question(question: str, config: OrderAgentConfig) -> OrderResult:
    # 在异步应用中直接 await 本函数即可。async with 负责初始化和释放模型连接。
    # 如需连续处理多个独立问题，可以在同一上下文内多次调用 client.ask()。
    async with OrderAgentClient(config, on_tool_event=print_tool_event) as client:
        return await client.ask(OrderRequest(question=question))


def main() -> None:
    args = parse_args("通过自己封装的 custom_sdk 查询订单")
    if args.mock_llm:
        from checks import check_custom_sdk
        asyncio.run(check_custom_sdk())
        return

    config = OrderAgentConfig.from_env()
    question = args.prompt
    print(f"[用户] {question}\n[自有 SDK 已启动] model={config.model}")
    result = asyncio.run(answer_order_question(question, config))
    print(f"\n[最终回答]\n{result.answer}")
    print(f"[SDK 结果] 工具执行 {len(result.tool_calls)} 次，演示数据={result.is_demo}")


if __name__ == "__main__":
    launch(main)
