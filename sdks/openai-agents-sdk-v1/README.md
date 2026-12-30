# OpenAI Agents SDK v1 Alpha 订单助手

本例使用 [v1.0.0-alpha.7](https://github.com/openai/openai-agents-python/releases/tag/v1.0.0-alpha.7) 的 `openai_agents.Agent`。一次 `await agent.run(question)` 通过 PyO3 调用 Rust Codex Core 0.173.0。模型请求循环和 Python 订单工具都在当前进程里运行。

## 先跑一次

```bash
cd sdks/openai-agents-sdk-v1
uv sync --locked
uv run --locked python main.py --mock_llm
uv run --locked python -m unittest discover -v
```

- **平台**。本例使用 Python 3.12。[pyproject.toml](./pyproject.toml) 从 GitHub Release 选择预编译 wheel，支持 Apple Silicon 的 macOS 11+、Linux x86_64 或 aarch64（glibc 2.28+）和 Windows x64。
- **版本**。v0 和 v1 的包名都是 `openai-agents`，请在各自目录安装。v1 还依赖 [`openai-codex-cli-bin==0.173.0`](./uv.lock)，这个示例无需另装或登录 Codex CLI。
- **离线检查**。[`--mock_llm`](./checks.py) 用 SDK 自带的本地 Responses 服务发出两次同名工具调用，核对第二次请求中的调用 ID 和订单结果，再计算合计。[单元测试](./test_agent.py) 另测分轮调用、订单错误和模型调用上限。

[配置 DeepSeek](../../docs/running.md#配置-deepseek) 后，在当前目录运行 `uv run --locked python main.py "查询 DEMO-9999"` 会产生真实请求。远程网关须通过 HTTPS 支持流式 [Responses API](https://api-docs.deepseek.com/zh-cn/guides/responses_api/)。[实测记录](../../docs/running.md#怎样核对一次真实调用)包含默认问题的模型响应次数和金额。

## 谁把第二次请求发给 DeepSeek

```mermaid
sequenceDiagram
    participant A as Python 应用
    participant C as Rust Codex Core
    participant T as Python get_order
    participant M as DeepSeek
    Note over A,T: 三者在同一个 Python 进程中
    A->>C: Agent.run 提交问题和函数定义（PyO3）
    C->>M: POST /responses
    M-->>C: 两个 function_call，各带一个 call_id
    loop 每笔订单
        C->>T: 用 orderId 调用 Python 函数
        T-->>C: 订单字典，SDK 序列化为 JSON
    end
    C->>M: 按 call_id 回填两条 function_call_output
    M-->>C: 商品、金额、状态和合计
    C-->>A: RunResult
```

[create_agent](./agent.py#L14-L37) 用 `@codex.function_tool` 注册查询函数，`tool_mode="direct"` 让模型直接请求函数。子 Agent、技能和项目指令分别通过其他选项关闭。[run_order_agent](./agent.py#L40-L50) 设置 `environment=None`，不提供文件和命令执行环境。Python 工具仍按应用进程的权限运行。整轮限时 120 秒，主模型最多请求 6 次。

## 想自己控制循环，可以改哪里

- **修改下一次输入**。本例的 API Key 模式支持 [model_input_filter](https://github.com/openai/openai-agents-python/blob/v1.0.0-alpha.7/src/openai_agents/codex/model_input.py)，可修改本次请求的副本，保留原历史。[RunHooks](https://github.com/openai/openai-agents-python/blob/v1.0.0-alpha.7/src/openai_agents/codex/hooks.py) 用于观察。
- **停止执行**。`max_turns=1` 仍允许第一轮工具执行，第二次推理才会抛出 `MaxTurnsExceeded`。要等当前步骤完成再停，可以用 [session.stop_after_step()](https://github.com/openai/openai-agents-python/blob/v1.0.0-alpha.7/src/openai_agents/codex/session.py)。
- **逐步调度**。实验性的 [model_steps](https://github.com/openai/openai-agents-python/blob/v1.0.0-alpha.7/src/openai_agents/experimental/model_steps.py) 可调度单次推理，SDK 负责工具分发和结果配对。要自己合并查询、按 ID 回填，可对照 [v0 手写循环](../../frameworks/openai-agents-sdk/framework/loop.py)和 [v0 Runner](../openai-agents-sdk-v0/agent.py)。v1 的 [Classic 兼容入口](https://openai.github.io/openai-agents-python/beta/v1/migration/) 也保留了 [Model.get_response()](https://github.com/openai/openai-agents-python/blob/v1.0.0-alpha.7/src/openai_agents/classic/models/interface.py)。
