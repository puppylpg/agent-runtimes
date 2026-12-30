"""声明 Agent，交给内置 Runner 管理循环和工具结果。"""

from agents import Agent, Model, RunConfig, Runner

from shared.openai_agents_v0.components import LookupObserver, model_settings, order_tool
from shared.orders import SCENARIO


async def run_order_agent(question: str, model: Model, on_lookup: LookupObserver | None = None) -> str:
    agent = Agent(
        name="订单查询助手",
        instructions=SCENARIO["systemPrompt"],
        model=model,
        model_settings=model_settings(),
        tools=[order_tool(on_lookup)],
    )
    # v0 由 Python Runner 管理工具调用 ID 和下一轮输入。对照 sdks/openai-agents-sdk-v1/，
    # 新入口 Agent.run() 也在本进程里运行，推进循环的代码换成了 Rust Codex Core。
    result = await Runner.run(
        agent, input=question, max_turns=6, run_config=RunConfig(tracing_disabled=True),
    )
    return str(result.final_output)
