"""声明 Agent，交给内置 Runner 管理循环和工具结果。"""

from agents import Agent, Model, RunConfig, Runner

from framework.components import LookupObserver, model_settings, order_tool
from shared.orders import SCENARIO


async def run_order_agent(question: str, model: Model, on_lookup: LookupObserver | None = None) -> str:
    agent = Agent(
        name="订单查询助手",
        instructions=SCENARIO["systemPrompt"],
        model=model,
        model_settings=model_settings(),
        tools=[order_tool(on_lookup)],
    )
    # 与 framework/loop.py 对照。模型调用、调用 ID 配对以及下一轮输入都由 Runner 管理。
    result = await Runner.run(
        agent, input=question, max_turns=6, run_config=RunConfig(tracing_disabled=True),
    )
    return str(result.final_output)
