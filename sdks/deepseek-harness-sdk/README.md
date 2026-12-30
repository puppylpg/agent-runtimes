# DeepSeek Harness SDK 订单查询助手

Python 应用调用一次 `session.run()`，本机 `dsh` 就能按模型的要求查询两笔订单，把工具结果交回模型，再将最终回答传给应用。默认问题、系统提示词和虚构订单见 [scenario.json](../../shared/scenario.json) 和 [orders.json](../../shared/orders.json)。

## 谁在推进 Agent Loop

```mermaid
sequenceDiagram
    participant P as Python 应用与 SDK
    participant D as 本机 dsh
    participant T as 订单 MCP 子进程
    participant M as DeepSeek 模型服务
    P->>D: 启动 sdk-minimal 并发送 initialize
    P->>D: session/query，提交问题
    D->>M: POST /anthropic/v1/messages
    M-->>D: tool_use，请求查询订单
    D-->>P: session.event，报告工具调用
    D->>T: MCP tools/call，调用 get_order
    T-->>D: 订单结果
    D-->>P: session.event，报告工具结果
    D->>M: 按 tool_use_id 回填 tool_result
    M-->>D: 最终回答
    D-->>P: 回答事件和 session.status 空闲通知
```

图中将两笔查询合并展示。[Python SDK](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.3.0-rc.2/python/sdk/README.zh.md) 和 `dsh` 通过 stdio 逐行交换 JSON-RPC 消息。另有一条 stdio 管道把 `dsh` 接到订单 MCP 服务。[运行时安装包](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.3.0-rc.2/python/sdk-runtime/README.zh.md) 携带编译好的 `dsh` CLI，其 [TypeScript 循环实现](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.3.0-rc.2/packages/core/agent-loop/src/agent.ts#L301-L363) 和 Python SDK 均按 [MIT 许可证](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.3.0-rc.2/LICENSE) 开源。

本例和 [Claude Agent SDK](../claude-sdk/) 都用子进程驱动循环，通过 Messages API 请求 DeepSeek。Claude 示例把订单工具放在应用进程里，本例和 [Codex SDK](../codex-sdk/) 各自启动一份相同的订单 MCP 服务。Codex 和 [OpenAI Agents SDK v1](../openai-agents-sdk-v1/) 都走 Responses API，前者启动 Codex 子进程，后者将 Rust 核心直接嵌入 Python 进程。详见[开源范围和源码入口](../../docs/source-code.md)。

## 先看效果

从仓库根目录运行以下命令。项目通过 [uv](https://docs.astral.sh/uv/) 选择 Python 3.12，并锁定 SDK 和配套运行时为 `0.3.0rc2`。第一次安装会下载平台对应的运行时，无需单独安装桌面应用或 Node.js。

```bash
cd sdks/deepseek-harness-sdk
uv sync --locked
uv run --locked python main.py --check
```

`--check` 不需要 Key。它启动实际的 `dsh` 和 Python MCP 服务，用仅监听本机回环地址的临时 HTTP 服务模拟模型的两轮流式响应。第一轮要求查询两笔订单，同时检查未知订单和非法订单号。第二轮读取工具返回的商品、金额和状态，计算合计，再把回答送回 Harness。

```text
[模拟模型的最终回答]
DEMO-1001，机械键盘，299 元，待发货。
DEMO-1002，无线鼠标，129 元，已发货。
两笔订单合计 428 元。
```

这条命令能验证工具是否注册、共享提示词是否生效、运行时能否执行查询并传回答案。模拟服务预先指定了工具调用，真实模型的工具选择和回答措辞需要用实际 API 验证。

## 调用真实模型

从已导出 DeepSeek 配置的 zsh 终端中运行默认任务，或者在命令后传入自己的订单问题。所有示例共用同一组[环境变量](../../README.md)。

```bash
uv run --locked python main.py
uv run --locked python main.py "查询 DEMO-1001 的商品、金额和订单状态"
uv run --locked python main.py "查一下 DEMO-9999"
```

| 配置 | 用途 |
| --- | --- |
| `DEEPSEEK_API_KEY` | 真实调用必填。可在 [DeepSeek 开放平台](https://platform.deepseek.com/) 获取 |
| `DEEPSEEK_MODEL` | 默认 `deepseek-flash` |
| `DEEPSEEK_BASE_URL` | 统一填写 `https://api.deepseek.com`。[共享配置](../../shared/deepseek_config.py) 为 Harness 自动补上 `/anthropic`，由运行时追加 `/v1/messages`。自定义网关必须支持 [Messages API](https://api-docs.deepseek.com/zh-cn/guides/anthropic_api/) 的流式工具调用 |

真实运行会将问题、系统指令和工具返回的演示数据发送给配置的模型服务，费用按服务商规则计算。CLI 只展示工具调用、工具结果和最终回答。

## 从代码看 Agent 如何运行

1. [shared/orders.py](../../shared/orders.py) 负责查询和校验。订单不存在时返回 `ORDER_NOT_FOUND`，格式错误时返回 `INVALID_ORDER_ID`。[shared/order_mcp.py](../../shared/order_mcp.py) 用 FastMCP 注册只读工具 `get_order(orderId)`，把业务结果转成 MCP 消息。Codex 也使用同一份服务实现。
2. [agent.py](./agent.py) 为每次运行创建临时工作目录和独立的 Harness 主目录。配置补丁让 `dsh` 用当前虚拟环境的 Python 执行 `-m shared.order_mcp`，通过 stdio 连接工具进程。共享包由 `uv sync --locked` 安装，临时目录中无需再放置工具脚本。模型看到的工具全名为 `mcp__orders__get_order`。补丁还关闭默认 Shell、图片读取、MCP 资源发现、会话日志上传和插件清单上报。
3. `DeepSeekHarness.start_session()` 启动 `dsh --profile sdk-minimal --patch …` 并初始化客户端。[`session.run()`](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.3.0-rc.2/python/sdk/src/deepseek_harness/api.py#L202-L261) 提交问题，等本次输入被接收且会话回到空闲状态后返回。程序检查 `finish_reason`，仅在正常完成且有最终文本时返回 `final_response`。初始化默认超时 30 秒，问答阶段限时 180 秒。退出时关闭运行时并清理临时目录。
4. [main.py](./main.py) 处理 CLI 参数和环境配置。[checks.py](./checks.py) 只用于离线演示。

要在 Python 中调用这个示例，可以在本目录运行下面的代码。示例函数封装了上述补丁和生命周期管理。

```python
from agent import run_order_agent
from shared.deepseek_config import load_deepseek

config = load_deepseek()
answer = run_order_agent(
    "查询 DEMO-1002 是否已发货",
    api_key=config.api_key,
    model=config.model,
    base_url=config.anthropic_base_url,
)
print(answer)
```

官方参考包括 [Python SDK 入门](https://deepseek-harness.github.io/deepseek-harness/en/guide/python-sdk)、[对应版本的最小配置](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.3.0-rc.2/packages/bundle/sdk-minimal/cordis.patch.yml) 和 [MCP 客户端配置](https://github.com/deepseek-ai/deepseek-harness/tree/dsh-v0.3.0-rc.2/packages/mcp/mcp-client)。
