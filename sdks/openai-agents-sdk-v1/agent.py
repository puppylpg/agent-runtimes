"""用 Agents SDK v1 的公开接口定义 Agent，由内嵌的 Codex Core 推进订单查询。"""

import asyncio
from collections.abc import Callable

from openai_agents import Agent, codex

from shared.deepseek_config import DeepSeekConfig
from shared.orders import SCENARIO, get_order as lookup_order

LookupObserver = Callable[[str, dict], None]


def create_agent(config: DeepSeekConfig, on_lookup: LookupObserver | None = None) -> Agent:
    # v1 的 function_tool 直接把 Python 函数注册给内嵌引擎。和 codex-sdk/ 下
    # 的示例相比，同一份订单数据留在应用进程里，不必再通过 stdio 启动 MCP。
    @codex.function_tool
    def get_order(orderId: str) -> dict:
        """根据订单号（如 DEMO-1001）查询演示订单的商品、数量、金额和状态，金额单位为分。"""
        order = lookup_order(orderId)
        if on_lookup is not None:
            on_lookup(orderId, order.copy())
        # SDK 把字典序列化为 JSON。调用 ID 配对和下一次模型请求由引擎处理。
        return order

    return Agent(
        name="订单助手",
        instructions=SCENARIO["systemPrompt"],
        model=config.model,
        # 同一个 DeepSeek 账号，v0 示例走 Chat Completions，这里走 /responses。
        provider=codex.ResponsesProvider(base_url=config.responses_base_url, api_key=config.api_key),
        tools=[get_order],
        tool_mode="direct",
        subagents=False,
        skills=[],
        load_project_instructions=False,
    )


async def run_order_agent(
    prompt: str, config: DeepSeekConfig, on_lookup: LookupObserver | None = None,
) -> codex.RunResult:
    agent = create_agent(config, on_lookup)
    # 这里的 Agent.run 用 PyO3 调用 Rust Codex Core。一次 run 可以多次请求模型。
    # environment=None 不提供文件和命令执行环境，注册的 Python 工具仍可运行。
    async with asyncio.timeout(120):
        result = await agent.run(prompt, environment=None, max_turns=6)
    if result.stopped or not (result.output_text or "").strip():
        raise RuntimeError("本轮未得到最终回答。")
    return result
