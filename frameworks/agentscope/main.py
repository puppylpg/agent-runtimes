"""兼容旧脚本和 IDE 配置，等价于 python -m preset.main。"""

from cli import launch
from preset.main import main

if __name__ == "__main__":
    launch(main)
