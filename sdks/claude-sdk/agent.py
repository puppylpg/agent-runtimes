"""用 Claude Agent SDK 驱动订单工具，由 DeepSeek 提供 Messages API。"""

from collections.abc import Callable
from tempfile import TemporaryDirectory

from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient, Message, ResultMessage

from tools import create_order_server, load_shared


def create_agent_options(*, api_key: str, model: str, base_url: str, config_dir: str) -> ClaudeAgentOptions:
    """把模型连接、角色指令、可用工具和运行限制交给 Claude Code。

    DeepSeek 从指令、问题和工具描述中决定下一步动作。Claude Code 根据模型返回的
    tool_use 调用 Python 中的 MCP 工具，再把 tool_result 随下一轮请求发给 DeepSeek。
    """
    if not all(value.strip() for value in (api_key, model, base_url)):
        raise ValueError("DeepSeek API Key、模型名和 Messages 根地址不能为空")
    orders, scenario = load_shared()
    return ClaudeAgentOptions(
        model=model,
        # SDK 将 env 覆盖到 Claude Code 子进程，不改用户的 zsh 和 Claude 配置。
        env={
            # Claude Code 使用 Messages 协议。base_url 已包含 /anthropic，
            # 客户端会追加 /v1/messages，并把 AUTH_TOKEN 作为 Bearer 凭据。
            "ANTHROPIC_BASE_URL": base_url,
            "ANTHROPIC_AUTH_TOKEN": api_key,
            # 将运行时中可能用到的模型别名也映射到演示指定的同一个模型。
            "ANTHROPIC_MODEL": model,
            "ANTHROPIC_DEFAULT_OPUS_MODEL": model,
            "ANTHROPIC_DEFAULT_SONNET_MODEL": model,
            "ANTHROPIC_DEFAULT_HAIKU_MODEL": model,
            "CLAUDE_CODE_SUBAGENT_MODEL": model,
            "CLAUDE_CONFIG_DIR": config_dir,
            "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
            "CLAUDE_CODE_PROVIDER_MANAGED_BY_HOST": "1",
            # 清除可能从父进程继承的其他凭证和云服务路由。
            "ANTHROPIC_API_KEY": "",
            "ANTHROPIC_CUSTOM_HEADERS": "",
            "CLAUDE_CODE_OAUTH_TOKEN": "",
            "CLAUDE_CODE_USE_BEDROCK": "0",
            "CLAUDE_CODE_USE_VERTEX": "0",
            "CLAUDE_CODE_USE_FOUNDRY": "0",
            "CLAUDE_CODE_USE_MANTLE": "0",
            "CLAUDE_CODE_USE_ANTHROPIC_AWS": "0",
            "CLAUDE_CODE_USE_ANTHROPIC_GOOGLE_CLOUD": "0",
        },
        system_prompt=scenario["systemPrompt"],
        mcp_servers={"orders": create_order_server(orders)},
        # 先注册服务，再单独设置可用工具和调用权限。Claude Code 按
        # mcp__服务名__工具名 区分不同 MCP 服务里可能出现的同名工具。
        # 空 tools 列表关闭内置工具，allowed_tools 预批准订单查询。
        tools=[],
        allowed_tools=["mcp__orders__get_order"],
        permission_mode="dontAsk",
        setting_sources=[],
        strict_mcp_config=True,
        cwd=config_dir,
        # 模型可能分开查询两笔订单。允许多轮，并限制异常情况下重复调用的次数。
        max_turns=6,
        max_budget_usd=0.5,
        # Python Options 没有 persist_session 字段，使用 CLI 的对应开关。
        extra_args={"no-session-persistence": None},
    )


async def run_order_agent(
    prompt: str,
    *,
    api_key: str,
    model: str,
    base_url: str,
    on_message: Callable[[Message], None] | None = None,
) -> ResultMessage:
    """运行一次独立问答。调用者可以通过 on_message 观察进度，最终拿到结果和统计信息。"""
    result = None
    # 外层临时目录隔离 CLI 的配置和工作目录。退出时先关闭内层客户端与子进程，
    # 再清理目录，超时取消和异常也沿同一条路径退出。
    with TemporaryDirectory(prefix="order-claude-") as config_dir:
        options = create_agent_options(api_key=api_key, model=model, base_url=base_url, config_dir=config_dir)
        async with ClaudeSDKClient(options=options) as client:
            # query 只提交问题，receive_response 持续接收本轮的助手消息、工具结果和结束消息。
            await client.query(prompt)
            async for message in client.receive_response():
                if on_message is not None:
                    on_message(message)
                if isinstance(message, ResultMessage):
                    result = message

    # 消息流结束、任务成功是两个条件。例如到达轮次上限也可能收到 ResultMessage。
    if result is None:
        raise RuntimeError("Agent 已结束，但没有返回最终结果")
    if result.subtype != "success" or result.is_error:
        detail = result.result or "；".join(result.errors or []) or "未提供错误详情"
        raise RuntimeError(f"Agent 未完成任务（{result.subtype}）：{detail}")
    return result
