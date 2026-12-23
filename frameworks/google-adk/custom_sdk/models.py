"""订单 SDK 的公共类型。调用者只处理订单问题、答案和查询记录。"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from shared.deepseek_config import DEFAULT_BASE_URL, DEFAULT_MODEL, load_deepseek


@dataclass(frozen=True)
class OrderAgentConfig:
    api_key: str = field(repr=False)
    model: str = DEFAULT_MODEL
    base_url: str = DEFAULT_BASE_URL
    max_llm_calls: int = 6

    def __post_init__(self) -> None:
        if not self.api_key.strip() or not self.model.strip():
            raise ValueError("请提供 API Key 和模型名。")
        if type(self.max_llm_calls) is not int or self.max_llm_calls < 1:
            raise ValueError("max_llm_calls 必须是正整数。")

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "OrderAgentConfig":
        config = load_deepseek(env)
        return cls(api_key=config.api_key, model=config.model, base_url=config.base_url)


@dataclass(frozen=True)
class OrderRequest:
    question: str

    def __post_init__(self) -> None:
        if not isinstance(self.question, str) or not self.question.strip():
            raise ValueError("订单问题不能为空。")


@dataclass(frozen=True)
class ToolCall:
    name: str
    arguments: dict[str, Any]
    result: dict[str, Any]


@dataclass(frozen=True)
class OrderResult:
    answer: str
    model: str
    tool_calls: tuple[ToolCall, ...]


class OrderAgentError(RuntimeError):
    """按 code 区分客户端使用错误、模型调用超限和执行失败。"""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
