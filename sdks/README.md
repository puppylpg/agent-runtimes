# 已封装的 Agent SDK 使用演示

本目录展示如何使用 Python SDK 驱动 Claude Code、Codex 和 DeepSeek Harness。核心执行流程由各自的运行时提供，业务开发者通过指令、工具、权限、会话等公开接口定制并调用订单助手。

与用于组合组件、构建 Agent 或自有 SDK 的 [`frameworks/`](../frameworks/README.md) 相比，这一类更侧重在已封装的 Agent 能力上开发业务应用，直接替换内部执行机制的范围通常更小。完整分类依据见[根 README](../README.md)。

所有示例使用 Python，读取仓库根目录 [`shared/`](../shared/) 的同一份订单、场景和 [DeepSeek 环境变量配置](../shared/deepseek_config.py)。在 zsh 中导出 `DEEPSEEK_API_KEY`、`DEEPSEEK_MODEL`、`DEEPSEEK_BASE_URL` 后即可运行。官方根地址统一为 `https://api.deepseek.com`，Codex 调用 Responses，Claude 和 DeepSeek Harness 自动切换到 `/anthropic` 下的 Messages。

| 子项目 | 主要调用方式 |
| --- | --- |
| [claude-sdk](./claude-sdk/) | `ClaudeAgentOptions`、`ClaudeSDKClient` 与进程内 MCP 工具 |
| [codex-sdk](./codex-sdk/) | 官方 `AsyncCodex`、线程和执行事件，以及 stdio MCP 工具 |
| [deepseek-harness-sdk](./deepseek-harness-sdk/) | `DeepSeekHarness` 启动 `dsh`，给 `sdk-minimal` 配置 stdio MCP 订单工具 |

从仓库根目录进入任一子项目，按其 README 安装依赖并运行。例如：

```bash
cd sdks/claude-sdk
uv sync --locked
uv run --locked python main.py --check
```

`--check` 不需要 API Key。Claude 和 Codex 示例检查本地工具和配置。DeepSeek Harness 示例还会启动实际的 `dsh`，通过本机模拟模型响应验证工具调用和最终回答。请保留 `sdks/<项目>/` 与根目录 `shared/` 的相对位置。
