# DeepSeek 的三种模型协议

[这些订单助手](../README.md)用的是同一个模型服务。DeepSeek 怎样要求查单，程序又怎样把查询结果交给它，取决于双方使用的模型协议。[MCP](./tools.md#为什么有的示例要用-mcp) 管的是另一段通信，即运行时怎样找到并调用订单工具。

## 请求发到哪里

下面列出[默认配置](./running.md#配置-deepseek)下相对于 `https://api.deepseek.com` 的请求路径。

| 协议 | 示例 | 官方请求路径 |
| --- | --- | --- |
| [OpenAI Chat Completions](https://api-docs.deepseek.com/zh-cn/guides/tool_calls/) | OpenAI Agents SDK v0、Google ADK、Eino、AgentScope、Pi 的四种接法 | `/chat/completions` |
| [Anthropic Messages](https://api-docs.deepseek.com/zh-cn/guides/anthropic_api/) | Claude Agent SDK、DeepSeek Harness SDK | `/anthropic/v1/messages` |
| [OpenAI Responses](https://api-docs.deepseek.com/zh-cn/guides/responses_api/) | Codex SDK、OpenAI Agents SDK v1 Alpha | `/responses` |

Claude Code 和 DeepSeek Harness 的客户端都会在基址后追加 `/v1/messages`，因此示例先把 `https://api.deepseek.com/anthropic` 传给它们。

如果使用自建网关，网关需要支持相应协议。Chat Completions 和 Responses 保留网关前缀，Messages 将末尾的 `/v1` 换为 `/anthropic`，或在根地址后追加 `/anthropic`。只支持 Chat Completions 的网关无法覆盖全部示例。配置逻辑见 [Python 公共配置](../shared/deepseek_config.py)、[Go 配置](../shared/eino/deepseek/config.go)和 [TypeScript 配置](../shared/pi/deepseek.mts)。

## 用一笔订单对比三种协议

以默认任务的第一笔订单为例。用户问“查一下 DEMO-1001 的金额和状态”。模型请求调用 `get_order`，运行时执行工具，查到金额为 `29900` 分、状态为“待发货”。模型收到结果后，才能回答“订单 DEMO-1001 的金额为 299 元，待发货”。

| 对比项 | OpenAI Chat Completions | Anthropic Messages | OpenAI Responses |
| --- | --- | --- | --- |
| 请求怎样组织 | `messages` 中按角色排列消息 | `messages` 中的每条消息可包含多个内容块 | `input` 可包含消息、工具调用、工具结果等独立项 |
| 系统指令的常见写法 | `role: "system"` 消息 | 顶层 `system` | 顶层 `instructions` |
| 模型在哪里请求调用工具 | `assistant` 消息的 `tool_calls` 数组 | `assistant` 消息中的 `tool_use` 块 | `output` 中的 `function_call` 项 |
| 工具参数 | `function.arguments`，JSON 字符串 | `input`，JSON 对象 | `arguments`，JSON 字符串 |
| 运行时怎样回传结果 | `role: "tool"` 消息 | `user` 消息中的 `tool_result` 块 | 下一次 `input` 中的 `function_call_output` 项 |

以下是三种协议在**工具执行完毕后，下一次请求里新增的片段**。每段都先保留模型发出的调用，再追加运行时生成的结果。为方便对照，工具名统一简写为 `get_order`，调用 ID 统一写作 `call_1`，省略了原始问题、工具定义、推理信息和部分订单字段。

### OpenAI Chat Completions 用两条不同角色的消息

模型在 `assistant` 消息的 `tool_calls` 里给出函数和参数。运行时追加一条 `tool` 消息，用 `tool_call_id` 指向这次调用的 `id`。

```json
{
  "messages": [
    {
      "role": "assistant",
      "tool_calls": [{
        "id": "call_1",
        "type": "function",
        "function": {"name": "get_order", "arguments": "{\"orderId\":\"DEMO-1001\"}"}
      }]
    },
    {
      "role": "tool",
      "tool_call_id": "call_1",
      "content": "{\"orderId\":\"DEMO-1001\",\"totalAmountCents\":29900,\"status\":\"待发货\"}"
    }
  ]
}
```

### Anthropic Messages 在消息里放入不同类型的内容块

模型用 `tool_use` 块发起调用，参数直接写成对象。运行时把 `tool_result` 块放入紧接着的 `user` 消息，按 `tool_use_id` 对应到原调用。这里的 `user` 表示客户端回传的数据，用户无需手动输入查询结果。

```json
{
  "messages": [
    {
      "role": "assistant",
      "content": [{
        "type": "tool_use",
        "id": "call_1",
        "name": "get_order",
        "input": {"orderId": "DEMO-1001"}
      }]
    },
    {
      "role": "user",
      "content": [{
        "type": "tool_result",
        "tool_use_id": "call_1",
        "content": "{\"orderId\":\"DEMO-1001\",\"totalAmountCents\":29900,\"status\":\"待发货\"}"
      }]
    }
  ]
}
```

### OpenAI Responses 把调用和结果表示为独立的项

模型在上一轮的 `output` 中返回 `function_call`。运行时将它和新生成的 `function_call_output` 一起放入下一轮的 `input`，两项通过相同的 `call_id` 配对。

```json
{
  "input": [
    {
      "type": "function_call",
      "call_id": "call_1",
      "name": "get_order",
      "arguments": "{\"orderId\":\"DEMO-1001\"}"
    },
    {
      "type": "function_call_output",
      "call_id": "call_1",
      "output": "{\"orderId\":\"DEMO-1001\",\"totalAmountCents\":29900,\"status\":\"待发货\"}"
    }
  ]
}
```

回到两笔订单的默认任务。假如模型一次发出两个 `get_order` 调用，第二次调用的 ID 是 `call_2`，Chat Completions 会追加两条 `tool` 消息，Messages 会在同一条 `user` 消息中放两个 `tool_result` 块，Responses 会追加两个 `function_call_output` 项。两次调用的工具名相同，靠调用 ID 就能区分各自的返回值。模型拿到两笔金额后，按 `(29900 + 12900) / 100` 算出 **428 元**。

## 各示例为什么选用这些协议

五个框架的手写循环、自封装 SDK 和[原生 SDK](../sdks/README.md#把框架当-sdk-用)使用相同的模型适配器。换掉负责推进循环的代码，发给 DeepSeek 的协议仍然一样。其余六个项目沿用各自运行时的模型接口。

| 示例 | 模型协议 | 选择原因与代码 |
| --- | --- | --- |
| [OpenAI Agents SDK v0](../frameworks/openai-agents-sdk/README.md) 和 [Runner](../sdks/openai-agents-sdk-v0/) | Chat Completions | [OpenAIChatCompletionsModel](../shared/openai_agents_v0/components.py) 将 SDK 内部消息转换为 DeepSeek 兼容的请求。 |
| [Google ADK](../frameworks/google-adk/README.md) 和 [Runner](../sdks/google-adk/) | Chat Completions | [OpenAILlm](../frameworks/google-adk/framework/loop.py) 转换 ADK 的消息和工具定义，[客户端](../shared/google_adk/model.py) 补充 DeepSeek 参数。 |
| [Eino](../frameworks/eino/README.md) 和 [Eino ADK](../sdks/eino/) | Chat Completions | [openai.NewChatModel](../shared/eino/deepseek/model.go) 把 DeepSeek 的兼容接口接到 Eino 的聊天模型接口上。 |
| [AgentScope 2.x](../frameworks/agentscope/README.md) 和 [Agent.reply](../sdks/agentscope/) | Chat Completions | [DeepSeekChatModel](../shared/agentscope/components.py) 转换消息并处理 DeepSeek 的思考模式参数。 |
| [Pi Framework](../frameworks/pi/framework/loop.ts) 和 [Pi Agent Core](../sdks/pi-agent-core/agent.ts) | Chat Completions | 两个项目都注册 `deepseekProvider()`，用[同一段代码](../shared/pi/components.mts)配置模型和网关。 |
| [Pi 内嵌 Runtime](../sdks/pi-embed-runtime/agent.ts) | Chat Completions | 在 `ModelRuntime` 中选择 DeepSeek 模型，交给 `AgentSession` 使用。本地函数的结果由 Agent Core 回填。 |
| [Pi RPC](../sdks/pi-rpc/README.md) | Chat Completions | [模型配置](../sdks/pi-rpc/agent.py)指定 `openai-completions`。Pi 把 MCP 结果转成带 `tool_call_id` 的 `tool` 消息，发出下一次请求。 |
| [Claude Agent SDK](../sdks/claude-sdk/README.md) | Messages | Claude Code 按 Messages 格式收发请求。示例设置子进程的 [`ANTHROPIC_BASE_URL`](../sdks/claude-sdk/agent.py#L26)，接入 [DeepSeek 的 Claude Code 兼容端点](https://api-docs.deepseek.com/zh-cn/quick_start/agent_integrations/claude_code/)。 |
| [DeepSeek Harness SDK](../sdks/deepseek-harness-sdk/README.md) | Messages | Python SDK 启动 `dsh` 并选择 [`deepseek-official`](../sdks/deepseek-harness-sdk/agent.py#L84)。这个适配器只实现了 Messages，原因见下节。 |
| [OpenAI Agents SDK v1 Alpha](../sdks/openai-agents-sdk-v1/README.md) | Responses | [ResponsesProvider](../sdks/openai-agents-sdk-v1/agent.py) 指向 DeepSeek。内嵌的 Codex Core 按调用 ID 回填函数结果。 |
| [Codex SDK](../sdks/codex-sdk/README.md) | Responses | Codex 按 Responses 事件流处理模型输出和工具调用。示例为 DeepSeek 配置 [`wire_api="responses"`](../sdks/codex-sdk/agent.py#L56)，让 app-server 直接使用该接口。 |

五个框架及其原生 SDK、内嵌 Pi 和 Pi RPC 都使用 DeepSeek 的[非思考模式](https://api-docs.deepseek.com/zh-cn/guides/thinking_mode/)，多轮工具调用时无需额外回传 `reasoning_content`。其余示例由各自的运行时处理这些细节。

### 为什么 DeepSeek Harness 的官方适配器只用 Messages

本仓库[锁定的版本](../sdks/deepseek-harness-sdk/pyproject.toml)是 `0.3.0rc2`。DeepSeek 团队曾在官方适配器中支持 Chat Completions，后来[移除了这套实现](https://github.com/deepseek-ai/deepseek-harness/commit/99e22ebbeb1e24139abdd01812651b4cfb26785f)。团队的[设计记录](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.3.0-rc.2/.agents/notes/archived/simplification/2026-09-19-deepseek-messages-only.zh.md?plain=1#L8-L26)解释了两方面的取舍。

- **多轮执行需要保留上下文。** 模型发出 `get_order` 调用后，Harness 要把这次调用和对应的订单结果一起交回模型。开启思考模式时，还可能需要保留思考内容和签名。Messages 用不同类型的内容块表示这些信息，方便[下一轮按原结构回传](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.3.0-rc.2/.agents/notes/archived/feature/2026-09-07-deepseek-messages-adapter.zh.md?plain=1#L8-L18)。它也能满足 Harness 上传图片、在对话中途更新系统指令等需求。
- **维护第二套协议的收益有限。** 官方适配器所需的能力已经齐备。保留 Chat Completions 还要分别维护请求编码、流式响应解析、文件处理、配置和测试。团队因此选择只维护一套实现。

这个决定只约束 `deepseek-official`。如果要让 Harness 接入只支持 Chat Completions 的网关，可以在自定义组合中挂载 [`llm-pi-ai` 适配器](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.3.0-rc.2/packages/llm/llm-pi-ai/README.zh.md?plain=1#L63-L72)，选择 `openai-completions`。只改官方适配器的 Base URL，发出的请求仍是 Messages 格式。
