# 用 Eino 手写订单查询循环

需要 Go 1.23+。从仓库根目录运行。

```bash
cd frameworks/eino
go mod download
go run ./framework --mock_llm
go run ./demo --mock_llm
```

[模拟模型](../../shared/eino/check/server.go)一次发出四个工具调用。两个有效订单合计 **428 元**，另两个调用分别检查未知订单和错误格式。

## 在哪里打断点

- [`loop.Run`](./framework/loop/loop.go#L33) 每轮调用一次 `bound.Generate(ctx, history)`。第二次停下时，检查四条 `ToolMessage` 的 ID 是否与上一轮调用配对。
- [业务 demo 的 `ask`](./demo/app/app.go#L50) 调用 [`client.Run`](./custom_sdk/client.go)。它复用同一个循环，把查询明细放进 `Response.ToolCalls`，把最终回答放进 `Response.Answer`。
- [Eino ADK 示例](../../sdks/eino/)中，`events.Next()` 只读事件。下一轮由 `ChatModelAgent` 发起。

从其他目录运行二进制文件时，可用 `--shared-dir` 指定仓库的 `shared/` 目录。

## 在业务代码里使用自封装的订单 SDK

导入 `github.com/puppylpg/agent-runtimes/frameworks/eino/custom_sdk`，包名为 `customsdk`。下例在 `frameworks/eino` 运行，使用调用方的上下文和[模型配置](../../docs/running.md#配置-deepseek)。

```go
client, err := customsdk.New(customsdk.Config{
    APIKey: apiKey, BaseURL: baseURL, Model: model, SharedDir: "../../shared",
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

`New` 读取订单快照。`Run` 每次重建历史，默认最多请求模型 6 轮，整次问答限时 3 分钟。遇到错误时，`ToolCalls` 可能仍有部分记录。

运行 `go test ./...` 可验证[轮数和结果配对](./framework/loop/loop_test.go)及[取消和超时](./custom_sdk/client_test.go)。旧命令见[运行指南](../../docs/running.md#运行命令速查)。

[模型适配器](../../shared/eino/deepseek/model.go) · [工具注册](../../shared/eino/orderdemo/tool.go) · [Eino 工具辅助函数](https://github.com/cloudwego/eino/tree/main/components/tool/utils)
