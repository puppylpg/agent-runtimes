# Claude Agent SDK + DeepSeek 订单助手

用户只问一次，模型却可能收到多次请求。以[默认问题](../../shared/scenario.json)为例，DeepSeek 先请求查询两笔订单，拿到[虚构订单数据](../../shared/orders.json)后才能算出机械键盘 299 元、无线鼠标 129 元，合计 **428 元**。谁把查询结果再发给模型？

**这个示例的 Agent 运行时是 Claude Code。** 它负责调用模型、调度工具、把结果发回模型，直到拿到最终回答或达到运行限制。这就是 Agent Loop。Python 里的 Claude Agent SDK 负责启动 Claude Code 子进程、提交问题、接收消息，并在 Claude Code 请求查单时调用 Python 里的订单工具。

## 一次提问怎样查到两笔订单

在终端输入 `claude` 时，你通过交互界面使用 Claude Code。[agent.py](./agent.py) 则用 `ClaudeSDKClient` 以非交互模式启动 Claude Code，通过标准输入和标准输出（stdio）双向传递逐行 JSON。两种入口共用 [Claude Code 的工具调度和上下文管理](https://code.claude.com/docs/en/agent-sdk/overview)。

下面假设 DeepSeek 在一次回复中请求查询两笔订单。如果模型分两次提出查询，Claude Code 会多请求一次模型。

```mermaid
sequenceDiagram
    participant P as 订单助手与 Python SDK
    participant T as get_order 工具
    participant C as Claude Code 子进程
    participant D as DeepSeek
    Note over P,T: 同一个 Python 进程
    P->>T: 注册进程内 MCP 服务 orders
    P->>C: 进入 async with，启动并初始化 claude
    P->>C: query 提交用户问题（stdin）
    C->>D: POST /anthropic/v1/messages，带上问题和工具定义
    D-->>C: 两个 tool_use，分别查询 DEMO-1001 和 DEMO-1002
    loop 每笔订单一次
        C->>P: mcp_message 请求调用工具（stdout）
        P->>T: 在 Python 中执行 get_order
        T-->>P: 返回订单数据
        P-->>C: control_response 携带工具结果（stdin）
    end
    C->>D: 再次请求 Messages，带上两份 tool_result
    D-->>C: 商品、金额、状态和合计 428 元
    C-->>P: 返回最终结果，SDK 解析为 ResultMessage
    P->>C: 退出 async with，关闭子进程
```

同一次工具调用会经过两条连接。

- **Claude Code 与 DeepSeek** 通过 HTTPS 交换 [Anthropic Messages](https://api-docs.deepseek.com/zh-cn/guides/anthropic_api/)。模型用 `tool_use` 请求查单，Claude Code 在下一次请求中用 `tool_result` 交回结果。
- **Claude Code 与 Python SDK** 通过 stdio 传递 `stream-json` 消息。SDK 在后台[把 `mcp_message` 交给进程内 MCP 服务并回传结果](https://github.com/anthropics/claude-agent-sdk-python/blob/v0.2.189/src/claude_agent_sdk/_internal/query.py#L711-L743)。[main.py](./main.py) 的 `show_event()` 只负责展示进度，在这里再查一次订单会重复执行。

对照另外两个示例，可以分别看循环和工具跑在哪个进程。

| 示例 | 谁推进循环 | 谁执行订单查询 |
| --- | --- | --- |
| 本例 | SDK 启动的 `claude` 子进程 | Python 主进程内的 MCP 服务 |
| [Codex SDK](../codex-sdk/agent.py) | SDK 启动的 `codex app-server` 子进程 | 当前示例由独立的 [stdio MCP 服务](../../shared/order_mcp.py)查单。[注释里的 `with_tools()`](../codex-sdk/agent.py#L105-L117) 也能回到 Python 主进程，但用的是 JSON-RPC 回调 |
| [OpenAI Agents SDK v1.0.0-alpha.7](../openai-agents-sdk-v1/) | `Agent.run()` 通过 PyO3 调用同一进程中的 Rust Codex Core | 同一进程中的 Python 工具回调 |

## 安装包里有什么，源码在哪里

[本例锁定](./pyproject.toml)的 Python SDK 版本是 `0.2.189`，对应 [Claude Code `2.1.332`](https://github.com/anthropics/claude-agent-sdk-python/blob/v0.2.189/src/claude_agent_sdk/_cli_version.py)。官方构建 wheel 时会[把 Claude Code 可执行文件复制到 `_bundled/`](https://github.com/anthropics/claude-agent-sdk-python/blob/v0.2.189/scripts/download_cli.py#L336-L372)。安装一次就能得到 Python 库和 CLI。直到进入 `async with ClaudeSDKClient(...)`，SDK 才[建立连接](https://github.com/anthropics/claude-agent-sdk-python/blob/v0.2.189/src/claude_agent_sdk/client.py#L159-L174)，[启动子进程并连接管道](https://github.com/anthropics/claude-agent-sdk-python/blob/v0.2.189/src/claude_agent_sdk/_internal/transport/subprocess_cli.py#L828-L850)。

| 组件 | 公开范围 |
| --- | --- |
| [Claude Code](https://github.com/anthropics/claude-code) | 产品仓库提供安装说明、示例、[版本发布](https://github.com/anthropics/claude-code/releases)和问题跟踪，也公开了 [`mods/` 下部分内置插件的源码](https://github.com/anthropics/claude-code/tree/main/mods)。完整的 CLI 核心和 Agent Loop 实现未开源，[许可证](https://github.com/anthropics/claude-code/blob/main/LICENSE.md)保留所有权利。 |
| [Python SDK](https://github.com/anthropics/claude-agent-sdk-python/tree/v0.2.189/src/claude_agent_sdk) | Python 封装层源码按 [MIT](https://github.com/anthropics/claude-agent-sdk-python/blob/v0.2.189/LICENSE) 发布。随包附带的 Claude Code 二进制有自己的许可，详见[官方条款](https://code.claude.com/docs/en/agent-sdk/overview#license-and-terms)。 |
| [TypeScript SDK](https://github.com/anthropics/claude-agent-sdk-typescript) | 通过 npm 的 `@anthropic-ai/claude-agent-sdk` 分发。官方仓库提供示例、脚本和变更记录，未公开完整的 TypeScript SDK 实现，[许可](https://github.com/anthropics/claude-agent-sdk-typescript/blob/main/LICENSE.md)也与 Python 封装层不同。 |

## 安装和离线检查

从仓库根目录进入本项目。使用 [uv](https://docs.astral.sh/uv/) 和 Python 3.12 安装锁定的依赖。

```bash
cd sdks/claude-sdk
uv sync --locked
uv run --locked python main.py --help
uv run --locked python main.py --check
```

`--check` 用虚构的环境变量验证网关地址、模型和认证映射，再通过真实的内存 MCP 客户端查询订单，检查合计、未知订单和非法格式。整个过程无需 Key，也不会启动 Claude Code 或调用真实模型。

SDK [默认优先查找随包的 CLI](https://github.com/anthropics/claude-agent-sdk-python/blob/v0.2.189/src/claude_agent_sdk/_internal/transport/subprocess_cli.py#L273-L300)。若机器上已有兼容版本的 `claude`，可以在 `ClaudeAgentOptions` 中用 `cli_path` 指定路径，也可用 `uv sync --locked --no-binary-package claude-agent-sdk` 安装同版本源码包，复用 `PATH` 中的 CLI。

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

真实请求会发送至配置的模型服务，按服务商规则计费。`main.py` 展示工具调用、工具结果、最终回答和轮数。

## 实现

- [main.py](./main.py) 读取共享配置和用户问题，处理工具事件、错误与 180 秒总超时。
- [agent.py](./agent.py) 在 `ClaudeAgentOptions.env` 中为子进程指定 DeepSeek 地址、认证和模型。每次运行都使用独立的临时 Claude 配置目录，并覆盖继承的旧凭证和云服务路由。退出时清理临时目录。
- [shared/orders.py](../../shared/orders.py) 负责校验订单号、查找订单和返回错误码。所有 Python 示例共用这个函数。
- [claude_mcp.py](./claude_mcp.py) 用 `@tool` 和 `create_sdk_mcp_server` 在当前 Python 进程内注册工具。回调从参数字典取出 `orderId`，调用共享查询函数，将结果转换为 SDK 所需的文本块和 `is_error` 标记。Codex 和 DeepSeek Harness 使用[独立的 stdio 服务](../../shared/order_mcp.py)，可对照两种注册方式。

本例关闭内置工具，只挂载订单 MCP 服务，并预批准 `mcp__orders__get_order`。其余需要交互授权的调用会被拒绝。每次最多执行 6 轮，CLI 的 `max_budget_usd` 使用自身估价，不能精确限制 DeepSeek 账单。`receive_response()` 读到 `ResultMessage` 后结束，程序还会检查任务是否成功，因为超出轮次上限也可能收到结束消息。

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
