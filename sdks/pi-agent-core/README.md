# 用 Pi Agent Core 查订单

需要 Node.js 22.19.0+ 和 npm。从仓库根目录运行。

```bash
cd sdks/pi-agent-core
npm ci
node main.ts --mock_llm
```

在 [agent.ts](./agent.ts) 里跟踪一次 `agent.prompt(question)`。

- `new Agent(...)` 接收系统指令、模型和[查单工具](../../shared/pi/components.mts)。`streamFn` 绑定到 `models.streamSimple`，每轮通过 DeepSeek 适配器请求模型。
- `finishTurn` 在输出截断或达到六轮时结束循环。同一轮可以发起多次查单。
- `prompt()` 返回后，查看 `agent.state.messages` 中的调用 ID、工具结果和最后一条助手消息。

[配置真实模型](../../docs/running.md#配置-deepseek) · [Agent Core 循环源码](https://github.com/earendil-works/pi/blob/v1.12.0/packages/agent/src/agent-loop.ts#L170-L286)
