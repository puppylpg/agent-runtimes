"""检查与调试共用的 Python 示例平台限制。"""

from pathlib import Path
import platform
import sys

V1_PROJECT = "sdks/openai-agents-sdk-v1"
PI_PROJECT = "sdks/pi-rpc"


def python_projects(root: Path) -> list[Path]:
    """按相同顺序为离线检查和 IDE 找到各自有 uv 环境的项目。"""
    return sorted(
        path.parent
        for group in ("frameworks", "sdks")
        for path in (root / group).glob("*/pyproject.toml")
    )


def supports_v1() -> bool:
    # 与 OpenAI Agents SDK 1.0.0a7 发布的四个原生 wheel 保持一致。
    system = platform.system()
    machine = platform.machine()
    if system == "Windows":
        return machine == "AMD64"
    if system == "Darwin":
        major = platform.mac_ver()[0].split(".")[0]
        return machine == "arm64" and major.isdigit() and int(major) >= 11
    if system == "Linux" and machine in ("x86_64", "aarch64"):
        libc, version = platform.libc_ver()
        parts = version.split(".")[:2]
        if libc == "glibc" and all(p.isdigit() for p in parts):
            return tuple(map(int, parts)) >= (2, 28)
    return False


def include_project(project: str) -> bool:
    if project != V1_PROJECT or supports_v1():
        return True
    print(f"跳过 {project}，当前平台没有兼容的 OpenAI Agents SDK 1.0.0a7 wheel。")
    return False


if __name__ == "__main__":
    # 批量安装依赖时，沿用检查和调试脚本的平台判断。
    if len(sys.argv) != 2:
        sys.exit("请提供一个子项目相对路径，例如 sdks/openai-agents-sdk-v1")
    sys.exit(0 if include_project(sys.argv[1]) else 1)
