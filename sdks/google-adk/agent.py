"""使用 Google ADK 注册工具，并由 Runner 执行 Agent 循环。"""

from collections.abc import AsyncGenerator
from contextlib import aclosing

from google.adk.agents import Agent
from google.adk.agents.run_config import RunConfig
from google.adk.events import Event
from google.adk.integrations.openai import OpenAILlm
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.tools import FunctionTool
from google.genai import types

from shared.google_adk.model import DeepSeekClient, require_complete
from shared.orders import SCENARIO, get_order

APP_NAME = "order_demo"


def build_agent(model: str, client: DeepSeekClient) -> Agent:
    # ADK 的消息由 Content 和 Part 表示。OpenAILlm 负责将这些对象与
    # Chat Completions 消息互转，底层的 client 决定实际发送请求的地址和凭证。
    return Agent(
        name="order_assistant",
        description="查询演示订单的商品、金额和状态。",
        instruction=SCENARIO["systemPrompt"],
        model=OpenAILlm(model=model, client=client),
        # ADK 根据函数签名和 docstring 生成工具 schema。
        tools=[FunctionTool(get_order)],
    )


async def run_order_agent(prompt: str, model: str, client: DeepSeekClient) -> AsyncGenerator[Event, None]:
    # Runner 驱动模型和工具交替执行，Session 记录一次对话的事件。
    # 示例每次启动都会新建内存会话。要接着上一轮追问，需要保留会话服务和会话 ID。
    runner = Runner(
        app_name=APP_NAME,
        agent=build_agent(model, client),
        session_service=InMemorySessionService(),
    )
    try:
        session = await runner.session_service.create_session(
            app_name=APP_NAME, user_id="demo-user"
        )
        # run_async 返回异步事件流。这里把模型请求调用工具、工具返回结果、
        # 最终回答等事件逐一交给 main.py，方便观察一次问答的各个阶段。
        events = runner.run_async(
            user_id=session.user_id,
            session_id=session.id,
            new_message=types.Content(role="user", parts=[types.Part(text=prompt)]),
            # 一次模型回复可以要求查询多笔订单，所以模型调用数和工具调用数可能不同。
            run_config=RunConfig(max_llm_calls=6),
        )
        async with aclosing(events):
            # 每次迭代取一个事件。ADK 会在当前进程里按调用 ID 配对工具结果，
            # 这里无需像 frameworks/google-adk/framework/loop.py 那样维护 request.contents 或重新执行工具。
            async for event in events:
                # is_final_response() 为真也可能只得到截断的文本。
                require_complete(event)
                yield event
    finally:
        await runner.close()
