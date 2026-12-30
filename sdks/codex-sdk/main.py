"""运行 uv run main.py 提交问题，运行 uv run main.py --mock_llm 验证配置与工具。"""

import argparse
import asyncio
import inspect
import json
import os
import sys
from tempfile import TemporaryDirectory
import tomllib

from shared.deepseek_config import load_deepseek
from shared.orders import ORDERS, SCENARIO


async def check() -> None:
    """离线分两步检查。先验证交给 Codex 的配置，再用 MCP 客户端直接访问订单服务。"""
    from openai_codex import ApprovalMode, AsyncCodex
    from agent import PROVIDER, runtime_config, thread_options

    # 构造和真实运行相同的目录结构，用虚构的配置验证进程隔离和协议设置。
    with TemporaryDirectory() as directory, TemporaryDirectory() as home:
        deepseek = load_deepseek({
            "DEEPSEEK_API_KEY": "offline-placeholder",
            "DEEPSEEK_MODEL": "deepseek-flash",
            "DEEPSEEK_BASE_URL": "https://api.deepseek.com/v1",
        })
        options = thread_options(directory, deepseek.model)
        # bind 按当前安装的 SDK 签名检查参数。None 占据 self 的位置，整个过程无需启动 Codex。
        inspect.signature(AsyncCodex.thread_start).bind(None, **options)
        assert options["approval_mode"] == ApprovalMode.deny_all
        servers = options["config"]["mcp_servers"]
        assert set(servers) == {"orders"}
        assert servers["orders"]["enabled_tools"] == ["get_order"]
        assert servers["orders"]["required"]
        runtime = runtime_config(directory, home, deepseek.model, deepseek.responses_base_url)
        assert runtime.env == {"CODEX_HOME": home}
        # 将命令行覆盖项重新解析成 TOML，既检查引号和类型，也确认命令行中没有密钥值。
        overrides = "\n".join(runtime.config_overrides)
        settings = tomllib.loads(overrides)
        assert deepseek.api_key not in overrides
        assert runtime.cwd == directory
        assert options["model"] == settings["model"] == "deepseek-flash"
        assert options["model_provider"] == settings["model_provider"] == PROVIDER
        endpoint = settings["model_providers"][PROVIDER]
        assert endpoint["wire_api"] == "responses" and endpoint["env_key"] == "DEEPSEEK_API_KEY"
        assert endpoint["base_url"].rstrip("/") == "https://api.deepseek.com"
        assert not endpoint["requires_openai_auth"] and not endpoint["supports_websockets"]
        # 直接使用上面交给 Codex 的启动配置，在空目录下验证模块和共享 JSON 都能被找到。
        total = await check_mcp(servers["orders"], directory)
    print(f"[检查通过] Python SDK 配置、真实 MCP 子进程、错误路径、合计 {total / 100:g} 元。未启动 Codex 或调用模型。")


async def check_mcp(server: dict, cwd: str) -> int:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    # 离线检查由这里的 ClientSession 代替 Codex，直接通过 stdio 连接订单服务。
    # 两层上下文确保先结束 MCP 会话，再回收负责传输的管道和子进程。
    params = StdioServerParameters(command=server["command"], args=server["args"], cwd=cwd)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            catalog = await session.list_tools()
            assert [tool.name for tool in catalog.tools] == ["get_order"]
            total = 0
            for order_id in ("DEMO-1001", "DEMO-1002", "DEMO-9999", "invalid"):
                result = await session.call_tool("get_order", {"orderId": order_id})
                data = json.loads(result.content[0].text)
                if order_id in ("DEMO-9999", "invalid"):
                    assert result.isError
                    assert data["error"] == ("ORDER_NOT_FOUND" if order_id == "DEMO-9999" else "INVALID_ORDER_ID")
                else:
                    assert not result.isError
                    assert data == {"isDemo": True, **ORDERS[order_id]}
                    total += data["totalAmountCents"]
            assert total == SCENARIO["expectedTotalAmountCents"]
            return total


def main() -> None:
    parser = argparse.ArgumentParser(description="Codex Python SDK + DeepSeek Responses 订单查询 Agent")
    parser.add_argument("prompt", nargs="*", help="自定义问题；默认查询两笔演示订单")
    parser.add_argument("--mock_llm", action="store_true", help="仅验证配置和本地 MCP 工具，跳过 Codex 和模型调用，无需 API Key")
    args = parser.parse_args()
    if args.mock_llm:
        asyncio.run(check())
        return

    # --mock_llm 已在上面返回，只有实际调用才需要从环境中取出 DeepSeek 配置。
    deepseek = load_deepseek()

    from agent import run_with_timeout

    prompt = " ".join(args.prompt).strip() or SCENARIO["defaultPrompt"]
    # CODEX_BIN 是这个示例提供的开关，程序把它转交给 CodexConfig.codex_bin。
    # 留空则使用 SDK 固定的版本，无需提前在终端启动 codex。
    codex_bin = os.environ.get("CODEX_BIN", "").strip() or None
    print(f"[用户] {prompt}\n[Codex / DeepSeek] model={deepseek.model}\n")
    try:
        answer = asyncio.run(run_with_timeout(prompt, deepseek.model, deepseek.responses_base_url, codex_bin))
    except TimeoutError:
        raise
    except Exception as error:
        raise RuntimeError(str(error).replace(deepseek.api_key, "[已隐藏]")) from None
    print(f"\n[最终回答]\n{answer}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[已取消]", file=sys.stderr)
        sys.exit(130)
    except TimeoutError:
        print("[失败] 本次调用超过 120 秒。", file=sys.stderr)
        sys.exit(1)
    except Exception as error:
        print(f"[失败] {error}", file=sys.stderr)
        sys.exit(1)
