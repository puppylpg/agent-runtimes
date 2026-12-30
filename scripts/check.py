"""从仓库根目录运行全部离线检查；先按各项目 README 安装依赖。"""

from pathlib import Path
import os
import subprocess
import sys

if __package__:
    from .project_support import V1_PROJECT, include_project
else:
    from project_support import V1_PROJECT, include_project

ROOT = Path(__file__).resolve().parent.parent
# 各项目分别锁定依赖。每条命令在子项目目录运行，uv 才会选到相应的环境。
python = ["uv", "run", "--locked", "--no-sync", "python"]
modes = ("framework", "sdk", "demo")
python_projects = [
    "sdks/claude-sdk",
    "sdks/codex-sdk",
    "sdks/deepseek-harness-sdk",
    V1_PROJECT,
    "frameworks/openai-agents-sdk",
    "frameworks/google-adk",
    "frameworks/agentscope",
]
# 先单独验证共享查询，再检查每个 SDK 的工具包装，便于区分两层的错误。
checks = [(".", [sys.executable, "-m", "unittest", "discover", "-s", "tests"])]
skipped = []
for project in python_projects:
    if not include_project(project):
        skipped.append(project)
        continue
    project_dir = ROOT / project
    source_files = []
    for directory, subdirs, filenames in os.walk(project_dir):
        # 原地修改 subdirs 来控制 os.walk 下一层遍历范围。跳过 .venv 中的第三方源码，
        # 仍递归检查 custom_sdk 等子包，防止只检查到 CLI 入口。
        subdirs[:] = [name for name in subdirs if not name.startswith(".") and name != "__pycache__"]
        source_files.extend(
            str((Path(directory) / name).relative_to(project_dir))
            for name in filenames if name.endswith(".py")
        )
    source_files.sort()
    if not source_files:
        sys.exit(f"{project} 缺少 Python 源文件。")
    # compileall 发现语法错误，--check 再走各框架的工具注册和调用逻辑。
    checks.append((project, [*python, "-m", "compileall", "-q", *source_files]))
    if project.startswith("frameworks/"):
        # 三个入口在同一环境运行，SDK 由业务 demo 通过公开接口调用。
        for mode in modes:
            checks.append((project, [*python, "-m", f"{mode}.main", "--check"]))
    else:
        checks.append((project, [*python, "main.py", "--check"]))
    if project in ("frameworks/openai-agents-sdk", V1_PROJECT):
        checks.append((project, [*python, "-m", "unittest", "discover"]))

checks.extend([
    ("frameworks/eino", ["go", "vet", "./..."]),
    ("frameworks/eino", ["go", "build", "./..."]),
    ("frameworks/eino", ["go", "test", "./..."]),
])
for mode in modes:
    checks.append(("frameworks/eino", ["go", "run", f"./{mode}", "--check"]))

# 即使用户在终端导出了真实 Key，离线检查的子进程也只使用示例内的测试配置。
# 复制环境再删除变量，不影响当前终端后续的真实调用。
check_env = os.environ.copy()
for name in ("DEEPSEEK_API_KEY", "DEEPSEEK_MODEL", "DEEPSEEK_BASE_URL"):
    check_env.pop(name, None)

for project, command in checks:
    print(f"\n[{project}] {' '.join(command)}", flush=True)
    try:
        # 子命令返回非零时立即停在出错的项目，便于复制刚才打印的命令单独排查。
        subprocess.run(command, cwd=ROOT / project, env=check_env, check=True)
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"检查失败：{error}", file=sys.stderr)
        sys.exit(1)

if skipped:
    print(f"\n本平台可用的检查均通过，已跳过 {', '.join(skipped)}。未调用真实模型。")
else:
    print("\n全部本地检查通过。未调用真实模型。")
