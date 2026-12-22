# Google ADK + DeepSeek 订单查询助手

这个示例用 Google ADK 的 `Agent` 定义角色、`FunctionTool` 注册订单工具、`Runner` 管理工具调用循环。模型通过 ADK 自带的 `OpenAILlm` 连接到 DeepSeek 的 Chat Completions 接口。

默认问题、系统提示词和订单数据来自共享的 [scenario.json](../../shared/scenario.json) 和 [orders.json](../../shared/orders.json)。两笔演示订单分别是机械键盘 299 元、无线鼠标 129 元，合计 **428 元**。

## 先运行离线检查

从仓库根目录执行以下命令。项目通过 [uv](https://docs.astral.sh/uv/) 选择 Python 3.12 并安装锁定的依赖。

```bash
cd frameworks/google-adk
uv sync --locked
uv run --locked python main.py --check
```

[checks.py](./checks.py) 用 `httpx.MockTransport` 在进程内模拟两轮模型响应，实际运行 ADK 和订单工具。它用虚构配置验证请求地址、模型名、鉴权和工具声明，再检查两笔订单、未知订单、非法订单号及最终合计。无需 API Key，也不会联网请求模型。

## 用 zsh 中的 DeepSeek 配置运行

程序通过 [共享配置](../../shared/deepseek_config.py) 读取启动进程继承的环境变量。如果已经在 `~/.zshrc` 中用 `export` 设置了这三个变量，打开新的 zsh 终端即可运行。项目不加载本地 `.env`。

| 环境变量 | 用途 |
| --- | --- |
| `DEEPSEEK_API_KEY` | 真实调用必填 |
| `DEEPSEEK_MODEL` | 模型名称，默认 `deepseek-flash` |
| `DEEPSEEK_BASE_URL` | OpenAI 兼容 API 根地址，默认 `https://api.deepseek.com`。客户端会追加 `/chat/completions` |

在本目录执行以下命令，真实调用按所选模型服务的规则计费。

```bash
uv run --locked python main.py
uv run --locked python main.py "查询 DEMO-1001 的商品、金额和状态"
uv run --locked python main.py "帮我查询 DEMO-9999"
```

## 代码入口

[main.py](./main.py) 创建指向 DeepSeek 的客户端，传给 [agent.py](./agent.py) 中的 ADK 模型适配器。

```python
from shared.orders import SCENARIO, get_order

agent = Agent(
    name="order_assistant",
    model=OpenAILlm(model=model, client=client),
    instruction=SCENARIO["systemPrompt"],
    tools=[FunctionTool(get_order)],
)
```

`FunctionTool` 从 [共享函数 get_order](../../shared/orders.py) 的函数签名和文档生成工具定义。DeepSeek 返回工具调用请求后，ADK 执行本地查询，再把工具结果交给模型生成中文回答。终端显示工具调用、结果和最终回答。每次运行建立独立的内存会话，最多调用模型 6 次，单次 HTTP 请求超时为 60 秒。

本项目锁定的 ADK 2.15.1 提供 [OpenAILlm](https://github.com/google/adk-python/blob/v2.15.1/src/google/adk/integrations/openai/_openai_llm.py)，可通过 `google-adk[openai]` 安装。该版本的适配器没有开放传递 `extra_body` 的参数，因此 [DeepSeekClient](./agent.py) 在发送 Chat Completions 请求时设置 `thinking={"type": "disabled"}`。这样多轮工具请求无需额外回传 `reasoning_content`。详见 [DeepSeek 工具调用说明](https://api-docs.deepseek.com/zh-cn/guides/tool_calls/)。
