"""封装手写 ADK 循环，负责连接的创建和释放，按请求收集工具结果。"""

from framework.loop import CallLimitExceeded, run_order_agent
from shared.google_adk.model import DeepSeekClient

from .models import OrderAgentConfig, OrderAgentError, OrderRequest, OrderResult, ToolCall


class OrderAgentClient:
    def __init__(self, config: OrderAgentConfig) -> None:
        self.config = config
        self._client: DeepSeekClient | None = None

    async def __aenter__(self) -> "OrderAgentClient":
        if self._client is not None:
            raise OrderAgentError("lifecycle", "请勿嵌套使用同一客户端。")
        self._client = DeepSeekClient(
            api_key=self.config.api_key, base_url=self.config.base_url, timeout=60, max_retries=0,
        )
        return self

    async def __aexit__(self, *_args) -> None:
        if self._client is not None:
            await self._client.close()
            self._client = None

    async def ask(self, request: OrderRequest) -> OrderResult:
        if self._client is None:
            raise OrderAgentError("lifecycle", "请在 async with OrderAgentClient(...) 中调用 ask。")
        # 连接可以复用。每个问题单独跑一遍循环，历史消息和工具记录仅属于这次请求。
        calls: list[ToolCall] = []

        def record(name: str, arguments: dict, result: dict) -> None:
            calls.append(ToolCall(name, arguments, result))

        try:
            answer = await run_order_agent(
                request.question, self.config.model, self._client,
                max_llm_calls=self.config.max_llm_calls, on_tool_result=record,
            )
        except CallLimitExceeded as error:
            raise OrderAgentError("limit", str(error)) from error
        except Exception as error:
            raise OrderAgentError("execution", "订单查询执行失败。") from error
        return OrderResult(answer=answer, model=self.config.model, tool_calls=tuple(calls))
