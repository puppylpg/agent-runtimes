# Eino：直接构建 Agent，再封装自有 SDK

本目录用 Go 和 CloudWeGo Eino ADK 演示两个入口：直接组装订单 Agent，以及把同一类 Agent 能力封装成业务方可调用的 `ordersdk`。两者共用仓库根目录的 [`../../shared/orders.json`](../../shared/orders.json) 和 [`../../shared/scenario.json`](../../shared/scenario.json)，默认查询两笔订单并合计 **428 元**。

Eino 负责编排 Agent。两个入口均用 Eino 的 OpenAI 兼容适配器调用 DeepSeek Chat Completions，通过 `ExtraFields` 关闭思考模式。

## 先运行离线示例

需要 Go 1.23+。从仓库根目录进入本目录：

```bash
cd frameworks/eino
go mod download

# 直接构建：检查 Eino 注册工具的实际调用入口
go run . --help
go run . --check

# 自有 SDK：业务调用方只使用 ordersdk API
go run ./examples/sdk --help
go run ./examples/sdk --check
```

这两个 `--check` 均不读取真实 API Key、不请求外部模型：

- 直接入口通过 Eino 工具的 `InvokableRun()` 检查两笔订单、订单不存在、格式错误及合计。
- SDK 入口启动仅供本次检查使用的本机 HTTP 服务，**模拟模型响应**，让真正的 Eino Agent 循环调用 `get_order`，再验证 SDK 返回的工具记录和最终答案。模型决策由固定响应模拟，不能据此判断真实模型是否会正确选择工具。

## 两种用法的边界

| 入口 | 调用方负责什么 | Agent 如何组装 |
| --- | --- | --- |
| `go run .` | 直接理解和使用 Eino API | [`agent.go`](./agent.go) 创建模型、工具配置、`ChatModelAgent` 和 `Runner`，消费框架事件 |
| `go run ./examples/sdk` | 提供配置和业务请求，处理结果或错误 | [`ordersdk/client.go`](./ordersdk/client.go) 内部完成框架组装、执行、超时和结果转换 |

`ordersdk` 是本项目自行定义的应用 SDK，并非 Eino 官方 SDK。业务方的公开接口不包含 Eino 类型；Eino 仍是它的内部实现依赖。最小调用如下，配置值由业务应用提供：

```go
client, err := ordersdk.New(ordersdk.Config{
    APIKey:    apiKey,
    BaseURL:   baseURL,
    Model:     model,
    SharedDir: "/absolute/path/to/agent-runtimes/shared",
})
if err != nil {
    return err
}
response, err := client.Run(ctx, ordersdk.Request{
    Prompt: "查询 DEMO-1001 和 DEMO-1002，并计算合计金额",
})
if err != nil {
    return err
}
fmt.Println(response.Answer)
for _, call := range response.ToolCalls {
    fmt.Println(call.Name, call.Arguments, call.Result)
}
```

导入路径为 `github.com/puppylpg/agent-runtimes/frameworks/eino/ordersdk`。它是此本地教学模块的路径，未发布到外部包仓库；同模块中的完整消费者见 [`examples/sdk/main.go`](./examples/sdk/main.go)。

- `Config`：显式传入模型配置与 `SharedDir`；可选 `MaxTurns` 默认 6，`Timeout` 默认 3 分钟。SDK 不读取环境变量，也不猜测数据目录。
- `New`：校验配置并读取订单快照，不发送模型请求。
- `Run(ctx, Request)`：每次组装独立 Agent；空 `Prompt` 使用共享默认问题。应用可通过 `ctx` 取消或缩短执行期限。
- `Response`：`Answer` 为最终回答，`ToolCalls` 保存工具名称、调用 ID、JSON 参数和 JSON 结果。框架事件在 SDK 内部转换，业务代码不解析 Eino 消息。

SDK 每次运行使用自己的 HTTP transport，结束时释放空闲连接，因此调用方不需要 `Close()`。不保存对话会话；同一个 Client 使用创建时加载的只读订单快照。

## 调用真实模型

在已导出 DeepSeek 配置的 zsh 终端中运行以下命令。两个入口共用 [Go 配置读取函数](./internal/deepseek/config.go)，无需单独配置项目密钥。

```bash
# 直接使用框架
go run .
go run . "帮我查询 DEMO-9999"

# 作为业务应用调用自己的 SDK
go run ./examples/sdk
go run ./examples/sdk "查询 DEMO-1001 的商品、金额和状态"
```

| 环境变量 | 含义 |
| --- | --- |
| `DEEPSEEK_API_KEY` | 真实调用必填 |
| `DEEPSEEK_BASE_URL` | 默认 `https://api.deepseek.com`，无需包含 `/chat/completions` |
| `DEEPSEEK_MODEL` | 模型 ID，默认 `deepseek-flash` |

这些环境变量由 CLI 读取；SDK 消费者也可以从应用配置系统取值。真实运行会向配置的服务发送问题、系统提示词和虚构订单工具结果，并按服务商规则计费。

两个入口都只注册 `get_order(orderId)`，没有 Shell、文件操作或搜索工具。成功返回 `isDemo: true` 与订单字段；未知订单返回 `ORDER_NOT_FOUND`，格式错误返回 `INVALID_ORDER_ID`，并保留可供模型解释的 `message`。订单金额使用整数分，避免浮点金额计算。

直接入口在执行过程中显示工具事件，SDK 消费者在 `Run` 返回后打印统一的调用记录与答案。都不做逐 token 输出。默认限制最多 6 次模型生成迭代、单次 HTTP 请求 60 秒、整个任务 3 分钟，Ctrl+C 可取消。模型请求错误、迭代耗尽或没有最终回答时返回错误并以非零退出码结束；SDK 的取消与超时错误可用 `errors.Is` 判断。

## 代码结构与验证

```text
main.go / agent.go       直接组装与调用 Eino Agent
ordersdk/client.go       自有 Config / Client / Request / Response API
ordersdk/client_test.go  SDK 配置、模型报错、空回答、取消和超时边界
examples/sdk/main.go    业务调用示例，不引用 Eino API
internal/orderdemo/    共享 JSON 读取、订单规则、Eino 工具注册
internal/check/        两个 CLI 的离线验证，不属于公开 SDK
```

```bash
go vet ./...
go build ./...
go test ./...
go run . --check
go run ./examples/sdk --check

# 可选：生成两个独立入口
go build -o bin/eino-direct .
go build -o bin/eino-sdk-consumer ./examples/sdk
```

两个 CLI 默认从**当前工作目录**的 `../../shared` 读取数据。在其他目录运行时传入 `--shared-dir /你的仓库路径/shared`。公共 SDK 始终要求显式指定 `SharedDir`；分发程序时也需要带上共享 JSON。

依赖锁定为 `github.com/cloudwego/eino v0.9.23` 和 `github.com/cloudwego/eino-ext/components/model/openai v0.1.13`。离线验证覆盖本地工具、框架循环和 SDK 边界。用 `deepseek-v4-pro` 实测默认问题时，两个入口都分别查询了两笔订单，合计 428 元。

## 官方资料

- [Eino ADK 快速入门](https://www.cloudwego.io/docs/eino/core_modules/eino_adk/agent_quickstart/)
- [ChatModelAgent 配置与 ReAct 循环](https://www.cloudwego.io/docs/eino/core_modules/eino_adk/agent_implementation/chat_model/)
- [官方 OpenAI ChatModel 适配器](https://github.com/cloudwego/eino-ext/tree/main/components/model/openai)
- [官方工具辅助函数](https://github.com/cloudwego/eino/tree/main/components/tool/utils)
