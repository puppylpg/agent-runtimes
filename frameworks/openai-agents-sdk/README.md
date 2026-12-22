# OpenAI Agents SDK：Python 订单助手

依赖名是 `openai-agents`，代码里用 `from agents import ...` 导入。示例用它的 `Agent`、`function_tool` 和 `Runner` 演示 Agent 的定义、工具调用与最终回答。工具执行和下一轮模型调用由 SDK 管理。

本项目与其他示例读取同一份 [`../../shared/orders.json`](../../shared/orders.json) 和 [`../../shared/scenario.json`](../../shared/scenario.json)：查询 DEMO-1001、DEMO-1002，说明商品、金额和状态，合计 **428 元**。订单均为虚构数据，金额存储单位为分。运行时保留仓库中的 `shared` 目录。

本例归入 [`frameworks/`](../README.md)：OpenAI Agents SDK 虽然名称包含 SDK，但提供 Agent 定义、工具注册和运行循环等框架能力，本例演示如何用它构建订单助手。以下 `cd` 命令从仓库根目录执行。

## 运行

需要 Python 3.11–3.14 和 [uv](https://docs.astral.sh/uv/)。本项目通过 `.python-version` 选择 Python 3.12，`uv.lock` 锁定依赖。

```bash
cd frameworks/openai-agents-sdk
uv sync --locked
```

在已导出 `DEEPSEEK_API_KEY`、`DEEPSEEK_MODEL`、`DEEPSEEK_BASE_URL` 的 zsh 终端中运行以下命令。配置和其他项目共用，详见[根 README](../../README.md)。

```bash
# 默认场景
uv run --locked python main.py

# 自定义问题
uv run --locked python main.py "查询 DEMO-1001 的商品和状态"

# 工具返回订单不存在，由 Agent 向用户说明
uv run --locked python main.py "查询 DEMO-9999"
```

[共享配置](../../shared/deepseek_config.py) 默认使用 `deepseek-flash` 和 `https://api.deepseek.com`。本例用 `OpenAIChatCompletionsModel` 连接 DeepSeek，在 `ModelSettings.extra_body` 里关闭思考模式，避免工具调用后需要额外回传 `reasoning_content`。真实请求由 DeepSeek 计费。

## 看代码

- [`shared/orders.py`](../../shared/orders.py) 实现校验和订单查询，返回 Python 字典。所有 Python 示例都用这一份业务规则。
- [`agent.py`](./agent.py) 用 `@function_tool` 注册工具，把共享函数的结果序列化为 JSON。再用 `Agent(...)` 绑定提示词、模型和工具，由 `Runner.run(..., max_turns=6)` 执行完整的 Agent 循环。
- [`main.py`](./main.py)：读取配置和问题，调用 Agent，展示工具调用、工具结果与最终回答；失败以非零状态码退出。

CLI 会在工具执行时打印日志，最终回答完成后统一展示，未实现逐 token 输出。每次命令都是独立调用，不续接历史会话。最多 6 轮模型调用不等于费用上限。

输出结构示意（具体回答由模型生成）：

```text
[调用工具] get_order {"orderId": "DEMO-1001"}
[工具结果] {"isDemo": true, ...}
[调用工具] get_order {"orderId": "DEMO-1002"}
[工具结果] {"isDemo": true, ...}

[最终回答]
DEMO-1001：机械键盘，299 元，待发货。
DEMO-1002：无线鼠标，129 元，已发货。
两笔演示订单合计 428 元。
```

## 无 Key 检查

```bash
uv run --locked python main.py --help
uv run --locked python main.py --check
uv run --locked python -m compileall -q main.py agent.py
```

`--check` 直接执行 SDK 包装后的本地工具，验证两笔订单、合计金额、未知订单和非法格式，不读取 `.env`、不调用模型。检查通过不能证明 API Key、网络或真实模型调用可用。

## 官方资料

- [Agents SDK Quickstart](https://openai.github.io/openai-agents-python/quickstart/)
- [Function tools](https://openai.github.io/openai-agents-python/tools/)
- [模型和兼容服务](https://openai.github.io/openai-agents-python/models/)
- [Tracing 配置](https://openai.github.io/openai-agents-python/config/)
- [DeepSeek Chat Completions](https://api-docs.deepseek.com/zh-cn/)
