# Eino 订单助手

同一个订单助手展示 Eino 的两种用法。在 `framework/` 里把 Eino 当框架用，直接调用 `Generate`，自己决定何时执行工具、何时再问模型。在 `sdk/` 里把 Eino 当 SDK 用，将循环交给 ADK 的 `ChatModelAgent`。

还可以把第一种实现封装成自己的订单 SDK。`custom_sdk/` 提供 Go 包 `customsdk`，供 `demo/` 里的业务程序提交问题、读取答案。

## 四个目录，三个可运行入口

| 目录 | 从哪里开始读 | 负责什么 |
| --- | --- | --- |
| [framework/](./framework/) | [loop.Run](./framework/loop/loop.go) | 用 Eino 模型、工具和消息手写 Agent Loop。保留工具调用及结果，判断是否需要继续。 |
| [sdk/](./sdk/) | [agent.Run](./sdk/agent/agent.go) | 组装 `ChatModelAgent` 和 `Runner`，读取 ADK 返回的事件。 |
| [custom_sdk/](./custom_sdk/) | [customsdk.Client.Run](./custom_sdk/client.go) | 将手写循环包装成订单查询 SDK，管理数据、执行时限和返回结果。这个目录是可导入的 Go 包。 |
| [demo/](./demo/) | [ask](./demo/app/app.go) | 通过 `customsdk.New` 和 `client.Run` 发起业务请求，展示订单查询记录和答案。 |

**看 Go 代码时，可以从两处 `for` 看出谁在控制下一轮。** 手写版在循环里调用 `Generate`，再用 `ToolMessage` 把查询结果加进历史。内置版的 `for` 只调用 `events.Next()` 读取事件，下一次模型请求由 Eino ADK 的 `ChatModelAgent` 发起。

```mermaid
flowchart TB
    F["go run ./framework"] --> H["手写 loop.Run"]
    D["go run ./demo"] -->|customsdk.Client.Run| H
    S["go run ./sdk"] -->|Runner.Query| A["内置 ChatModelAgent"]
    H <-->|Generate| M["DeepSeek 适配器"]
    A <-->|模型生成| M
    M <-->|Chat Completions| L["DeepSeek"]
    H <-->|InvokableRun| T["Go 工具 get_order"]
    A <-->|ToolsNode| T
```

Eino 的循环和工具都在 Go 进程里执行。[Claude](../../sdks/claude-sdk/) 和 [Codex](../../sdks/codex-sdk/) 的 Python SDK 分别启动 `claude` 和 `codex app-server` 子进程，[OpenAI Agents SDK v1](../../sdks/openai-agents-sdk-v1/) 则用 `Agent.run()` 调用 Python 进程内的 Rust Codex Core。详见[开源范围和源码入口](../../docs/source-code.md)。

三个入口共享[模型适配器](./internal/deepseek/model.go)、[订单工具](./internal/orderdemo/tool.go)、[订单数据](../../shared/orders.json)和[提示词](../../shared/scenario.json)。默认问题要求查询 DEMO-1001 和 DEMO-1002，说明商品、状态、各笔金额和合计 **428 元**。

## 离线运行与调试

需要 Go 1.23 或更高版本。从仓库根目录进入 Go 模块，下载依赖后运行以下命令。

```bash
cd frameworks/eino
go mod download

go run ./framework --check
go run ./sdk --check
go run ./demo --check
```

`--check` 会启动临时的[本机 HTTP 服务](./internal/check/server.go)模拟两轮 Chat Completions 响应，不需要 API Key。模型适配器、循环和订单工具都执行真实代码。第一轮固定发出四次 `get_order` 调用，包含两笔正常订单、一笔不存在的订单和一个非法订单号。第二轮服务检查调用 ID 和返回结果是否配对，再根据两个有效金额计算合计。这个检查验证了工具和消息传递，实际模型如何选择工具仍需在线验证。

建议带着同一个问题打断点，观察**第一轮工具调用结束后，谁决定再请求一次模型**。

1. 在 [loop.Run](./framework/loop/loop.go#L33) 里看 `bound.Generate(ctx, history)`。第一次请求包含系统指令和用户问题。进入下一轮前，程序向 `history` 追加一条带四个调用的 assistant 消息和四条 tool 消息。每个结果都带有原调用的 ID。
2. 在 [agent.Run](./sdk/agent/agent.go#L37) 里看 `runner.Query` 和 `events.Next()`。这里的 `for` 只读取事件。ADK 会调度工具，打印参数时无需再执行一次订单查询。
3. 在 [demo 的 ask](./demo/app/app.go) 里进入 [client.Run](./custom_sdk/client.go)，再进入第一步的 `loop.Run`。SDK 将每次工具调用的 ID、名称、参数和结果收集到 `Response.ToolCalls`，业务代码读取 `Response.Answer` 即可获得最终回答。

三个命令都支持 `--help`。默认从当前工作目录的 `../../shared` 读取数据。在其他目录运行编译好的程序时可指定 `--shared-dir /你的仓库路径/shared`。

旧入口仍然可用。`go run .` 等价于 `go run ./sdk`，直接使用 Eino ADK。`go run ./examples/sdk` 是调用自封装订单 SDK 的旧入口，等价于 `go run ./demo`。

## 在业务代码里使用自封装的订单 SDK

`customsdk` 是这个仓库提供的本地 Go 包，未发布到包仓库。模块内的导入路径为 `github.com/puppylpg/agent-runtimes/frameworks/eino/custom_sdk`。以下片段假设调用方已有上下文和模型配置。

```go
client, err := customsdk.New(customsdk.Config{
    APIKey:    apiKey,
    BaseURL:   baseURL,
    Model:     model,
    SharedDir: "/absolute/path/to/agent-runtimes/shared",
})
if err != nil {
    return err
}
response, err := client.Run(ctx, customsdk.Request{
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

- `New` 校验配置并读取订单快照，不发送模型请求。调用者显式提供 `SharedDir` 和模型配置，加载新订单需重新创建 Client。
- `Run` 每次使用独立的消息历史，空 `Prompt` 使用共享场景中的默认问题。默认 `MaxTurns` 为 6，`Timeout` 为 3 分钟，调用方可以通过 `ctx` 取消或缩短期限。运行结束后自动释放空闲连接。
- `Response` 不包含 Eino 类型。发生错误时可能已有部分调用记录，使用 `Answer` 前应检查 `err`。可用 `errors.Is` 判断取消和超时。

## 调用真实模型

三个命令从[环境变量](./internal/deepseek/config.go)读取配置。需要导出 `DEEPSEEK_API_KEY`，`DEEPSEEK_MODEL` 默认是 `deepseek-flash`，`DEEPSEEK_BASE_URL` 默认是 `https://api.deepseek.com`。真实运行会把问题、指令和虚构订单工具结果发给配置的模型服务，并按服务商规则计费。

```bash
go run ./framework
go run ./sdk
go run ./demo
go run ./demo "查询 DEMO-1001 的商品、金额和状态"
```

模型适配器使用 Chat Completions，通过 `ExtraFields` 关闭 DeepSeek 思考模式。每次 HTTP 请求最多等待 60 秒，三个入口默认允许最多 6 轮模型生成、总计 3 分钟。按 Ctrl+C 可取消。模型请求失败、输出被截断（`finish_reason=length`）、轮数耗尽或未得到最终答案时，程序以非零状态退出。

## 开发检查

```bash
go vet ./...
go build ./...
go test ./...
```

[循环测试](./framework/loop/loop_test.go)将模型调用上限分别设为 1 和 2，验证单轮四次工具调用、第二轮结果回填和上限错误。[自封装订单 SDK 测试](./custom_sdk/client_test.go)还覆盖配置、模型报错、空回答、取消和超时。自封装的 SDK 和 [ADK 入口](./sdk/agent/agent_test.go) 均会拒绝截断的金额。依赖版本见 [go.mod](./go.mod)。

## 官方资料

- [Eino ADK 快速入门](https://www.cloudwego.io/docs/eino/core_modules/eino_adk/agent_quickstart/)
- [ChatModelAgent 配置与 ReAct 循环](https://www.cloudwego.io/docs/eino/core_modules/eino_adk/agent_implementation/chat_model/)
- [官方 OpenAI ChatModel 适配器](https://github.com/cloudwego/eino-ext/tree/main/components/model/openai)
- [官方工具辅助函数](https://github.com/cloudwego/eino/tree/main/components/tool/utils)
