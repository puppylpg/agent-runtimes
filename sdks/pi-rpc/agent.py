"""Python 只发一次 prompt。Pi 子进程负责请求模型、调用 MCP 工具和回填结果。"""

import asyncio
import json
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from typing import Any
from urllib.parse import urlsplit

from shared.deepseek_config import DeepSeekConfig
from shared.orders import SCENARIO

# 使用 package-lock.json 锁定的 CLI，不依赖全局 pi 或平台特有的启动脚本。
PI_CLI = Path(__file__).resolve().parent / "node_modules/@earendil-works/pi-coding-agent/dist/bundle/cli.js"
ORDER_TOOL = "mcp__orders__get_order"


def configure_pi(directory: Path, config: DeepSeekConfig) -> None:
    """配置本次会话的模型和工具。密钥只通过环境变量传递。"""
    # 显式登记模型 ID，网关也可以使用 Pi 内置列表之外的名字。
    provider = {
        "api": "openai-completions",
        "baseUrl": config.base_url,
        "apiKey": "${DEEPSEEK_API_KEY}",
        "models": [{"id": config.model, "reasoning": True, "maxTokens": 4096}],
    }
    models = {"providers": {"deepseek": provider}}
    (directory / "models.json").write_text(json.dumps(models), encoding="utf-8")

    # direct 让 Pi 在第一次模型请求里就声明 get_order。工具运行在另一个 Python 进程里。
    orders = {
        "command": sys.executable,
        "args": ["-m", "shared.order_mcp"],
        "exposure": "direct",
        "env": {"DEEPSEEK_API_KEY": ""},  # 本地查单不需要模型密钥。
    }
    (directory / "mcp.json").write_text(json.dumps({"mcpServers": {"orders": orders}}), encoding="utf-8")


def text_content(message: dict[str, Any]) -> str:
    return "".join(part["text"] for part in message["content"] if part["type"] == "text").strip()


async def read_answer(stdout: asyncio.StreamReader) -> str:
    """逐行消费 RPC 事件。只取最后一条完整的助手消息，避免拼入工具调用前的说明。"""
    last = None
    async for line in stdout:
        event = json.loads(line)
        kind = event["type"]
        if kind == "response":
            if not event["success"]:
                raise RuntimeError(event["error"])
            if event["data"]["disposition"] == "handled":
                raise RuntimeError("Pi 已处理命令，没有启动订单问答。")
        elif kind == "tool_execution_start":
            args = json.dumps(event["args"], ensure_ascii=False)
            print(f"[调用工具] {event['toolCallId']} {event['toolName']} {args}", flush=True)
        elif kind == "tool_execution_end":
            print(f"[工具结果] {event['toolCallId']} {text_content(event['result'])}", flush=True)
        elif kind == "message_end" and event["message"]["role"] == "assistant":
            last = event["message"]
            print(f"[模型回复] stopReason={last['stopReason']}", flush=True)
        elif kind == "agent_settled":
            # agent_end 后还可能自动重试。agent_settled 才表示这次提问的所有工作已结束。
            if event["aborted"] or not last:
                raise RuntimeError("Pi 已中止或没有返回助手消息。")
            if last["stopReason"] != "stop":
                raise RuntimeError(f"Pi 未正常完成问答（{last['stopReason']}）。请检查模型和 API 配置。")
            answer = text_content(last)
            if not answer:
                raise RuntimeError("Pi 没有返回最终文本。")
            return answer
    raise RuntimeError("Pi 在问答完成前退出，请检查上方的启动日志。")


async def run_order_agent(prompt: str, config: DeepSeekConfig, *, timeout: float = 180) -> str:
    node = shutil.which("node")
    if not node:
        raise RuntimeError("运行 Pi 需要 Node.js 22.19.0 或更高版本，请检查 PATH。")
    if not PI_CLI.is_file():
        raise RuntimeError("请先在 sdks/pi-rpc 目录执行 npm ci 安装 Pi。")
    env = {**os.environ, "DEEPSEEK_API_KEY": config.api_key}
    # 避免 Pi 的 OpenAI 兼容客户端向 DeepSeek 转发其他服务的请求头。
    for name in ("OPENAI_CUSTOM_HEADERS", "OPENAI_ORG_ID", "OPENAI_PROJECT_ID"):
        env.pop(name, None)
    if urlsplit(config.base_url).hostname == "127.0.0.1":
        # 避免终端中的 HTTP 代理把离线检查的本机请求转发出去。
        env.update(NO_PROXY="*", no_proxy="*")
    with TemporaryDirectory(prefix="order-pi-") as tmp:
        configure_pi(Path(tmp), config)
        instruction = SCENARIO["systemPrompt"] + f"\n本会话的 get_order 工具全名为 {ORDER_TOOL}。"
        # --offline 关闭 Pi 自动刷新模型目录等后台请求。模型请求仍由上面的 baseUrl 决定。
        process = await asyncio.create_subprocess_exec(
            node, str(PI_CLI), "--mode", "rpc", "--no-session", "--agent-dir", tmp,
            "--offline", "--no-approve", "--no-context-files", "--no-skills", "--no-prompt-templates",
            "--no-extensions", "-e", "builtin:mcp", "--tools", ORDER_TOOL,
            "--provider", "deepseek", "--model", config.model, "--thinking", "off",
            "--system-prompt", instruction,
            cwd=tmp, env=env,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, limit=4 * 1024 * 1024,
        )
        assert process.stdin is not None and process.stdout is not None
        try:
            async with asyncio.timeout(timeout):
                command = {"type": "prompt", "message": prompt}
                process.stdin.write(json.dumps(command).encode() + b"\n")
                await process.stdin.drain()
                return await read_answer(process.stdout)
        except TimeoutError as error:
            raise TimeoutError(f"Pi 订单问答超过 {timeout:g} 秒。") from error
        finally:
            # 关闭 stdin 通知 Pi 释放会话和 MCP 服务。异常和取消时也要回收子进程。
            process.stdin.close()
            try:
                await asyncio.wait_for(process.wait(), timeout=5)
            except TimeoutError:
                process.kill()
                await process.wait()
