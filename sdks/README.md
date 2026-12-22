# 已封装的 Agent SDK 使用演示

本目录展示如何使用 Python SDK 驱动 Claude Code、Codex 和 DeepSeek Harness。核心执行流程由各自的运行时提供，业务开发者通过指令、工具、权限、会话等公开接口定制并调用订单助手。

想看业务 SDK 的内部实现，可以对照 [`frameworks/`](../frameworks/README.md) 的四个项目。那里先用框架组件手写循环，再将它封装为订单 SDK，业务方通过 `demo/` 调用。这里的三个示例直接接入厂商提供的运行时。完整分类依据见[为什么分成 Framework 和 SDK](../README.md#为什么分成-framework-和-sdk)。

所有示例使用 Python，读取仓库根目录 [`shared/`](../shared/) 的同一份订单、场景和 [DeepSeek 环境变量配置](../shared/deepseek_config.py)。在 zsh 中导出 `DEEPSEEK_API_KEY`、`DEEPSEEK_MODEL`、`DEEPSEEK_BASE_URL` 后即可运行。官方根地址统一为 `https://api.deepseek.com`，Codex 调用 Responses，Claude 和 DeepSeek Harness 自动切换到 `/anthropic` 下的 Messages。

| 子项目 | 主要调用方式 |
| --- | --- |
| [claude-sdk](./claude-sdk/) | `ClaudeAgentOptions`、`ClaudeSDKClient` 与进程内 MCP 工具 |
| [codex-sdk](./codex-sdk/) | 官方 `AsyncCodex`、线程和执行事件，以及 stdio MCP 工具 |
| [deepseek-harness-sdk](./deepseek-harness-sdk/) | `DeepSeekHarness` 启动 `dsh`，给 `sdk-minimal` 配置 stdio MCP 订单工具 |

可以先从 [Codex 的事件处理](./codex-sdk/agent.py) 读起。`turn.stream()` 让应用看见订单工具的调用和结果。把结果发回模型、继续下一轮推理的工作由 app-server 负责。对照 [OpenAI Agents SDK 的手写循环](../frameworks/openai-agents-sdk/framework/loop.py)，就能看到应用接手调度后需要维护哪些状态。

下面以 Claude 为例，从仓库根目录进入子项目，安装依赖并执行离线检查。

```bash
cd sdks/claude-sdk
uv sync --locked
uv run --locked python main.py --check
```

`--check` 不需要 API Key。Claude 和 Codex 示例检查本地工具和配置。DeepSeek Harness 示例还会启动实际的 `dsh`，通过本机模拟模型响应验证工具调用和最终回答。请保留 `sdks/<项目>/` 与根目录 `shared/` 的相对位置。
