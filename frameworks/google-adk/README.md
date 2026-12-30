# Google ADK + DeepSeek 订单查询助手

用同一个问题对照三种写法。模型一次请求查询两笔订单后，谁执行工具、把结果交回模型并判断问答结束？在 `framework/` 里，我们把 ADK 当框架用，自己写循环。在 `sdk/` 里，我们把 ADK 当 SDK 用，把循环交给 `Runner`。在 `custom_sdk/` 里，我们把手写循环封装成自己的订单 SDK，供 `demo/` 调用。

三个入口共用[订单查询函数](../../shared/orders.py)、[提示词](../../shared/scenario.json)和[演示数据](../../shared/orders.json)。机械键盘 299 元，无线鼠标 129 元，合计 **428 元**。

## 先离线跑一遍

从仓库根目录进入子项目，用 [uv](https://docs.astral.sh/uv/) 安装 Python 3.12 环境及锁定依赖。以下三个入口共用这个环境。

```bash
cd frameworks/google-adk
uv sync --locked

uv run --locked python -m framework.main --check
uv run --locked python -m sdk.main --check
uv run --locked python -m demo.main --check
```

[离线检查](./checks.py)用 `httpx.MockTransport` 模拟模型服务，保留 ADK 的消息转换和真实本地工具调用。第一轮模型同时请求四笔查询，覆盖两个有效订单、未知订单和非法订单号。第二轮检查每笔结果是否回到了原调用 ID，再计算合计。`framework/` 和 `sdk/` 都会拒绝因长度限制而截断的回答。手写版还验证了重复 ID 和模型调用上限，业务 demo 验证了 SDK 的结果、异常和连接释放。全程无需 API Key。

## 对照四个目录

| 目录 | 从哪里读 | 谁负责执行 |
| --- | --- | --- |
| [framework/](./framework/) | [main.py](./framework/main.py) → [loop.py](./framework/loop.py) | 应用用 ADK 的模型、消息和工具自己写循环 |
| [sdk/](./sdk/) | [main.py](./sdk/main.py) → [agent.py](./sdk/agent.py) | ADK 的 `Runner` 推进循环，入口订阅事件 |
| [custom_sdk/](./custom_sdk/) | [client.py](./custom_sdk/client.py) 和 [models.py](./custom_sdk/models.py) | 订单 SDK 复用 `framework/` 的手写循环，管理连接、调用上限和结果转换 |
| [demo/](./demo/) | [main.py](./demo/main.py) | 业务应用通过 `OrderAgentClient.ask()` 提问、展示答案和查询记录 |

### 对照手写循环和内置 Runner

**两种写法里都能看到循环，循环处理的对象不同。** 手写版每轮调用一次模型，把查询结果追加到 `request.contents`。内置版的 `async for` 每次读一个事件。一次模型回复就可能产生多次工具调用，不能按事件数统计模型请求数。

```mermaid
flowchart TB
    F["framework.main"] --> H["手写 run_order_agent"]
    D["demo.main"] -->|OrderAgentClient.ask| H
    S["sdk.main"] -->|提交问题| R["Runner.run_async"]
    R -->|返回事件流| S
    H <-->|LlmRequest| M["OpenAILlm"]
    R <-->|Agent 管理消息| M
    M <-->|Chat Completions| L["DeepSeek"]
    H <-->|构造 FunctionResponse| T["FunctionTool · get_order"]
    R <-->|ADK 执行工具| T
```

ADK 的 `Runner` 在 Python 进程里产生事件，[Claude](../../sdks/claude-sdk/) 和 [Codex](../../sdks/codex-sdk/) 示例则从 SDK 启动的子进程接收事件。[OpenAI Agents SDK v1](../../sdks/openai-agents-sdk-v1/) 的 `Agent.run()` 在进程内调用 Rust Codex Core，详见[开源范围和源码入口](../../docs/source-code.md)。

在 [framework/loop.py](./framework/loop.py) 的 `run_order_agent` 里，可以按下面的顺序打断点。

1. `request.append_tools` 根据 `FunctionTool(get_order)` 生成工具说明，并把工具放进调度表。
2. `OpenAILlm.generate_content_async` 返回模型回复。有工具请求时先保留整条回复，即使其中有“正在查询”这样的文字，也要继续执行。
3. `tool.run_async` 逐个执行查询。模型可能两次调用同一个 `get_order`，每个 `FunctionResponse` 必须带回相应的调用 ID。
4. 把工具结果追加到 `request.contents` 后再次请求模型。没有更多工具请求时，取最终文本返回。

对照 [sdk/agent.py](./sdk/agent.py) 的 `runner.run_async`。这里把模型、工具和角色指令交给 `Agent`，再由 `Runner` 管理内存会话、执行工具和推进下一轮。[事件消费代码](./sdk/main.py)只打印调用和结果，再通过 `is_final_response()` 提取答案。

### 封装成订单 SDK

业务方只需要使用 [custom_sdk](./custom_sdk/__init__.py) 的公开接口。以下函数可放在异步应用里使用。

```python
from custom_sdk import OrderAgentClient, OrderAgentConfig, OrderRequest


async def query(question: str) -> str:
    async with OrderAgentClient(OrderAgentConfig.from_env()) as client:
        result = await client.ask(OrderRequest(question=question))
        return result.answer
```

同一个 `async with` 内可以多次提问，复用模型连接。每个 `ask` 开启独立的问答，`result.tool_calls` 只包含本次查询记录。调用达到上限仍无答案时，业务方可以通过 `OrderAgentError.code == "limit"` 识别。该 SDK 是本地 Python 包，尚未独立发布。

## 连接真实模型

[共享配置](../../shared/deepseek_config.py)读取启动进程继承的环境变量。真实调用需要 `DEEPSEEK_API_KEY`，可选的 `DEEPSEEK_MODEL` 默认为 `deepseek-flash`，`DEEPSEEK_BASE_URL` 默认为 `https://api.deepseek.com`。程序不会自行加载 `.env`。在已导出这些变量的终端里执行以下命令，真实调用按模型服务的规则计费。

```bash
uv run --locked python -m framework.main
uv run --locked python -m sdk.main "查询 DEMO-1001 的商品、金额和状态"
uv run --locked python -m demo.main "帮我查询 DEMO-9999"
```

三个入口都可省略问题或传入自定义问题。用 IDE 调试时，工作目录设为 `frameworks/google-adk`，解释器选该目录下的 `.venv/bin/python`，按模块名 `framework.main`、`sdk.main` 或 `demo.main` 启动。原有的 [main.py](./main.py) 仍会启动 `sdk.main`。

三种方式都通过 ADK 2.15.1 的 [OpenAILlm](https://github.com/google/adk-python/blob/v2.15.1/src/google/adk/integrations/openai/_openai_llm.py) 使用 Chat Completions，默认最多调用模型 6 次，单次 HTTP 请求超时为 60 秒。由于这个版本的适配器没有直接开放 `extra_body` 参数，[DeepSeekClient](./framework/model.py) 在发送请求前关闭思考模式，多轮请求无需额外回传 `reasoning_content`。详见 [DeepSeek 工具调用说明](https://api-docs.deepseek.com/zh-cn/guides/tool_calls/)。
