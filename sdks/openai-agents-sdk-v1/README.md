# OpenAI Agents SDK v1 Alpha + DeepSeek 订单助手

调用一次 `await agent.run(question)`，DeepSeek 可以先要求查两次订单，再根据工具结果作答。这里用 [v1.0.0-alpha.7](https://github.com/openai/openai-agents-python/releases/tag/v1.0.0-alpha.7) 的 `openai_agents.Agent` 定义助手。**循环由 Python 进程内的 Rust Codex Core 0.173.0 推进**，订单工具也是本进程的 Python 函数。读 [agent.py](./agent.py) 就能看到业务代码需要写的全部接入逻辑。

## 先跑一次

从仓库根目录进入项目。用 [uv](https://docs.astral.sh/uv/) 管理独立的 Python 3.12 环境。v0 和 v1 都叫 `openai-agents`，直接在旧环境里升级会替换 [v0 示例](../../frameworks/openai-agents-sdk/)的依赖。

```bash
cd sdks/openai-agents-sdk-v1
uv sync --locked
uv run --locked python main.py --check
uv run --locked python -m unittest discover -v
```

[pyproject.toml](./pyproject.toml) 按平台选择官方 GitHub Release 的预编译 wheel，[uv.lock](./uv.lock) 固定版本和哈希，常规 PyPI 依赖使用阿里云镜像。支持 Apple Silicon 的 macOS 11+、Linux x86_64 或 aarch64（glibc 2.28+）和 Windows x64。首次安装需要下载原生组件。这个 Alpha 还依赖与内嵌核心同版本的 `openai-codex-cli-bin==0.173.0`，订单循环直接调用内嵌库，无需额外安装或登录 Codex CLI。

真实调用会消耗 DeepSeek API 额度。在当前终端按[共享配置](../../docs/running.md#配置-deepseek)导出 `DEEPSEEK_API_KEY`。可选的 `DEEPSEEK_MODEL` 默认是 `deepseek-flash`，`DEEPSEEK_BASE_URL` 默认是 `https://api.deepseek.com`。自定义网关需要提供流式 [Responses API](https://api-docs.deepseek.com/zh-cn/guides/responses_api/)，远程地址须使用 HTTPS。

```bash
uv run --locked python main.py
uv run --locked python main.py "查询 DEMO-9999"
```

2026-12-30 用 `deepseek-v4-pro` 运行[默认问题](../../shared/scenario.json)，一次 `run()` 收到 **2 次模型响应**。以下是这次实际调用的摘要，其他模型可能分两轮提出查询。

| 本地工具收到的订单号 | 返回的商品 | 金额（分） | 状态 |
| --- | --- | ---: | --- |
| DEMO-1001 | 机械键盘 × 1 | 29900 | 待发货 |
| DEMO-1002 | 无线鼠标 × 1 | 12900 | 已发货 |

DeepSeek 在最终回答中换算为 **299.00 元 + 129.00 元 = 428.00 元**。金额来自[共享订单](../../shared/orders.json)。`expectedTotalAmountCents` 仅用于离线核对，程序不会把预期总价写进提示词。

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

1. [main.py](./main.py) 读取 [DeepSeek 配置](../../shared/deepseek_config.py)。`ResponsesProvider` 把模型请求发给 DeepSeek，Codex Core 在本机运行。
2. [create_agent](./agent.py) 用 `@codex.function_tool` 注册 `get_order(orderId)`。`tool_mode="direct"` 让模型直接请求函数，关闭子 Agent、技能发现和项目指令读取。运行时传入 `environment=None`，不提供文件和命令执行环境。Python 工具仍按应用进程的权限运行。
3. `run_order_agent` 等待一轮问答，最多请求主模型 6 次，整轮超时 120 秒。工具回调负责查询，`show_lookup` 只展示查到的结果。引擎负责匹配调用 ID、组织历史、继续推理和结束，应用读取 `result.output_text`。

## 与 v0、Codex SDK、Claude Agent SDK 对照

| 入口 | 这个示例交给开发者什么 | 谁继续调用模型 |
| --- | --- | --- |
| [v0 手写循环](../../frameworks/openai-agents-sdk/framework/loop.py) | 拿到一整批调用，自己决定是否合并查询、如何配对和回填 | 应用调用 `model.get_response()`，走 Chat Completions |
| [v0 内置循环](../../frameworks/openai-agents-sdk/sdk/agent.py) | 配置模型、函数工具和轮数 | Python `Runner.run()` |
| **v1 新入口** | 在 Python 里定义 Agent 和工具，可设置输入过滤、审批、会话存储 | PyO3 绑定的 Codex Core，走 Responses |
| [Codex SDK](../codex-sdk/) | 创建 Thread 和 Turn，订阅工具事件。当前示例用 stdio MCP，另有[直接注册 Python 函数的注释示例](../codex-sdk/agent.py#L105-L117) | `codex app-server` 子进程中的 Codex Core，走 Responses |
| [Claude Agent SDK](../claude-sdk/) | 提交问题，接收消息，向子进程提供进程内 MCP 工具 | `claude` 子进程，走 Messages |

### 想自己控制循环，可以改哪里

- **修改下一次输入**。在本例使用的 API Key 模式下，[model_input_filter](https://github.com/openai/openai-agents-python/blob/v1.0.0-alpha.7/src/openai_agents/codex/model_input.py) 能修改主 Agent 当次请求的副本，保存的历史保持原样。[RunHooks](https://github.com/openai/openai-agents-python/blob/v1.0.0-alpha.7/src/openai_agents/codex/hooks.py) 用于观察，修改观察到的对象不会改写请求。
- **限制或停止执行**。`max_turns` 限制模型请求次数。即使设成 1，工具也可能先执行，随后尝试第二次推理时抛出 `MaxTurnsExceeded`。要等当前工具完成再停，可在活动会话调用 [session.stop_after_step()](https://github.com/openai/openai-agents-python/blob/v1.0.0-alpha.7/src/openai_agents/codex/session.py)。实验性的 [model_steps](https://github.com/openai/openai-agents-python/blob/v1.0.0-alpha.7/src/openai_agents/experimental/model_steps.py) 可调度单次推理，SDK 仍负责工具分发和结果配对。
- **重写每一步**。如果要先收齐两个调用、合并成一次数据库请求、再按两个 ID 返回结果，直接看 v0 的手写循环。v1 的 [Classic 兼容入口](https://openai.github.io/openai-agents-python/beta/v1/migration/)也保留了 Python [Model.get_response()](https://github.com/openai/openai-agents-python/blob/v1.0.0-alpha.7/src/openai_agents/classic/models/interface.py)。本例选用新入口，因此归入 `sdks/`。

## 核对源码和离线测试

[Agents SDK Python](https://github.com/openai/openai-agents-python/blob/v1.0.0-alpha.7/LICENSE) 采用 MIT 许可。[native/codex/Cargo.toml](https://github.com/openai/openai-agents-python/blob/v1.0.0-alpha.7/native/codex/Cargo.toml#L18-L32) 固定了 PyO3 和 [Apache 2.0 的 Codex Core](https://github.com/openai/codex/blob/rust-v0.173.0/LICENSE) 依赖。可以从 [Agent.run](https://github.com/openai/openai-agents-python/blob/v1.0.0-alpha.7/src/openai_agents/codex/agent.py) 跟到 [Rust 的 run_turn](https://github.com/openai/codex/blob/rust-v0.173.0/codex-rs/core/src/session/turn.rs)。对照 Claude，公开的 Python 封装可以读到启动子进程和工具回调，Claude Code 的完整内层循环未公开。详见[开源范围和源码入口](../../docs/source-code.md)。

[--check](./checks.py) 使用 SDK 自带的本地模拟 Responses 服务。它让引擎一次接收两个同名调用，再检查第二次请求中的实际结果、调用 ID 和合计。模拟回答只写“查询完成”，防止用预设的 428 元冒充查单结果。[单元测试](./test_agent.py) 还覆盖分两次发出调用、订单不存在、编号格式错误和模型调用上限。
