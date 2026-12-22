"""从这里看一次提问怎样变成 Claude Agent SDK 的消息流。

运行 uv run python main.py 观察真实问答，追加 --check 可单独验证工具。
"""

import argparse
import asyncio
import json
import sys

from claude_agent_sdk import (
    AssistantMessage,
    Message,
    SystemMessage,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
)
from mcp import Client

from agent import create_agent_options, run_order_agent
from tools import SHARED_DIR, load_shared

sys.path.insert(0, str(SHARED_DIR))
from deepseek_config import load_deepseek


def show_event(message: Message) -> None:
    """只观察执行过程。Claude Code 已经负责调度工具，回调里无需再次执行。"""
    # 一条助手消息可能包含多个内容块，例如模型一次请求两笔订单。
    # Messages 协议把工具结果交给模型时使用 user 角色，所以在 UserMessage 中找结果。
    if isinstance(message, SystemMessage) and message.subtype == "init":
        print(f"[Agent 已启动] model={message.data.get('model', '?')}")
    elif isinstance(message, AssistantMessage):
        for block in message.content:
            if isinstance(block, ToolUseBlock):
                print(f"[调用工具] {block.name} {json.dumps(block.input, ensure_ascii=False)}")
    elif isinstance(message, UserMessage) and isinstance(message.content, list):
        for block in message.content:
            if isinstance(block, ToolResultBlock):
                label = "工具结果：失败" if block.is_error else "工具结果"
                print(f"[{label}] {json.dumps(block.content, ensure_ascii=False)}")


async def check_tools() -> None:
    """沿用正式的构建逻辑，用一个本地 MCP 客户端代替向工具发起请求的 Claude Code。"""
    orders, scenario = load_shared()
    # 显式传入配置也能验证 /v1 到 /anthropic 的转换，不依赖开发者的 shell。
    config = load_deepseek({
        "DEEPSEEK_API_KEY": "offline-demo",
        "DEEPSEEK_MODEL": "deepseek-flash",
        "DEEPSEEK_BASE_URL": "https://api.deepseek.com/v1",
    })
    options = create_agent_options(
        api_key=config.api_key, model=config.model, base_url=config.anthropic_base_url, config_dir="offline",
    )
    if (options.env["ANTHROPIC_BASE_URL"] != "https://api.deepseek.com/anthropic"
            or options.env["ANTHROPIC_AUTH_TOKEN"] != config.api_key or options.model != config.model):
        raise RuntimeError("DeepSeek Messages 配置有误")
    server = options.mcp_servers["orders"]
    # 先发现工具，再按公开名称调用。这样能捕获漏注册、参数名拼错等直接调用函数会漏掉的问题。
    async with Client(server["instance"], mode="legacy") as client:
        catalog = await client.list_tools()
        if [item.name for item in catalog.tools] != ["get_order"]:
            raise RuntimeError("工具目录与预期不一致")
        total = 0
        for order_id in ["DEMO-1001", "DEMO-1002", "DEMO-9999", "invalid"]:
            result = await client.call_tool("get_order", {"orderId": order_id})
            payload = json.loads(result.content[0].text)
            if order_id in orders:
                if result.is_error or payload != {"isDemo": True, **orders[order_id]}:
                    raise RuntimeError(f"订单 {order_id} 的工具结果与共享数据不一致")
                total += payload["totalAmountCents"]
            else:
                expected = "INVALID_ORDER_ID" if order_id == "invalid" else "ORDER_NOT_FOUND"
                if not result.is_error or not payload.get("isDemo") or payload.get("error") != expected:
                    raise RuntimeError(f"订单 {order_id} 的错误结果与预期不一致")
            print(f"[工具结果] {json.dumps(payload, ensure_ascii=False)}")
        if total != scenario["expectedTotalAmountCents"]:
            raise RuntimeError("工具返回的金额合计与共享场景不一致")
    print(f"[本地检查通过] DeepSeek Messages 配置、MCP 工具、错误路径、合计 {total / 100:g} 元。未调用模型。")


async def main() -> None:
    parser = argparse.ArgumentParser(description="Claude Agent SDK 订单助手（DeepSeek Messages API）")
    parser.add_argument("prompt", nargs="*", help="自然语言问题；不传则查询两笔演示订单")
    parser.add_argument("--check", action="store_true", help="通过内存 MCP 检查本地工具，不需要 Key、不调用模型")
    args = parser.parse_args()
    if args.check:
        await check_tools()
        return

    # 只有真实问答需要凭据。共享模块从当前进程继承的环境读取三项 DEEPSEEK_*。
    config = load_deepseek()
    _, scenario = load_shared()
    prompt = " ".join(args.prompt).strip() or scenario["defaultPrompt"]
    print(f"[用户] {prompt}\n")
    # 一次提问可能包含多次模型请求和工具调用，时间限制覆盖整个过程。
    async with asyncio.timeout(180):
        result = await run_order_agent(
            prompt, api_key=config.api_key, model=config.model, base_url=config.anthropic_base_url,
            on_message=show_event,
        )
    print(f"\n[最终回答]\n{result.result or ''}")
    print(f"\n[运行统计] {result.num_turns} 轮")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n[已取消]", file=sys.stderr)
        sys.exit(130)
    except TimeoutError:
        print("\n[失败] Agent 执行超过 180 秒，已取消。", file=sys.stderr)
        sys.exit(1)
    except Exception as error:
        print(f"\n[失败] {error}", file=sys.stderr)
        sys.exit(1)
