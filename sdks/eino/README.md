# 用 Eino ADK 运行订单助手

需要 Go 1.23+。从仓库根目录运行以下命令。

```bash
cd sdks/eino
go mod download
go run . --mock_llm
```

[模拟模型](../../shared/eino/check/server.go)发出四个工具调用，按 ID 核对结果。两笔有效订单合计 **428 元**。

## 哪个循环在调模型

[创建 ChatModelAgent](./agent/agent.go#L23) 时注册订单工具，用 `MaxIterations` 限制生成轮数。应用只调用一次 [`runner.Query`](./agent/agent.go#L37)，随后用 `events.Next()` 读取消息。收到工具调用事件后无需再执行查询。

对照 [Eino 手写循环](../../frameworks/eino/framework/loop/loop.go#L33)，那里每一轮都由应用调用 `bound.Generate(ctx, history)`。

- 在本目录执行 `go test ./...`，验证[截断的金额不会被当作最终答案](./agent/agent_test.go)。
- 按[共享配置](../../docs/running.md#配置-deepseek)设置密钥后，用 `go run . "查询 DEMO-1002"` 发起计费请求。可用 `--shared-dir` 指定共享数据目录。

官方文档见 [Eino ADK 快速入门](https://www.cloudwego.io/docs/eino/core_modules/eino_adk/agent_quickstart/) 和 [ChatModelAgent 配置](https://www.cloudwego.io/docs/eino/core_modules/eino_adk/agent_implementation/chat_model/)。
