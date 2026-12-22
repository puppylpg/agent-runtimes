# AgentScope：直接构建 Agent，以及封装自己的 SDK

AgentScope 是 Agent 开发框架，也提供嵌入应用的 SDK。本目录使用官方 Python 包 **`agentscope==2.0.12`**，用同一份订单工具展示两种用法：

| 入口 | 学习内容 | 业务代码接触的接口 |
| --- | --- | --- |
| `main.py` | 直接组装和调用框架 Agent | `Agent`、`UserMsg`、`reply()` 和框架结束状态 |
| `sdk_demo.py` | 把框架作为底座，封装自己的订单 Agent SDK | `OrderAgentConfig`、`OrderAgentClient`、`OrderRequest`、`OrderResult` |

两个入口都使用 [订单数据](../../shared/orders.json) 和 [场景配置](../../shared/scenario.json)，查询 DEMO-1001（机械键盘，299 元）、DEMO-1002（无线鼠标，129 元），说明状态并计算合计 **428 元**。这些订单均为虚构数据，金额存储单位为分。

## 运行两种示例

需要 Python 3.11–3.14 和 [uv](https://docs.astral.sh/uv/)。`.python-version` 选择 Python 3.12，`uv.lock` 锁定依赖。`uv sync` 会同时安装仓库中的本地共享包，请保留仓库目录结构。

```bash
# 从仓库根目录进入
cd frameworks/agentscope
uv sync --locked
```

从已导出 DeepSeek 变量的终端运行以下任一入口。

```bash
# 直接使用 AgentScope
uv run --locked python main.py
uv run --locked python main.py "查询 DEMO-1001 的商品和状态"

# 业务消费者调用自己封装的 SDK
uv run --locked python sdk_demo.py
uv run --locked python sdk_demo.py "查询 DEMO-9999"
```

| 配置 | 含义 |
| --- | --- |
| `DEEPSEEK_API_KEY` | 真实调用必填 |
| `DEEPSEEK_BASE_URL` | Chat Completions 服务根地址，默认 `https://api.deepseek.com` |
| `DEEPSEEK_MODEL` | 模型 ID，默认 `deepseek-flash` |

两个入口都通过 `OrderAgentConfig.from_env()` 使用[共享配置](../../shared/deepseek_config.py)。AgentScope 原生的 `DeepSeekCredential` 和 `DeepSeekChatModel` 负责鉴权和模型调用，示例设置 `thinking_enable=False`，真实请求由 DeepSeek 计费。

## 直接使用框架

[`agent.py`](./agent.py) 组装官方 `Agent`、`ReActConfig`、权限和工具。下面节选一次问答的主要步骤。

```python
agent = Agent(
    name="order_assistant",
    system_prompt=load_scenario(config.shared_dir)["systemPrompt"],
    model=model,
    toolkit=build_toolkit(print_tool_event, shared_dir=config.shared_dir),
    state=AgentState(permission_context=PermissionContext(mode=PermissionMode.DONT_ASK)),
    react_config=ReActConfig(max_iters=config.max_iters),
)
result = await agent.reply(UserMsg(name="user", content=prompt))
```

调用方负责模型连接、超时、框架结果与最终文本的转换。可以沿着 `build_toolkit` 追踪一次查询。

1. [`order_sdk/_tools.py`](./order_sdk/_tools.py) 读取订单表，用闭包保存订单和回调。AgentScope 的 `FunctionTool` 从函数签名提取参数，模型只需提供 `orderId`。
2. [`shared/orders.py`](../../shared/orders.py) 的 `lookup_order` 负责校验订单号、查找订单和生成错误码。所有 Python 示例都复用这段业务逻辑。
3. 适配器把结果序列化成 JSON 文本交回 AgentScope，同时通过 `ToolEvent` 把字典副本发给调用方。两个入口共用 [`display.py`](./display.py) 打印事件，SDK 还会收集已完成的查询。

## 用框架封装自己的 SDK

[`order_sdk/`](./order_sdk/) 是本仓库中的业务 SDK 源码示例，没有发布到 PyPI。它承担具体职责：

- `models.py` 定义配置、问题请求、答案与工具记录结果、工具事件和错误契约；配置不在 repr 中显示 Key。
- `_tools.py` 把共享查询封装成 `FunctionTool`，注册到 `Toolkit` 并发送工具事件。
- `_runtime.py` 选择模型适配器，绑定系统指令和只读工具，设置权限及迭代限制，处理超时与框架结束状态，过滤内部 thinking 与中间文本。
- `client.py` 管理模型 HTTP 客户端的创建和关闭；每次 `ask()` 创建独立 Agent，避免不同请求串用对话状态，将结果转换成业务类型。

业务消费者 [`sdk_demo.py`](./sdk_demo.py) 不导入 `agentscope` 或内部模块：

```python
from order_sdk import OrderAgentClient, OrderAgentConfig, OrderRequest

config = OrderAgentConfig.from_env()  # 使用启动进程继承的 DeepSeek 环境变量
async with OrderAgentClient(config) as client:
    result = await client.ask(OrderRequest(question="查询两笔演示订单并计算合计"))
    print(result.answer)
    print(result.model, result.is_demo, result.tool_calls)
```

`ask()` 返回 `OrderResult`，包含 `answer`、`model`、`is_demo` 和已完成的工具调用记录 `tool_calls`。工具的业务错误（未知订单、非法格式）作为工具结果交给 Agent 继续回答；模型或执行失败则抛出 `OrderAgentError`，业务可读取 `code`：`setup`、`execution`、`incomplete`、`empty_answer`、`timeout`、`lifecycle`。非法配置或空问题抛出 `ValueError`。

SDK 默认不打印工具日志；宿主可传 `on_tool_event` 回调展示调用过程，示例消费者已经这样做。用 `async with` 管理资源，成功、失败和超时后都会关闭 HTTP 客户端；也提供幂等 `aclose()`。关闭后不能再次调用，同一个已打开客户端可顺序处理多个独立请求。

`OrderAgentConfig` 还支持 `max_iters`、`request_timeout`、`run_timeout` 和 `shared_dir`。两个入口默认读取共享包中的 JSON 文件，不依赖当前工作目录。传入自定义的 `shared_dir` 后，场景指令和工具查询会改用该目录下的 `scenario.json` 和 `orders.json`。将 `order_sdk` 用于其他项目时也需要安装共享包。

## 运行边界

两种入口只注册 `get_order`，使用只读工具和 `DONT_ASK` 权限模式，不启用 workspace、外部 MCP 或 tracing middleware。`Agent.reply()` 管理模型 → 工具 → 模型的循环，没有手写 Agent 调度循环。

默认 `max_iters=6`、单次 HTTP 超时 60 秒、每次 Agent 调用超时 180 秒。AgentScope 达到迭代上限后可能额外调用一次无工具总结，因此迭代数不是 HTTP 请求数或费用上限。仅 `completed` 状态且包含最终文本时返回成功；达到上限、中断、错误和空回答都视为失败。不展示 `ThinkingBlock`，最终文本只提取最后一次工具执行之后的内容。

## 无 Key 检查

```bash
uv run --locked python main.py --help
uv run --locked python main.py --check
uv run --locked python sdk_demo.py --help
uv run --locked python sdk_demo.py --check
uv run --locked python -m compileall -q main.py agent.py display.py sdk_demo.py checks.py order_sdk
```

`main.py --check` 经实际 `Toolkit.call_tool()` 验证工具注册、两笔订单、428 元合计、未知订单和非法格式。

`sdk_demo.py --check` 用内存 `httpx.MockTransport` 提供模型响应，驱动真实 AgentScope 的模型适配器与工具循环，并穿过实际业务消费者和 SDK。检查配置传递、结果契约、请求间状态隔离、客户端关闭、迭代上限、超时及结果过滤。迭代上限用例会产生一条预期的框架 WARNING。两个检查均不读取 `.env`、不使用真实 Key、不连接模型服务；它们不能替代真实账号和模型的联通验证。

## 官方资料

AgentScope 2.x 与 1.x 有破坏性 API 变更，本例使用 2.0.12 的 `Agent`、`FunctionTool` 和 `Toolkit`，不混用旧教程的 `ReActAgent(sys_prompt=...)` 或 `register_tool_function()`。

- [AgentScope Python](https://github.com/agentscope-ai/agentscope)
- [2.0.12 Quickstart](https://docs.agentscope.io/en/versions/2.0.12/quickstart)
- [配置 Agent](https://docs.agentscope.io/en/versions/2.0.12/building-blocks/agent/configure-agent)
- [Python 工具](https://docs.agentscope.io/en/versions/2.0.12/building-blocks/tool/python-tool)
- [运行与结束原因](https://docs.agentscope.io/en/versions/2.0.12/building-blocks/agent/run-agent)

生态也有 [Java 实现](https://github.com/agentscope-ai/agentscope-java)和 [Go 实现](https://github.com/agentscope-ai/agentscope-go)；不同语言项目的版本和能力不应视为完全相同。
