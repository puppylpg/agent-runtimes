"""业务调用方使用订单接口，不需要认识模型适配器、工具格式和消息历史。"""

from shared.openai_agents_v0.cli import launch, print_lookup

from custom_sdk import OrderAgentClient, OrderAgentConfig, OrderRequest


async def run(question: str) -> str:
    config = OrderAgentConfig.from_env()
    print(f"[用户] {question}\n[订单 SDK] model={config.model}")
    async with OrderAgentClient(config) as client:
        result = await client.ask(OrderRequest(question=question))

    # 展示的是 SDK 记录的查询，业务方无需再执行工具。
    for lookup in result.tool_calls:
        print_lookup(lookup.order_id, lookup.result)
    return result.answer


if __name__ == "__main__":
    launch("通过订单 SDK 查询订单", run)
