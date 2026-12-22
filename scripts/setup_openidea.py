"""为本机生成 OpenIDEA 工作区与 Python 调试配置，保留已有配置文件。"""

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYTHON = Path(".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")


def quote(value: str) -> str:
    # TOML 基本字符串也支持这里用到的 JSON 路径转义。
    return json.dumps(value, ensure_ascii=False)


def create(project: Path, name: str, content: str) -> None:
    path = project / ".openidea" / name
    path.parent.mkdir(exist_ok=True)
    try:
        with path.open("x", encoding="utf-8") as file:
            file.write(content)
    except FileExistsError:
        print("保留已有文件", path.relative_to(ROOT))
    else:
        print("已创建", path.relative_to(ROOT))


def run_config(project: Path, name: str) -> str:
    # 用子项目目录作为工作目录。模块入口能找到同级的 framework、order_sdk 等包。
    python = quote(str(project / PYTHON))
    if name == "main":
        mode, target, args = "script", "main.py", ["main.py"]
    else:
        mode, target, args = "module", f"{name}.main", ["-m", f"{name}.main"]
    return f"""[[configurations]]
id = {quote(f"user:{project.name}-{name}")}
name = "{name}"
kind = "python"
command = {python}
args = {json.dumps(args)}
cwd = "."
debug-adapter = "debugpy"
params = {{ command = {python}, interpreter = {python}, mode = "{mode}", {mode} = "{target}" }}
"""


def main() -> None:
    projects = sorted(
        path.parent
        for group in ("frameworks", "sdks")
        for path in (ROOT / group).glob("*/pyproject.toml")
    )
    missing = [p for p in projects if not (p / PYTHON).is_file()]
    if missing:
        for project in missing:
            print(f"请先在 {project.relative_to(ROOT)} 执行 uv sync --locked")
        raise SystemExit(1)

    # 把子项目分别附加到当前仓库，让编辑器按项目加载解释器和语言服务。
    members = [".", *(p.relative_to(ROOT).as_posix() for p in projects)]
    workspace = {"version": 1, "name": ROOT.name, "projects": members}
    create(ROOT, "workspace.json", json.dumps(workspace, ensure_ascii=False, indent=2) + "\n")
    dependencies = "".join(f"{quote(str(p))} = [{quote(str(ROOT))}]\n" for p in projects)
    create(
        ROOT,
        "settings.toml",
        '[languages.python]\ninterpreter = ""\n\n[projectStructure.memberDependencies]\n' + dependencies,
    )

    for project in projects:
        python = quote(str(project / PYTHON))
        create(project, "settings.toml", f"[languages.python]\ninterpreter = {python}\n")
        entries = ("framework", "preset", "demo") if project.parent.name == "frameworks" else ("main",)
        create(project, "run.local.toml", "\n".join(run_config(project, entry) for entry in entries))


if __name__ == "__main__":
    main()
