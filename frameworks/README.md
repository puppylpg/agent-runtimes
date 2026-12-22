# 用框架构建 Agent 与自有 SDK

本目录存放用于构建 Agent 的开发框架：Eino、AgentScope、OpenAI Agents SDK 和 Google ADK。它们提供应用侧的模型、工具、Agent 和执行编排等构建能力，开发者可以直接构建 Agent / Harness，也可以将这些实现封装成自己的 Agent SDK。

OpenAI Agents SDK 和 Google ADK 按这一定位归入框架目录。SDK 或 ADK 的产品名称不决定分类；这里关注的是它们提供了哪些构建能力、开发者如何组织 Agent 的运行逻辑。Claude / Codex 这类接入已封装 Agent 运行能力的示例位于 [`sdks/`](../sdks/README.md)，完整分类依据见[根 README](../README.md)。

| 框架 | 直接构建入口 | 自有 SDK | 业务调用示例 |
| --- | --- | --- | --- |
| [OpenAI Agents SDK（Python）](./openai-agents-sdk/README.md) | `openai-agents-sdk/main.py` | 本例仅演示直接构建 | — |
| [Google ADK（Python）](./google-adk/README.md) | `google-adk/main.py` | 本例仅演示直接构建 | — |
| [Eino（Go）](./eino/README.md) | `eino/main.go` | `eino/ordersdk/` | `eino/examples/sdk/` |
| [AgentScope（Python）](./agentscope/README.md) | `agentscope/main.py` | `agentscope/order_sdk/` | `agentscope/sdk_demo.py` |

四个框架的六个入口都使用 DeepSeek 的 Chat Completions 接口。它们读取同一组 zsh 环境变量 `DEEPSEEK_API_KEY`、`DEEPSEEK_MODEL`、`DEEPSEEK_BASE_URL`，官方根地址为 `https://api.deepseek.com`。详细说明见[根 README](../README.md)。

直接构建入口展示模型适配、工具注册、Agent 和执行循环。Eino 和 AgentScope 另外提供自有 SDK 版本，封装配置、请求和结果接口。业务方只需传入配置、提出问题并处理结果。

四个框架都实现相同的订单工具接口，使用根目录的 [共享数据](../shared/orders.json)、[场景提示词](../shared/scenario.json)。默认任务都是查询两笔虚构订单，给出商品、状态与合计 **428 元**。Eino、AgentScope 各自的直接构建与 SDK 入口还会复用同一份工具实现。

“SDK 开发框架”在这里描述的是框架的一种使用方式：它们提供可组合的 Agent 能力，因此可以成为自有 SDK 的底座。Eino、AgentScope 示例中的自有 SDK 是本地模块，未发布到包仓库。各子项目的 README 包含安装与运行命令；提供自有 SDK 的示例还包含对应的调用方式。
