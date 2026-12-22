# Codex Python SDK + DeepSeek 订单查询 Agent

使用官方 **`openai-codex` Python SDK** 启动本地 Codex app-server。Codex 负责线程和工具循环，DeepSeek 通过 Responses API 提供模型推理，Python FastMCP 通过 stdio 提供本地 `get_order(orderId)`。

和其他项目一样，读取 `../../shared/orders.json` 与 `../../shared/scenario.json`。默认查询机械键盘订单 `DEMO-1001`（299 元）和无线鼠标订单 `DEMO-1002`（129 元），说明状态并计算合计 **428 元**。

本例属于 [`sdks/`](../README.md) 的现成 SDK 使用演示。以下 `cd` 命令从仓库根目录执行。

## 运行

需要 Python 3.11+ 和 [uv](https://docs.astral.sh/uv/)。`.python-version` 选择 Python 3.12。在已经导出三个 DeepSeek 变量的 zsh 中执行。

```bash
cd sdks/codex-sdk
uv sync --locked
uv run main.py --check
uv run main.py
uv run main.py "查询 DEMO-1001 的商品、金额和状态"
uv run main.py "帮我查询 DEMO-9999"
```

实际运行从启动进程的环境读取配置，详见 [共享配置](../../shared/deepseek_config.py)。如果刚编辑过 `~/.zshrc`，请在同一个终端先执行 `source ~/.zshrc`。无需项目 `.env` 或 OpenAI 登录。

| 环境变量 | 用途 |
| --- | --- |
| `DEEPSEEK_API_KEY` | 必填。Codex 的自定义模型提供方从该变量读取密钥 |
| `DEEPSEEK_MODEL` | 默认 `deepseek-flash` |
| `DEEPSEEK_BASE_URL` | 默认 `https://api.deepseek.com`，Codex 在根地址后追加 `/responses` |

DeepSeek 官方根地址同时支持 Chat Completions 和 Responses。使用自定义网关时，需要支持流式 Responses 和 Codex 的 MCP 工具命名空间（`namespace`）。仅实现 Chat Completions 的网关无法运行这个示例。真实调用会消耗 DeepSeek API 额度。

依赖固定为 `openai-codex==0.172.0`、`mcp==1.30.0`，并提供 `uv.lock`。MCP 固定在 v1，因为这里使用该版本的 FastMCP API。正常安装会下载 SDK 自带的同版本 `openai-codex-cli-bin`，无需另外安装 Node.js。

如已安装同版 Codex CLI，可选用环境变量 `CODEX_BIN` 指定该程序的绝对路径，并跳过 SDK 附带的运行时。

```bash
uv sync --locked --no-install-package openai-codex-cli-bin
export CODEX_BIN=/absolute/path/to/codex
uv run --locked --no-sync main.py
```

## 代码如何工作

| 文件 | 内容 |
| --- | --- |
| [shared/orders.py](../../shared/orders.py) | 校验订单号、查询订单并返回业务结果 |
| [shared/order_mcp.py](../../shared/order_mcp.py) | 用 FastMCP 注册 `get_order`，通过 stdio 提供服务。DeepSeek Harness 也使用这个模块 |
| `agent.py` | SDK 配置、临时工作目录、认证、线程创建与事件处理 |
| `main.py` | CLI、自定义问题、离线检查和 120 秒超时 |

示例在启动 app-server 时注册名为 `deepseek_demo` 的 DeepSeek 提供方，设置 `wire_api="responses"`、`env_key="DEEPSEEK_API_KEY"` 和 `base_url`。线程沿用同一提供方和模型。下面摘出一次问答的主要步骤，完整的错误处理与清理见 [agent.py](./agent.py)。

```python
# directory 和 home 分别用作任务工作区和 Codex 配置目录。
config = runtime_config(directory, home, model, base_url)
async with AsyncCodex(config) as codex:
    # thread_options 包含系统指令、模型、权限和订单 MCP 服务。
    thread = await codex.thread_start(**thread_options(directory, model))
    turn = await thread.turn(prompt)
    async for event in turn.stream():
        # 显示工具调用、工具结果并提取最终回答
        ...
```

SDK 管理 Codex 子进程和协议，Codex 管理模型与工具之间的调用循环。本例消费事件流，完成后统一输出最终回答。初始化和执行都置于 `try/finally` 内，`close()` 负责结束运行时，临时目录随后清理。超过 120 秒或发生 API 错误时以非零状态退出。

## 配置范围

每次问答都会创建两个临时目录，等子进程退出后一起清理。

- `CodexConfig.cwd` 指向空工作区，避免加载本仓库的项目配置。`uv sync --locked` 会把共享包装入项目虚拟环境。Codex 用 `sys.executable` 指定该环境的 Python，再用 `-m shared.order_mcp` 启动工具服务，因此工作目录变化不影响模块加载。
- `CodexConfig.env` 为 app-server 指定临时的 `CODEX_HOME`，避免混入个人配置中的指令和 MCP 服务。子进程从环境继承 `DEEPSEEK_API_KEY`，命令行只传变量名。父进程的配置与登录记录保持原样。

线程注册 `orders` 服务，只启用 `get_order`。示例还关闭了 shell、搜索、hooks、插件等与订单查询无关的功能。系统和管理员配置仍然生效。

## 无 Key 检查

```bash
uv run main.py --help
uv run main.py --check
uv run python -m compileall -q main.py agent.py ../../shared
```

`--check` 用虚构配置验证提供方、模型、Responses 端点、临时目录、凭据变量和 MCP 工具列表。它从线程配置中提取实际的启动命令与参数，在空目录中启动 FastMCP 子进程，经 MCP 协议调用工具，检查两笔订单、合计金额、订单不存在和格式错误。检查不读取用户 Codex 配置，不启动 Codex app-server，也不请求模型。

离线检查通过不代表真实 API 已连通。运行真实任务前需要有效 API Key、可用模型以及正常的 Codex runtime。复制项目时请保留与 `shared/` 的相对位置。

## 官方资料

- [DeepSeek 接入 Codex](https://api-docs.deepseek.com/zh-cn/quick_start/agent_integrations/codex/)
- [DeepSeek Responses API](https://api-docs.deepseek.com/zh-cn/guides/responses_api/)
- [Codex SDK（包含 Python）](https://developers.openai.com/codex/sdk/)
- [Python SDK API](https://github.com/openai/codex/blob/rust-v0.172.0/sdk/python/docs/api-reference.md)
- [Codex MCP 配置](https://developers.openai.com/codex/mcp/)
- [MCP Python SDK v1](https://github.com/modelcontextprotocol/python-sdk/tree/v1.x)
