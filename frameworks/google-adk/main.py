"""保留旧命令 python main.py，SDK 实现在 sdks/google-adk/。"""

import os
from pathlib import Path
import sys


if __name__ == "__main__":
    entry = Path(__file__).resolve().parents[2] / "sdks" / "google-adk" / "main.py"
    os.execv(sys.executable, [sys.executable, str(entry), *sys.argv[1:]])
