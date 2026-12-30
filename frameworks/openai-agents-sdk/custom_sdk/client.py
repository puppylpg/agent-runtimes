"""把手写循环封装为一次订单问答。"""

from typing import Any

from shared.openai_agents_v0.components import DeepSeekClient, create_model, order_tool
from framework.loop import CallLimitExceeded, run_loop

from .models import OrderAgentConfig, OrderAgentError, OrderLookup, OrderRequest, OrderResult


class OrderAgentClient:
    def __init__(self, config: OrderAgentConfig) -> None:
        self.config = config
        self._client: DeepSeekClient | None = None

    async def __aenter__(self) -> "OrderAgentClient":
        if self._client is not None:
            raise OrderAgentError("lifecycle", "客户端已经打开。")
        self._client = DeepSeekClient(
            api_key=self.config.api_key, base_url=self.config.base_url, timeout=60.0,
        )
        return self

    async def __aexit__(self, *_args) -> None:
        if self._client is not None:
            await self._client.close()
            self._client = None

    async def ask(self, request: OrderRequest) -> OrderResult:
        if self._client is None:
            raise OrderAgentError("lifecycle", "请在 async with OrderAgentClient(...) 中调用 ask。")

        # 同一客户端可以复用连接。查询记录和循环中的消息都只属于本次 ask。
        calls: list[OrderLookup] = []

        def record(order_id: str, result: dict[str, Any]) -> None:
            calls.append(OrderLookup(order_id, result))

        try:
            model = create_model(self._client, self.config.model)
            answer = await run_loop(
                request.question, model, order_tool(record), max_turns=self.config.max_turns,
            )
        except CallLimitExceeded as error:
            raise OrderAgentError("limit", str(error)) from error
        except Exception as error:
            raise OrderAgentError("execution", "订单问答未完成。") from error
        return OrderResult(answer, self.config.model, tuple(calls))
