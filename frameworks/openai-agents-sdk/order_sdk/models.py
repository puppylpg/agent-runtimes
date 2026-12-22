"""业务契约只包含问题、回答和查询记录，不暴露框架消息。"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from shared.deepseek_config import DEFAULT_BASE_URL, DEFAULT_MODEL, load_deepseek


@dataclass(frozen=True)
class OrderAgentConfig:
    api_key: str = field(repr=False)
    model: str = DEFAULT_MODEL
    base_url: str = DEFAULT_BASE_URL
    max_turns: int = 6

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "OrderAgentConfig":
        settings = load_deepseek(env)
        return cls(api_key=settings.api_key, model=settings.model, base_url=settings.base_url)

    def __post_init__(self) -> None:
        if not self.api_key.strip() or not self.model.strip():
            raise ValueError("请提供非空的 API Key 和模型名称。")
        if type(self.max_turns) is not int or self.max_turns < 1:
            raise ValueError("max_turns 必须是正整数。")


@dataclass(frozen=True)
class OrderRequest:
    question: str

    def __post_init__(self) -> None:
        if not isinstance(self.question, str) or not self.question.strip():
            raise ValueError("订单问题不能为空。")


@dataclass(frozen=True)
class OrderLookup:
    order_id: str
    result: dict[str, Any]


@dataclass(frozen=True)
class OrderResult:
    answer: str
    model: str
    tool_calls: tuple[OrderLookup, ...]


class OrderAgentError(RuntimeError):
    """客户端使用错误或订单问答执行失败。"""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
