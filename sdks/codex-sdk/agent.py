"""通过官方 Codex Python SDK 运行订单助手。

Python 程序向 Codex app-server 提交任务并观察事件。Codex 在 DeepSeek 和本地
MCP 服务之间传递消息，DeepSeek 根据工具定义选择动作，共享的订单工具执行查询。
"""

import asyncio
import json
import sys
from tempfile import TemporaryDirectory

from openai_codex import ApprovalMode, AsyncCodex, CodexConfig, Sandbox
from pydantic import BaseModel

from shared.orders import SCENARIO

PROVIDER = "deepseek_demo"


def thread_config() -> dict:
    """注册一个 stdio MCP 服务。Codex 会按需启动子进程、发现工具并转发调用。"""
    # 本函数只生成配置。收到 thread/start 后，Codex 作为 MCP 客户端启动订单服务。
    # sys.executable 指向当前虚拟环境，切换到临时目录后仍能找到共享包和 FastMCP。
    orders = {
        "command": sys.executable,
        "args": ["-m", "shared.order_mcp"],
        "enabled": True,
        "enabled_tools": ["get_order"],
        # 本例必须取到真实的工具结果。若 MCP 服务启动失败，让错误尽早暴露。
        "required": True,
    }
    return {"mcp_servers": {"orders": orders}}


def runtime_config(
    cwd: str, codex_home: str, model: str, base_url: str, codex_bin: str | None = None,
) -> CodexConfig:
    """配置整个 app-server 进程，包含模型服务地址、认证来源和启动时需要关闭的功能。"""
    # 这里的 provider 是本次运行的配置名，模型 ID 另由 DEEPSEEK_MODEL 指定。
    prefix = f"model_providers.{PROVIDER}"
    return CodexConfig(
        # 默认使用 openai-codex-cli-bin 安装的配套程序。传路径即可复用本机 CLI。
        codex_bin=codex_bin,
        cwd=cwd,
        # SDK 合并子进程环境。单独指定 CODEX_HOME，避免加载个人的指令和 MCP 服务，
        # 同时保留 zsh 导出的 DEEPSEEK_API_KEY，调用结束后父进程的配置不变。
        env={"CODEX_HOME": codex_home},
        # Codex 从继承的环境变量读取 Key。命令行只传变量名和非敏感配置。
        config_overrides=(
            f'model_provider="{PROVIDER}"',
            f'model={json.dumps(model, ensure_ascii=False)}',
            f'{prefix}.name="DeepSeek"',
            f'{prefix}.base_url={json.dumps(base_url, ensure_ascii=False)}',
            # 这里配置的是 Codex 到 DeepSeek 的 HTTP 流，Codex 会追加 /responses。
            # Python 应用到 Codex 的请求走本机 stdio，使用另一套 JSON-RPC 协议。
            f'{prefix}.wire_api="responses"',
            f'{prefix}.env_key="DEEPSEEK_API_KEY"',
            f'{prefix}.requires_openai_auth=false',
            f'{prefix}.supports_websockets=false',
            'cli_auth_credentials_store="ephemeral"',
            # 订单查询只需要演示指令和 MCP 工具。减少本机项目说明、搜索和其他工具的干扰。
            'project_doc_max_bytes=0',
            'web_search="disabled"',
            'features.shell_tool=false',
            'features.hooks=false',
            'features.goals=false',
            'features.view_image=false',
            'features.apps=false',
            'features.plugins=false',
            'features.multi_agent=false',
            'features.memories=false',
            'skills.include_instructions=false',
            'skills.bundled.enabled=false',
        ),
    )


def thread_options(cwd: str, model: str) -> dict:
    """在线程级设置角色、权限和工具。线程保存本次会话上下文，ephemeral 使其临时生效。"""
    return {
        "cwd": cwd,
        "model": model,
        "model_provider": PROVIDER,
        "developer_instructions": SCENARIO["systemPrompt"],
        # 沙箱策略限制 Codex 执行本地命令时的权限。MCP 工具列表由 thread_config 选择。
        "sandbox": Sandbox.read_only,
        "approval_mode": ApprovalMode.deny_all,
        "ephemeral": True,
        "config": thread_config(),
    }


async def run_order_agent(prompt: str, model: str, base_url: str, codex_bin: str | None = None) -> str:
    """创建一个会话线程，提交一次用户提问，并返回该轮最终回答。"""
    # 工作目录只承载本轮任务。另辟一个配置目录，防止运行时文件出现在工作区中。
    with (
        TemporaryDirectory(prefix="order-workspace-") as directory,
        TemporaryDirectory(prefix="order-codex-home-") as home,
    ):
        codex = AsyncCodex(runtime_config(directory, home, model, base_url, codex_bin))
        try:
            # SDK 在 __aenter__ 中启动 codex app-server --listen stdio:// 并完成握手。
            # 将启动也放入 try，保证初始化被取消时仍执行清理。
            await codex.__aenter__()
            # 不用 MCP 怎么查同样两笔订单？支持 with_tools 的上游 Python SDK 可以用
            # 下面这段替换创建 thread 和 turn 的两行。本项目锁定的 0.172.0 没有这个方法。
            # 保留上面的 DeepSeek 配置和默认问题（DEMO-1001、DEMO-1002），只移除订单 MCP 服务。
            #
            # from shared.orders import get_order
            # options = thread_options(directory, model)
            # del options["config"]["mcp_servers"]
            # bound = codex.with_tools(tools=[get_order])
            # thread = await bound.thread_start(**options)
            # turn = await thread.turn(prompt)
            #
            # app-server 通过 item/tool/call 请求 SDK 在当前 Python 进程执行 get_order。
            # 下方仍可读取最终回答。若要展示工具进度，事件类型改看 dynamicToolCall。

            # 当前示例用 MCP。thread/start 创建临时会话，向 Codex 传入订单服务的启动命令和工具列表。
            thread = await codex.thread_start(**thread_options(directory, model))
            # turn/start 只提交一次问题。子进程里的 codex-core 可以多次请求 DeepSeek，
            # 每次按模型的要求调用 get_order，按调用 ID 把查询结果交给下一次模型请求。
            turn = await thread.turn(prompt)
            final_response = ""
            completed = False
            # 这个循环消费 App Server 的通知。收到 mcpToolCall 时只展示进度和结果，
            # 再调用一次订单函数会重复执行。只处理完整消息也避免重复打印增量文本。
            async for event in turn.stream():
                if event.method not in {"item/started", "item/completed", "turn/completed"}:
                    continue
                if not isinstance(event.payload, BaseModel):
                    raise RuntimeError(f"无法解析 Codex 事件 {event.method}，请检查 SDK 与运行时版本是否匹配。")
                # 使用协议字段名，下面就能按 mcpToolCall、agentMessage 等类型分支处理。
                payload = event.payload.model_dump(mode="json", by_alias=True)
                item = payload.get("item", {})
                if event.method == "item/started" and item.get("type") == "mcpToolCall":
                    print(f"[调用工具] {item['tool']} {json.dumps(item.get('arguments'), ensure_ascii=False)}")
                if event.method == "item/completed":
                    if item.get("type") == "mcpToolCall":
                        print(f"[工具结果] {json.dumps(item.get('result') or item.get('error'), ensure_ascii=False)}")
                    # 跳过进度说明，同时兼容未标明 phase 的消息。
                    elif item.get("type") == "agentMessage" and item.get("phase") in (None, "final_answer"):
                        final_response = item.get("text", "")
                if event.method == "turn/completed":
                    status = payload["turn"]["status"]
                    if status != "completed":
                        error = payload["turn"].get("error") or {}
                        raise RuntimeError(f"Codex 执行失败（{status}）：{error.get('message', '未完成')}")
                    completed = True
            # 连接中断时即便拿到部分文字，也要先确认服务端报告了本轮成功完成。
            if not completed or not final_response:
                raise RuntimeError("Codex 没有返回完整的最终回答。")
            return final_response
        finally:
            # 单独创建关闭任务。若清理期间外层又收到取消请求，shield 让清理继续，
            # 等子进程退出后再向上层传递取消信号。
            close_task = asyncio.create_task(codex.close())
            try:
                await asyncio.shield(close_task)
            except asyncio.CancelledError:
                await close_task
                raise


async def run_with_timeout(prompt: str, model: str, base_url: str, codex_bin: str | None = None) -> str:
    async with asyncio.timeout(120):
        return await run_order_agent(prompt, model, base_url, codex_bin)
