"""自有 SDK 的配置、请求、结果和错误契约，不暴露框架消息。"""

from collections.abc import Mapping
from dataclasses import dataclass, field
import math
from pathlib import Path
import sys
from typing import Any, Literal
from urllib.parse import urlparse

DEFAULT_SHARED_DIR = Path(__file__).resolve().parents[3] / "shared"


@dataclass(frozen=True)
class OrderAgentConfig:
    # repr=False 只隐藏对象默认打印时的凭证。记录日志时也要避免把配置整体序列化。
    api_key: str = field(repr=False)
    model: str = "deepseek-flash"
    base_url: str = "https://api.deepseek.com"
    # 分别限制 ReAct 迭代次数、单次 HTTP 请求的超时，以及整个问答的耗时。
    max_iters: int = 6
    request_timeout: float = 60.0
    run_timeout: float = 180.0
    shared_dir: Path = DEFAULT_SHARED_DIR

    def __post_init__(self) -> None:
        # 在创建配置时统一校验，调用者可以在初始化模型和发出请求之前修正参数。
        object.__setattr__(self, "shared_dir", Path(self.shared_dir).resolve())
        if not self.api_key.strip():
            raise ValueError("请提供 DeepSeek API Key。")
        if not self.model.strip():
            raise ValueError("model 不能为空。")
        url = urlparse(self.base_url)
        if url.scheme not in ("http", "https") or not url.netloc:
            raise ValueError("base_url 必须是有效的 HTTP(S) 地址。")
        if type(self.max_iters) is not int or self.max_iters < 1:
            raise ValueError("max_iters 必须是正整数。")
        if any(not math.isfinite(value) or value <= 0 for value in (self.request_timeout, self.run_timeout)):
            raise ValueError("超时时间必须是有限正数。")

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "OrderAgentConfig":
        # 仅仓库演示入口需要共享的环境变量解析器。独立使用 SDK 时可直接传入配置。
        if str(DEFAULT_SHARED_DIR) not in sys.path:
            sys.path.insert(0, str(DEFAULT_SHARED_DIR))
        from deepseek_config import load_deepseek

        config = load_deepseek(env)
        return cls(api_key=config.api_key, model=config.model, base_url=config.base_url)


@dataclass(frozen=True)
class OrderRequest:
    question: str

    def __post_init__(self) -> None:
        if not isinstance(self.question, str) or not self.question.strip():
            raise ValueError("question 必须是非空字符串。")


@dataclass(frozen=True)
class ToolEvent:
    # started 时只有参数，completed 时 result 中才有查询结果或业务错误。
    phase: Literal["started", "completed"]
    name: str
    arguments: dict[str, Any]
    result: dict[str, Any] | None = None


@dataclass(frozen=True)
class OrderResult:
    # answer 适合展示给用户。需要统计查询次数或核对金额时，可直接读取 tool_calls。
    answer: str
    model: str
    tool_calls: tuple[ToolEvent, ...]
    is_demo: bool = True


class OrderAgentError(RuntimeError):
    # 调用方可以按 code 区分超时、未完成等情况，避免依赖可能变化的错误文案。
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
