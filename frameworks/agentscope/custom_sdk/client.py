"""拥有模型连接生命周期，向业务提供独立、无会话残留的订单问答。"""

import asyncio
from collections.abc import Callable

from shared.agentscope.components import LoopError, create_model
from framework.loop import run_loop

from .models import OrderAgentConfig, OrderAgentError, OrderRequest, OrderResult, ToolEvent


class OrderAgentClient:
    def __init__(self, config: OrderAgentConfig, *, on_tool_event: Callable[[ToolEvent], None] | None = None) -> None:
        self.config = config
        self._on_tool_event = on_tool_event
        self._model = None
        self._closed = False

    async def __aenter__(self) -> "OrderAgentClient":
        # async with 进入时创建一次模型客户端，离开时 __aexit__ 负责关闭。
        # 保存显式状态可以及早发现重复进入、关闭后继续使用等调用错误。
        if self._closed or self._model is not None:
            raise OrderAgentError("lifecycle", "客户端只允许进入一次；请新建 OrderAgentClient。")
        try:
            self._model = create_model(self.config, request_timeout=self.config.request_timeout)
        except Exception as error:
            raise OrderAgentError("setup", "创建模型适配器失败。") from error
        return self

    async def __aexit__(self, *_args) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._model is not None:
            await self._model.client.close()

    async def ask(self, request: OrderRequest) -> OrderResult:
        if self._closed or self._model is None:
            raise OrderAgentError("lifecycle", "请在 async with OrderAgentClient(...) 中调用 ask。")
        # 每次 ask 单独保存事件，避免第二次请求把上一次的工具记录也带回给调用方。
        calls: list[ToolEvent] = []

        def observe(event: ToolEvent) -> None:
            # 过程通知实时转发。汇总时只记 completed，防止把开始和结束算成两次调用。
            if event.phase == "completed":
                calls.append(event)
            if self._on_tool_event is not None:
                self._on_tool_event(event)

        try:
            # 每次调用 run_loop 都会创建独立的消息和工具状态，只复用底层连接。
            async with asyncio.timeout(self.config.run_timeout):
                answer = await run_loop(
                    self._model,
                    request.question,
                    max_iters=self.config.max_iters,
                    shared_dir=self.config.shared_dir,
                    on_tool_event=observe,
                )
        except TimeoutError as error:
            raise OrderAgentError("timeout", f"Agent 执行超过 {self.config.run_timeout:g} 秒。") from error
        except LoopError as error:
            raise OrderAgentError(error.code, str(error)) from error
        except Exception as error:
            # 将框架异常收敛为 SDK 的错误类型，用异常链保留排查问题所需的原始原因。
            raise OrderAgentError("execution", "订单 Agent 执行失败。") from error
        return OrderResult(answer=answer, model=self.config.model, tool_calls=tuple(calls))
