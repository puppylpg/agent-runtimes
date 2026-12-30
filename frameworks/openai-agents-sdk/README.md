# OpenAI Agents SDK v0 订单助手

第三方包 [`openai-agents`](./pyproject.toml) 的导入名为 `agents`。在 [`sdk/`](./sdk/) 里，我们直接调用它的 `Runner.run()`。在 [`framework/`](./framework/) 里，我们用它的模型和工具组件自己写循环。再把手写循环封装成自己的订单 SDK [`custom_sdk/`](./custom_sdk/)，业务方就能像 [`demo/`](./demo/) 那样直接调用 `client.ask()`。

## 先找出执行循环的代码

这里锁定 [v0.26.1](https://github.com/openai/openai-agents-python/tree/v0.26.1)，[Python 源码按 MIT 发布](https://github.com/openai/openai-agents-python/blob/v0.26.1/LICENSE)。三个入口都在 Python 进程里使用 Chat Completions，无需启动 Codex。跟到第二次 DeepSeek 请求，就能看到两份结果由谁回填。

```mermaid
flowchart LR
    F["framework.main"] --> L["应用 run_loop"]
    D["demo.main"] --> C["自封装 client.ask"] --> L
    S["sdk.main"] --> R["v0 Python Runner"]
    L -->|get_response| M["DeepSeek Chat Completions"]
    R --> M
    L -->|应用按 call_id 配对| T["Python get_order"]
    R -->|Runner 配对| T
```

对照 [v1 Alpha](../../sdks/openai-agents-sdk-v1/)，同名的 `openai-agents` 包提供了新入口 `openai_agents.Agent.run()`，其循环在应用进程内交给 Rust Codex Core。这里保留 v0 的 `agents` 包和三种用法，方便逐行比较。请分别同步两个项目的依赖。

[Codex SDK](../../sdks/codex-sdk/) 通过 JSON-RPC 驱动开源的 Codex 子进程，[Claude Agent SDK](../../sdks/claude-sdk/) 通过逐行 JSON 驱动闭源的 Claude Code 核心。两者的 Python 封装层都可以读到源码，详见[开源范围和源码入口](../../docs/source-code.md)。

## 用同一个问题对照三种写法

需要 [uv](https://docs.astral.sh/uv/)，本项目固定使用 Python 3.12。先从仓库根目录进入子项目。执行下面的命令不需要 API Key。

```bash
cd frameworks/openai-agents-sdk
uv sync --locked

uv run --locked python -m framework.main --check
uv run --locked python -m sdk.main --check
uv run --locked python -m demo.main --check
```

| 想了解什么 | 入口 | 建议打断点的位置 |
| --- | --- | --- |
| 如何自己写 Agent Loop | [framework/main.py](./framework/main.py) | [framework/loop.py](./framework/loop.py) 的 `model.get_response` 和 `history.append` |
| Runner 帮我做了什么 | [sdk/main.py](./sdk/main.py) | [sdk/agent.py](./sdk/agent.py) 的 `Runner.run` |
| 怎么给业务方一个问答接口 | [demo/main.py](./demo/main.py) | [custom_sdk/client.py](./custom_sdk/client.py) 的 `ask`，沿着调用进入 `run_loop` |

原来的 `uv run --locked python main.py` 仍然走内置 Runner。用 IDE 调试新入口时，工作目录选 `frameworks/openai-agents-sdk`，解释器选该目录的 `.venv/bin/python`，按模块名启动，例如 `framework.main`，程序参数填 `--check`。

### 手写循环如何处理两次同名调用

两个循环共用 [模型和工具](./framework/components.py)。`@function_tool` 根据签名生成参数定义，`get_order` 调用[共享查询函数](../../shared/orders.py) 并返回 JSON 文本。模型的第一条回复可以要求同时查询 DEMO-1001 和 DEMO-1002。

1. 在 [手写循环](./framework/loop.py) 中看 `response.output`。只要还有 `function_call`，即使同一条回复里有文字，也要先处理工具。
2. `response.to_input_items()` 保留模型的调用记录。应用逐个检查工具名和调用 ID，再通过 `tool.on_invoke_tool` 执行本地函数。
3. `ItemHelpers.tool_call_output_item` 把结果和对应的调用 ID 放在一起。再次调用模型时，`OpenAIChatCompletionsModel` 将 SDK 内部的这些消息转换为 Chat Completions 的 `assistant` 和 `tool` 消息。
4. 当回复只剩最终文本时返回。连续 6 轮没有得到回答就报错。这个示例只处理文本和一个只读函数工具。

对照 [内置循环](./sdk/agent.py)，应用只需声明 `Agent` 并调用 `Runner.run`。框架负责上面的调度过程。两种写法都关闭了额外的跟踪上传和 DeepSeek 思考模式。

### 业务方拿到什么

[业务 demo](./demo/main.py) 通过订单 SDK 发起独立问答。客户端在退出 `async with` 时关闭连接，连续调用 `ask` 时各自维护历史和工具记录。

```python
from custom_sdk import OrderAgentClient, OrderAgentConfig, OrderRequest

async def query(question: str):
    async with OrderAgentClient(OrderAgentConfig.from_env()) as client:
        result = await client.ask(OrderRequest(question=question))
        return result.answer, result.tool_calls
```

[OrderResult](./custom_sdk/models.py) 的 `answer` 是给用户的文本，`tool_calls` 保存订单号与真实的查询结果。业务代码可以直接读取 `lookup.result["totalAmountCents"]`。若订单不存在或格式不正确，先处理 `lookup.result["error"]`。若模型明确报告输出被截断，客户端会拒绝这份不完整的回答。

## 离线检查与实际提问

[`--check`](./checks.py) 在发送网络请求前模拟模型回复，保留三个入口各自的调用链。检查会核对下一轮的原始调用与结果、订单合计 **428 元**、未知订单和非法编号。另有[单元测试](./test_loop.py)覆盖模型轮数上限、截断回复、关闭后的客户端和连续提问之间的隔离。

```bash
uv run --locked python -m unittest discover -v
```

按[运行指南](../../docs/running.md#配置-deepseek)导出 DeepSeek 环境变量，去掉 `--check` 即可真实调用，按模型服务规则计费。默认问题和两笔虚构订单分别见[场景](../../shared/scenario.json)与[数据](../../shared/orders.json)。

```bash
uv run --locked python -m framework.main
uv run --locked python -m sdk.main "查询 DEMO-1001 的商品和状态"
uv run --locked python -m demo.main "查询 DEMO-9999"
```

进一步阅读 [Runner 的执行循环](https://openai.github.io/openai-agents-python/running_agents/#the-agent-loop)、[Function tools](https://openai.github.io/openai-agents-python/tools/) 和[模型适配器](https://openai.github.io/openai-agents-python/models/)。
