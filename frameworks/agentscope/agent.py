"""原生入口：直接组装和调用 AgentScope，不经过自有 SDK Client。"""

import asyncio

from agentscope.agent import Agent, ReActConfig
from agentscope.message import UserMsg
from agentscope.model import DeepSeekChatModel
from agentscope.permission import PermissionContext, PermissionMode
from agentscope.state import AgentState

from shared.orders import load_scenario

from display import print_tool_event
from order_sdk import OrderAgentConfig
from order_sdk._runtime import completed_answer, create_model
from order_sdk._tools import build_toolkit


def build_agent(model: DeepSeekChatModel, config: OrderAgentConfig) -> Agent:
    # 模型负责选择动作，Toolkit 保存可执行的函数，AgentState 保存本次对话的状态。
    # 这三个对象在这里组装，直到调用 reply() 时才会开始向模型提问。
    return Agent(
        name="order_assistant",
        system_prompt=load_scenario(config.shared_dir)["systemPrompt"],
        model=model,
        toolkit=build_toolkit(print_tool_event, shared_dir=config.shared_dir),
        # 本例只有只读查询。DONT_ASK 会拒绝仍需人工确认的操作，避免命令行等待输入。
        state=AgentState(permission_context=PermissionContext(mode=PermissionMode.DONT_ASK)),
        # 每次迭代里模型可以发起多个查询。限制迭代次数，防止反复调用工具。
        react_config=ReActConfig(max_iters=config.max_iters),
    )


async def run_order_agent(prompt: str, config: OrderAgentConfig) -> str:
    model = create_model(config)
    try:
        agent = build_agent(model, config)
        # 一次 reply() 包含模型选择工具、框架执行函数、模型根据结果回答的整个过程。
        # run_timeout 限制这次问答的总时长，单独一次 HTTP 请求的超时由模型客户端控制。
        async with asyncio.timeout(config.run_timeout) as timeout:
            result = await agent.reply(UserMsg(name="user", content=prompt))
        # 框架可能把超时造成的取消转成一条中断消息，所以还要确认计时器状态。
        if timeout.expired():
            raise TimeoutError(f"Agent 执行超过 {config.run_timeout:g} 秒。")
        return completed_answer(result)
    finally:
        # 直接使用框架时由调用者释放连接。对照 sdk_demo.py 的 async with 用法。
        await model.client.close()
