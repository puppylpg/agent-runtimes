"""兼容旧脚本和 IDE 配置，等价于 python -m sdk.main。"""

from cli import launch
from sdk.main import main

if __name__ == "__main__":
    launch(main)
