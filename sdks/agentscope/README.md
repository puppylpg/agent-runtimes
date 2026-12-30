# 从 AgentScope 的 `Agent.reply()` 提取答案

```bash
cd sdks/agentscope
uv sync --locked
uv run --locked python main.py --mock_llm
```

[`Agent.reply()`](./agent.py) 返回的一条消息里，可能依次出现“查询订单中”、工具调用、工具结果和最终答案。`completed_answer()` 先检查结束状态是否为 `completed`，再保留最后一次工具交互之后的文本。[离线检查](./checks.py)还会模拟中断、迭代超限和空回答。

**`max_iters=6` 限制的是迭代次数。** AgentScope 2.0.12 达到上限后可能额外请求一次无工具总结。[入口](./main.py)在问答结束后关闭模型连接。对照[手写循环](../../frameworks/agentscope/)，可以看到同一套[模型和 Toolkit](../../shared/agentscope/components.py) 怎样逐轮调用。

[配置真实模型](../../docs/running.md#配置-deepseek)
