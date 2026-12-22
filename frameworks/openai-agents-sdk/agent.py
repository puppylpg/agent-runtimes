"""Agent 负责声明角色和工具，Runner 负责模型与工具之间的执行循环。"""

from agents import Agent, ModelSettings, OpenAIChatCompletionsModel, RunConfig, Runner, set_tracing_disabled
from openai import AsyncOpenAI

from tools import SCENARIO, get_order

# 本地教学示例关闭额外的 tracing 上传；控制台仍展示工具执行。
set_tracing_disabled(True)


def create_agent(client: AsyncOpenAI, model: str) -> Agent:
    # 这里先声明角色、指令和可调用的工具。第一次请求在 Runner.run 中发出。
    # 显式选用 Chat Completions 适配器，配合下方传入的 DeepSeek 根地址，
    # 让 SDK 把工具定义编码到请求的 tools 字段，把模型返回的 tool_calls 交给 Runner。
    return Agent(
        name="订单查询助手",
        instructions=SCENARIO["systemPrompt"],
        model=OpenAIChatCompletionsModel(model=model, openai_client=client),
        # 订单演示使用非思考模式，多轮工具调用无需回传 reasoning_content。
        model_settings=ModelSettings(extra_body={"thinking": {"type": "disabled"}}),
        tools=[get_order],
    )


async def run_order_agent(prompt: str, *, api_key: str, model: str, base_url: str) -> str:
    # 一次问答可能有多次 HTTP 请求。各轮共用连接池，异常退出时也会关闭客户端。
    async with AsyncOpenAI(api_key=api_key, base_url=base_url, timeout=60.0) as client:
        agent = create_agent(client, model)
        # 一轮可以包含多个工具调用。例如模型一次请求查询两笔订单，Runner 在
        # 本地分别执行 get_order，把两份结果交给下一轮模型生成回答。
        # max_turns 限制的是执行轮数，因此这条路径只需两轮。
        result = await Runner.run(
            agent,
            input=prompt,
            max_turns=6,
            run_config=RunConfig(tracing_disabled=True),
        )
        # 这个 Agent 没有设置结构化 output_type，最终输出就是面向用户的文本。
        return str(result.final_output)
