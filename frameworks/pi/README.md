# 用 Pi 手写循环，封装成订单 SDK

需要 Node.js 22.19.0+ 和 npm。从仓库根目录运行两个入口。

```bash
cd frameworks/pi
npm ci
node framework/main.ts --mock_llm
node demo/main.ts --mock_llm
```

## 想把两次查单合并成一次，改哪里？

看 [`framework/loop.ts`](./framework/loop.ts) 中的 `const batch = calls.map(...)`。此时整批参数已校验，工具还没执行。示例逐笔调用 [`tool.execute()`](../../shared/pi/components.mts)，也可以在这里批量查单，再按各自的 `call.id` 写回结果。

在 `models.completeSimple()` 打断点。第二次停下时，检查 `messages` 里的 `toolResult`。离线演示中，`call_keyboard` 对应 29900 分，`call_mouse` 对应 12900 分。

[业务 demo](./demo/main.ts) 通过 [`OrderAgentClient.ask()`](./custom_sdk/client.ts) 复用同一个循环，返回回答和查单记录。`maxTurns` 默认限制为六轮模型请求。运行 `npm test` 可检查记录和轮数上限。

[配置真实模型](../../docs/running.md#配置-deepseek) · [直接使用 Pi 的内置循环](./sdk/)
