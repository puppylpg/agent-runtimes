"""各 Python 示例共用同一组模型参数。

在入口处读一次配置，再把需要的字段传给各 SDK。这样模型客户端无须了解 zsh，
本地检查也可以传入虚构配置。Go 入口的对应实现见 frameworks/eino/internal/deepseek。
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
import os
from urllib.parse import urlsplit

DEFAULT_MODEL = "deepseek-flash"
DEFAULT_BASE_URL = "https://api.deepseek.com"


@dataclass(frozen=True)
class DeepSeekConfig:
    # frozen 防止某个适配器意外改写同一份配置。repr=False 避免打印对象时带出 Key。
    # 它不影响字段读取，写日志时仍应只选取模型名等非敏感信息。
    api_key: str = field(repr=False)
    model: str
    base_url: str

    @property
    def responses_base_url(self) -> str:
        # Codex SDK 和 Agents SDK v1 的运行时在这个根地址后追加 /responses，
        # 框架的 Chat Completions 客户端追加 /chat/completions。
        return self.base_url

    @property
    def anthropic_base_url(self) -> str:
        # Claude 和 dsh 会自行追加 /v1/messages。先去掉 OpenAI 风格的版本后缀，
        # 例如 https://gateway.example/team/v1 应转换为 https://gateway.example/team/anthropic。
        return self.base_url.removesuffix("/v1") + "/anthropic"


def load_deepseek(env: Mapping[str, str] | None = None) -> DeepSeekConfig:
    """解析环境变量，返回可供三种协议使用的配置。"""
    # 只有 None 表示读取真实环境。传入空字典时要能测试「缺少密钥」，
    # 因此不能写成 env or os.environ，否则会意外使用终端中的真实凭据。
    values = os.environ if env is None else env
    key = values.get("DEEPSEEK_API_KEY", "").strip()
    if not key:
        raise ValueError("未设置 DEEPSEEK_API_KEY。请先在启动程序的终端 export，或使用 --check。")
    model = values.get("DEEPSEEK_MODEL", "").strip() or DEFAULT_MODEL
    base = (values.get("DEEPSEEK_BASE_URL", "").strip() or DEFAULT_BASE_URL).rstrip("/")
    url = urlsplit(base)
    # 地址会出现在部分 SDK 的启动参数中。拒绝含凭据的 URL 和已经拼好请求路径的 URL，
    # 避免在进程参数中暴露认证信息，或让客户端重复追加 /chat/completions 等路径。
    if (
        url.scheme not in {"http", "https"}
        or not url.hostname
        or url.username is not None
        or url.query
        or url.fragment
        or url.path.endswith(("/chat/completions", "/responses", "/messages"))
    ):
        raise ValueError("DEEPSEEK_BASE_URL 应填写 API 根地址，例如 https://api.deepseek.com。")
    # 也接受旧 Harness 示例的 /anthropic 地址和 OpenAI 客户端常用的 /v1。
    base = base.removesuffix("/anthropic/v1").removesuffix("/anthropic")
    # 第三方网关可能要求 /v1，包括网关自己的路径前缀都要保留下来。
    if url.hostname == "api.deepseek.com":
        base = base.removesuffix("/v1")
    return DeepSeekConfig(key, model, base)
