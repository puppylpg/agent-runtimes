# 开源范围和源码入口

[订单时序图](../README.md)里，两次 `get_order` 都返回了，接下来要把两份结果发给 DeepSeek。如果想找到发出这次请求的代码，顺着 Python SDK 能追到哪一步？

[Claude Agent SDK](../sdks/claude-sdk/README.md#安装包里有什么源码在哪里) 随 Python 包附带 `claude`，[Codex SDK](../sdks/codex-sdk/README.md#sdk-启动的是哪个-codex) 通过依赖安装 `codex`。两者都自动启动 CLI 的非交互入口，版本可能与终端里的命令不同。

- **Codex** 从 [`thread.turn(prompt)`](../sdks/codex-sdk/agent.py#L119-L128) 追到 [App Server](../sdks/codex-sdk/README.md#从源码看各部分如何配合)，还能继续读 Rust 核心。看它怎样[处理工具调用](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/core/src/stream_events_utils.rs#L357-L400)，再回到 [`run_turn` 的循环](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/core/src/session/turn.rs#L536-L646)，就能找到下一次模型请求。
- **Claude** 从 [`client.query(prompt)`](../sdks/claude-sdk/agent.py#L82-L91) 往下看，能读到 Python SDK 怎样[接收 MCP 请求、回传工具结果](https://github.com/anthropics/claude-agent-sdk-python/blob/v0.2.189/src/claude_agent_sdk/_internal/query.py#L711-L743)。接下来由 `claude` 子进程请求模型，这段循环的实现没有公开。

| 组件 | 公开范围 | 源码与参考资料 |
| --- | --- | --- |
| OpenAI Agents SDK | [v0.26.1](https://github.com/openai/openai-agents-python/tree/v0.26.1) 和 [v1.0.0-alpha.7](https://github.com/openai/openai-agents-python/tree/v1.0.0-alpha.7) 的 Python 代码按 MIT 发布。嵌入的 Codex Core 另用 Apache 2.0。 | [v0 Runner](https://github.com/openai/openai-agents-python/blob/v0.26.1/src/agents/run.py) 和 [v1 PyO3 依赖](https://github.com/openai/openai-agents-python/blob/v1.0.0-alpha.7/native/codex/Cargo.toml#L18-L32) |
| Codex | [openai/codex](https://github.com/openai/codex) 按 Apache 2.0 公开 CLI、Rust 核心、App Server、Python 和 TypeScript SDK。官方[开源清单](https://developers.openai.com/codex/open-source/)把 IDE 扩展与 Codex Cloud 服务列为未开源。 | [Python 客户端启动子进程](https://github.com/openai/codex/blob/rust-v0.172.0/sdk/python/src/openai_codex/client.py) → [Rust run_turn](https://github.com/openai/codex/blob/rust-v0.172.0/codex-rs/core/src/session/turn.rs) |
| Claude Code | [产品仓库](https://github.com/anthropics/claude-code)公开了[部分内置扩展](https://github.com/anthropics/claude-code/tree/main/mods)。完整 CLI 核心和 Agent Loop 未开源，适用[商业条款](https://github.com/anthropics/claude-code/blob/main/LICENSE.md)。 | [官方运行原理](https://code.claude.com/docs/en/how-claude-code-works)和[版本发布](https://github.com/anthropics/claude-code/releases) |
| Claude Agent SDK | [Python 封装层](https://github.com/anthropics/claude-agent-sdk-python/tree/v0.2.189)按 MIT 发布，随包的 Claude Code 有单独许可。[TypeScript 仓库](https://github.com/anthropics/claude-agent-sdk-typescript)公开了示例和更新记录，未公开完整实现。 | [启动和通信](https://github.com/anthropics/claude-agent-sdk-python/blob/v0.2.189/src/claude_agent_sdk/_internal/transport/subprocess_cli.py) → [进程内 MCP 回调](https://github.com/anthropics/claude-agent-sdk-python/blob/v0.2.189/src/claude_agent_sdk/_internal/query.py) |
| DeepSeek Harness | [Python SDK 和 dsh](https://github.com/deepseek-ai/deepseek-harness/tree/dsh-v0.3.0-rc.2) 按 MIT 发布。 | [TypeScript 循环](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.3.0-rc.2/packages/core/agent-loop/src/agent.ts) |
