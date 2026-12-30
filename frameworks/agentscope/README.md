# AgentScope 的三种用法

同样查询 DEMO-1001 和 DEMO-1002，谁负责把工具结果送回模型、决定何时结束？这个例子用 **AgentScope 2.0.12** 展示两套执行循环，再把手写的那套封装成订单 SDK，供业务程序调用。

| 目录 | 从哪里读 | 这一层负责什么 |
| --- | --- | --- |
| [`framework/`](./framework/) | [`run_loop()`](./framework/loop.py) | 把 AgentScope 当框架用，自己组装模型、消息和工具，控制每一轮的执行 |
| [`sdk/`](./sdk/) | [`run_with_sdk()`](./sdk/agent.py) | 把 AgentScope 当 SDK 用，直接调用 `Agent.reply()`，由框架执行内置循环 |
| [`custom_sdk/`](./custom_sdk/) | [`OrderAgentClient.ask()`](./custom_sdk/client.py) | 把 `run_loop()` 封装成自己的订单 SDK，管理连接、超时、请求隔离、错误和结果 |
| [`demo/`](./demo/) | [`answer_order_question()`](./demo/main.py) | 业务代码只使用订单 SDK 的公开接口，提交问题并展示结果 |

`custom_sdk/` 是本地可复用模块，没有独立的命令行入口，也没有发布到 PyPI。要观察 SDK 怎样工作，从 `demo/` 启动即可。

## 先离线跑一遍

从仓库根目录进入子项目，三个入口共用一个 uv 环境。[uv](https://docs.astral.sh/uv/) 按 `.python-version` 选择 Python 3.12，按 `uv.lock` 安装依赖，包括仓库根目录的本地共享包。

```bash
cd frameworks/agentscope
uv sync --locked

uv run --locked python -m framework.main --check
uv run --locked python -m sdk.main --check
uv run --locked python -m demo.main --check
```

三个入口都支持 `--help`。原来的 `python main.py` 和 `python sdk_demo.py` 分别转到 `sdk.main` 和 `demo.main`。用模块形式调试时，选这个子项目的 `.venv/bin/python`，工作目录设为 `frameworks/agentscope`，模块名填上面任意一个 `-m` 后面的名称。

[`checks.py`](./checks.py) 用内存中的 HTTP 模拟响应替代模型服务。模型适配器、工具注册、订单查询和结果回填都会实际执行。所有订单均为虚构数据，金额以分存储。模拟模型第一轮同时请求两笔订单，第二轮检查工具结果的 ID 和金额，确认 `29900 + 12900 = 42800` 分，再返回“合计 428 元”。

- `framework.main --check` 还检查最大调用轮数和输出截断。
- `sdk.main --check` 还检查未知订单、非法格式、异常结束状态和最终文本提取。
- `demo.main --check` 实际经过业务调用、SDK 和手写循环，验证独立请求、工具记录、超时、错误转换和客户端关闭。

这些检查无需真实密钥，也不能验证真实模型的可用性。

## 对照两套循环

**在 AgentScope 里，调用一次模型和调用一次 Agent 返回的内容不同。** 手写版拿到 `ToolCallBlock` 时还要查订单、构造 `ToolResultBlock`。内置版等 `Agent.reply()` 返回后，调用方要从同一条消息里找出最后一次工具交互之后的回答。

```mermaid
flowchart TB
    F["framework.main"] --> H["手写 run_loop()"]
    D["demo.main"] -->|OrderAgentClient.ask| H
    S["sdk.main"] --> A["内置 Agent.reply()"]
    H <-->|读写 history| M["DeepSeekChatModel"]
    A <-->|管理对话状态| M
    M <-->|Chat Completions| L["DeepSeek"]
    H <-->|按调用 ID 回填| T["Toolkit · get_order"]
    A <-->|自动调度| T
```

两套循环和订单工具都在 Python 进程里执行。[Claude](../../sdks/claude-sdk/) 和 [Codex](../../sdks/codex-sdk/) 的 Python 客户端启动子进程来跑循环，[OpenAI Agents SDK v1](../../sdks/openai-agents-sdk-v1/) 则通过 `Agent.run()` 调用进程内的 Rust Codex Core。详见[开源范围和源码入口](../../docs/source-code.md)。

两条路径共用 [`framework/components.py`](./framework/components.py) 里的 `DeepSeekChatModel` 和 `Toolkit`。`FunctionTool` 根据函数签名生成模型可用的参数说明，模型只需传 `orderId`。[共享查询函数](../../shared/orders.py) 负责校验订单号、读取[订单](../../shared/orders.json)和返回业务错误。

在 [`framework/loop.py`](./framework/loop.py) 中给 `reply = await model(...)` 打断点，运行 `framework.main --check`。第二次停住时检查 `history`，就能看到上一轮的工具调用和结果。

1. 将[系统指令](../../shared/scenario.json)、用户问题和工具定义交给模型。
2. 如果模型同时返回“查询订单中”和两个 `ToolCallBlock`，按顺序执行两次 `Toolkit.call_tool()`。每次只保留累积完成的 `ToolResponse`。
3. 让每个 `ToolResultBlock` 沿用原调用的 ID。把调用和结果放入同一条 `AssistantMsg`，由 DeepSeek 格式化器转换成一条 `assistant` 消息和两条 `tool` 消息，再交给模型。
4. 当模型没有请求工具时，提取最终文本。默认最多调用模型 6 轮。达到上限仍需工具或最后一轮没有可用回答时，程序会报错。

模型输出可能只生成了金额的前几位就达到长度上限。AgentScope 2.0.12 的 DeepSeek 适配器转换消息后会丢失原始 `finish_reason`。因此两条路径都在 HTTP 响应转换前检查 `length` 与 `content_filter`，遇到这两种结束原因就报错，避免展示不完整金额或执行不完整的工具调用。

在 [`sdk/agent.py`](./sdk/agent.py) 中，对应流程收在一次 `await agent.reply(...)` 里。调用方组装 `Agent`、`AgentState` 和 `ReActConfig(max_iters=6)`，并检查结束状态。只接受 `completed` 且最后一次工具交互后还有回答文本的消息。框架达到迭代上限后可能额外请求一次无工具总结，因此这里的 6 次迭代不能直接当作请求数上限。

手写循环直接调用 `Toolkit`，只允许执行只读的 `get_order`。内置循环通过 `DONT_ASK` 拒绝仍需人工确认的操作。两者都不启用工作区或外部 MCP。

## 业务方怎样调用 SDK

以下代码可放在异步函数里。调用方只需知道如何提问、如何读取答案。

```python
from custom_sdk import OrderAgentClient, OrderAgentConfig, OrderRequest

config = OrderAgentConfig.from_env()
async with OrderAgentClient(config) as client:
    result = await client.ask(OrderRequest(question="查询 DEMO-1001 和 DEMO-1002 的合计金额"))
    print(result.answer)
    print(result.model, result.is_demo, len(result.tool_calls))
```

[`custom_sdk/models.py`](./custom_sdk/models.py) 定义配置、请求、结果和错误类型。[`client.py`](./custom_sdk/client.py) 在 `async with` 中复用模型连接，每次 `ask()` 都创建独立的消息历史和工具记录。退出时自动关闭连接，手动调用 `aclose()` 也可重复执行。

- `on_tool_event` 可接收 `started` 和 `completed` 两种通知。SDK 默认不打印日志，[`demo/main.py`](./demo/main.py) 注册回调展示过程。`result.tool_calls` 只收集已完成的查询。
- `OrderAgentConfig` 可以调整 `max_iters`、`request_timeout`、`run_timeout` 和 `shared_dir`。默认单次 HTTP 请求超时 60 秒，整次问答超时 180 秒。自定义数据目录需要同时提供 `scenario.json` 与 `orders.json`。
- 非法配置或空问题抛出 `ValueError`。模型或执行异常可根据 `OrderAgentError.code` 区分 `setup`、`execution`、`incomplete`、`empty_answer`、`timeout` 和 `lifecycle`。订单不存在时，工具会把错误码交回模型，让模型回答用户。

## 真实模型调用

在启动进程的环境中设置 `DEEPSEEK_API_KEY`。可选的 `DEEPSEEK_MODEL` 和 `DEEPSEEK_BASE_URL` 默认分别为 `deepseek-flash` 和 `https://api.deepseek.com`，见[共享配置](../../shared/deepseek_config.py)。三个入口都用 Chat Completions，并关闭思考模式。以下命令会产生真实模型请求，按 DeepSeek 的服务规则计费。

```bash
uv run --locked python -m framework.main
uv run --locked python -m sdk.main "查询 DEMO-1001 的商品和状态"
uv run --locked python -m demo.main "查询 DEMO-9999"
```

## 官方资料

- [AgentScope Python](https://github.com/agentscope-ai/agentscope)
- [2.0.12 Quickstart](https://docs.agentscope.io/en/versions/2.0.12/quickstart)
- [配置 Agent](https://docs.agentscope.io/en/versions/2.0.12/building-blocks/agent/configure-agent)
- [Python 工具](https://docs.agentscope.io/en/versions/2.0.12/building-blocks/tool/python-tool)
- [运行与结束原因](https://docs.agentscope.io/en/versions/2.0.12/building-blocks/agent/run-agent)
