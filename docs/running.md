# 运行示例和离线检查

[frameworks/](../frameworks/README.md) 下的五个项目各有两个入口，分别运行手写循环和调用自封装 SDK 的业务 demo。[sdks/](../sdks/README.md) 下的十一个项目各有一个入口，包含这五个框架的原生 SDK 用法。只试一个项目时，进入它的目录安装依赖即可。

加上 `--mock_llm` 可以离线运行预设的订单场景，无需 API Key，也不会消耗模型额度。大多数示例在本机模拟模型回复，实际执行订单工具。Claude 和 Codex 跳过模型交互，只验证配置和 MCP 工具。

## 运行命令速查

在选定的子项目目录里执行安装和运行命令。十一个 Python 项目用 [uv](https://docs.astral.sh/uv/) 管理各自的 Python 3.12 环境，两个 Eino 项目共用根目录的 [go.mod](../go.mod)，需要 Go 1.23+。四个 Pi 项目都需要 Node.js 22.19.0+ 和 npm，其中只有 Pi RPC 需要 Python。请保留根目录的 [pyproject.toml](../pyproject.toml)、[shared/](../shared/) 和子项目的相对位置。

| 进入子项目 | 安装依赖 | 离线检查 |
| --- | --- | --- |
| [AgentScope](../frameworks/agentscope/)、[OpenAI Agents SDK v0](../frameworks/openai-agents-sdk/)、[Google ADK](../frameworks/google-adk/) | `uv sync --locked` | `uv run --locked python -m framework.main --mock_llm`<br>`uv run --locked python -m demo.main --mock_llm` |
| [Eino 框架](../frameworks/eino/) | `go mod download` | `go run ./framework --mock_llm`<br>`go run ./demo --mock_llm` |
| [AgentScope SDK](../sdks/agentscope/)、[OpenAI Agents SDK v0](../sdks/openai-agents-sdk-v0/)、[Google ADK Runner](../sdks/google-adk/) | `uv sync --locked` | `uv run --locked python main.py --mock_llm` |
| [Eino ADK](../sdks/eino/) | `go mod download` | `go run . --mock_llm` |
| [OpenAI Agents SDK v1 Alpha](../sdks/openai-agents-sdk-v1/)、[Claude](../sdks/claude-sdk/)、[Codex](../sdks/codex-sdk/)、[DeepSeek Harness](../sdks/deepseek-harness-sdk/) | `uv sync --locked` | `uv run --locked python main.py --mock_llm` |
| [Pi Framework](../frameworks/pi/) | `npm ci` | `node framework/main.ts --mock_llm`<br>`node demo/main.ts --mock_llm` |
| [Pi Agent Core](../sdks/pi-agent-core/)、[Pi 内嵌 Runtime](../sdks/pi-embed-runtime/) | `npm ci` | `node main.ts --mock_llm` |
| [Pi RPC](../sdks/pi-rpc/) | `uv sync --locked`<br>`npm ci` | `uv run --locked python main.py --mock_llm` |

所有入口都支持 `--help`。各框架下的 `sdk/` 仅保留指路 README，原生 SDK 请在对应的 `sdks/` 项目运行。

原来的 Python 框架入口 `python main.py` 和 Eino 的 `go run .` 继续运行内置循环。AgentScope 的 `python sdk_demo.py` 和 Eino 的 `go run ./examples/sdk` 转到新的业务 demo。兼容命令不重复计入入口总数。

## 配置 DeepSeek

使用 DeepSeek 官方服务，只需在启动程序的终端导出 `DEEPSEEK_API_KEY`。如果已经写入 `~/.zshrc`，新开一个 zsh 终端或执行 `source ~/.zshrc`。从 IDE 启动时也要让运行进程继承相同的环境。示例不会自行执行 shell 配置或加载项目 `.env`。

| 变量 | 用途 | 未设置时 |
| --- | --- | --- |
| `DEEPSEEK_API_KEY` | DeepSeek API 密钥 | 真实调用前报错，`--mock_llm` 无需密钥 |
| `DEEPSEEK_MODEL` | 所有入口使用同一个模型 ID，例如 `deepseek-v4-pro` | `deepseek-flash` |
| `DEEPSEEK_BASE_URL` | OpenAI 兼容的 API 根地址 | `https://api.deepseek.com` |

在[运行命令](#运行命令速查)中去掉 `--mock_llm` 即可调用真实模型，也可以在末尾加上自定义问题。例如在 `frameworks/agentscope/` 里执行 `uv run --locked python -m demo.main "查询 DEMO-9999"`。**真实请求会将问题、指令和查到的订单字段发给模型服务，并消耗 API 额度。**

`DEEPSEEK_BASE_URL` 留空时使用官方服务，也可以填写 `https://api.deepseek.com/v1`。使用自建网关时，请先核对[各项目使用的协议和请求路径](./model-protocols.md#请求发到哪里)。

## 怎样核对一次真实调用

2026-12-30 用 `deepseek-v4-pro` 实测 [Agents SDK v1 Alpha](../sdks/openai-agents-sdk-v1/README.md)。`Agent.run()` 只调用一次，收到 2 次模型响应，两次工具查询分别返回 29900 分（待发货）和 12900 分（已发货），最终回答为 **428.00 元**。

下面节选此前用 `deepseek-v4-pro` 实测默认问题时的关键字段。该次实测覆盖目录调整前的 9 个入口。其余入口另有离线检查。实际模型的调用顺序和措辞可能不同。

```text
[调用工具] get_order {"orderId": "DEMO-1001"}
[工具结果] {"orderId": "DEMO-1001", "totalAmountCents": 29900, "status": "待发货"}
[调用工具] get_order {"orderId": "DEMO-1002"}
[工具结果] {"orderId": "DEMO-1002", "totalAmountCents": 12900, "status": "已发货"}
[最终回答] 两笔订单合计 428.00 元。
```

不同运行时可能给工具名加上 `mcp__orders__` 前缀，也可能先发出两个调用再依次返回结果。核对时按订单号匹配参数和返回值。再试试不存在的 `DEMO-9999` 和格式错误的 `invalid`，工具应分别返回 `ORDER_NOT_FOUND` 和 `INVALID_ORDER_ID`。所有[订单](../shared/orders.json)均为虚构数据，金额以分存储。

## 批量安装 Python 依赖

在仓库根目录用 Bash 或 zsh 执行。脚本会按[当前平台](../scripts/project_support.py)跳过没有兼容原生包的 [v1 Alpha](../sdks/openai-agents-sdk-v1/README.md#先跑一次)，其他示例仍可运行。

```bash
for project in frameworks/*/pyproject.toml sdks/*/pyproject.toml
do
    directory=$(dirname "$project")
    python3 scripts/project_support.py "$directory" || continue
    uv sync --locked --project "$directory" || break
done
```

到这里就可以[生成 OpenIDEA 调试配置](./openidea.md)。如需检查整个仓库，还要在四个 Pi 子项目里分别安装 npm 依赖，并下载 Eino 的 Go 依赖。

## 检查整个仓库

从仓库根目录执行。检查脚本使用已有虚拟环境，请先完成上面的批量安装。

```bash
(cd frameworks/pi && npm ci)
(cd sdks/pi-agent-core && npm ci)
(cd sdks/pi-embed-runtime && npm ci)
(cd sdks/pi-rpc && npm ci)
go mod download
python3 scripts/check.py
```

[检查脚本](../scripts/check.py) 运行共享订单测试、Python 编译和单元测试、TypeScript 类型检查和单元测试、Go 静态检查、构建和测试，以及 21 个入口的 `--mock_llm`（不支持 v1 的平台为 20 个）。框架示例及其原生 SDK 使用模拟模型响应，验证多次工具调用和结果配对。Claude 与 Codex 检查工具及配置。Agents SDK v1 和内嵌 Pi 在应用进程中运行，DeepSeek Harness 和 Pi RPC 分别启动 `dsh` 和 `pi --mode rpc`，都与本机模拟模型交互。离线检查不会验证真实密钥或模型服务的可用性。
