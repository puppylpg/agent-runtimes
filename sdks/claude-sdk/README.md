# Claude Agent SDK + DeepSeek 订单助手

Python 程序用 Claude Agent SDK 启动 Claude Code，调用 DeepSeek 的 Anthropic Messages 兼容接口。DeepSeek 决定何时查询订单，Claude Code 和 SDK 负责执行本地 MCP 工具、把查询结果交给模型，再返回中文回答。

示例沿用仓库的[虚构订单](../../shared/orders.json)和[共享场景](../../shared/scenario.json)。默认查询机械键盘和无线鼠标两笔订单，展示商品、金额与状态，并给出合计 **428 元**。

## 安装和离线检查

从仓库根目录进入本项目。使用 [uv](https://docs.astral.sh/uv/) 和 Python 3.12 安装锁定的依赖。

```bash
cd sdks/claude-sdk
uv sync --locked
uv run --locked python main.py --help
uv run --locked python main.py --check
```

`--check` 用虚构的环境变量验证网关地址、模型和认证映射，再通过真实的内存 MCP 客户端查询订单，检查合计、未知订单和非法格式。整个过程无需 Key，也不会启动 Claude Code 或调用真实模型。

官方 Python wheel 包含 Claude Code 可执行文件。若机器上已有可用的 `claude`，也可用 `uv sync --locked --no-binary-package claude-agent-sdk` 安装同版本源码包，复用 `PATH` 中的 CLI。

## 用 zsh 中的 DeepSeek 配置运行

在已导出下列变量的终端中运行即可。程序从进程环境读取配置，不加载项目 `.env`。修改 `~/.zshrc` 后请新开终端或在当前窗口执行 `source ~/.zshrc`。

| 环境变量 | 用途 |
| --- | --- |
| `DEEPSEEK_API_KEY` | 必填。作为 Claude Code 子进程的 `ANTHROPIC_AUTH_TOKEN`，通过 Bearer 认证 |
| `DEEPSEEK_MODEL` | 模型 ID，默认 `deepseek-flash` |
| `DEEPSEEK_BASE_URL` | 默认 `https://api.deepseek.com`，也可传官方 OpenAI 风格的 `https://api.deepseek.com/v1` |

[共享配置](../../shared/deepseek_config.py)将上面两种官方地址转换为 `https://api.deepseek.com/anthropic`，传给 Claude Code 的 `ANTHROPIC_BASE_URL`。CLI 自行追加 `/v1/messages`。使用第三方网关时，网关需要在对应的 `/anthropic/v1/messages` 路径支持流式 Messages 和工具调用。只提供 Chat Completions 的网关无法直接运行此示例。

```bash
uv run --locked python main.py
uv run --locked python main.py "查询 DEMO-1001 的商品、金额和状态"
uv run --locked python main.py "帮我查询 DEMO-9999"
```

真实请求会发送至配置的模型服务，按服务商规则计费。CLI 展示工具调用、工具结果、最终回答和轮数。

## 实现

- [main.py](./main.py) 读取共享配置和用户问题，处理工具事件、错误与 180 秒总超时。
- [agent.py](./agent.py) 在 `ClaudeAgentOptions.env` 中为子进程指定 DeepSeek 地址、认证和模型。每次运行都使用独立的临时 Claude 配置目录，并覆盖继承的旧凭证和云服务路由。退出时清理临时目录。
- [shared/orders.py](../../shared/orders.py) 负责校验订单号、查找订单和返回错误码。所有 Python 示例共用这个函数。
- [claude_mcp.py](./claude_mcp.py) 用 `@tool` 和 `create_sdk_mcp_server` 在当前 Python 进程内注册工具。回调从参数字典取出 `orderId`，调用共享查询函数，将结果转换为 SDK 所需的文本块和 `is_error` 标记。Codex 和 DeepSeek Harness 使用[独立的 stdio 服务](../../shared/order_mcp.py)，可对照两种注册方式。

`ClaudeSDKClient.query()` 提交问题，`receive_response()` 接收工具消息和最终的 `ResultMessage`。SDK 关闭内置工具，只挂载订单 MCP 服务，并预批准 `mcp__orders__get_order`。其余需要交互授权的调用会被拒绝。每次最多执行 6 轮，CLI 的 `max_budget_usd` 使用自身估价，不能精确限制 DeepSeek 账单。

## 在 Python 中调用

在本项目目录中运行下列示例即可复用相同的网关映射。

```python
import asyncio

from agent import run_order_agent
from shared.deepseek_config import load_deepseek

config = load_deepseek()
result = asyncio.run(run_order_agent(
    "查询 DEMO-1001",
    api_key=config.api_key,
    model=config.model,
    base_url=config.anthropic_base_url,
))
print(result.result)
```

可查阅 [DeepSeek 接入 Claude Code](https://api-docs.deepseek.com/zh-cn/quick_start/agent_integrations/claude_code/)、[DeepSeek Messages 兼容性](https://api-docs.deepseek.com/zh-cn/guides/anthropic_api/)和 [Claude Agent SDK Python API](https://code.claude.com/docs/en/agent-sdk/python)。
