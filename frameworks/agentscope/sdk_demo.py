"""兼容旧脚本和 IDE 配置，等价于 python -m demo.main。"""

from shared.agentscope.cli import launch
from demo.main import main

if __name__ == "__main__":
    launch(main)
