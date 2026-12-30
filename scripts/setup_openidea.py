"""将仓库作为一个 OpenIDEA 项目打开，每个示例使用自己的 uv 环境。"""

import json
import os
from pathlib import Path

if __package__:
    from .project_support import PI_PROJECT, V1_PROJECT, include_project, python_projects
else:
    from project_support import PI_PROJECT, V1_PROJECT, include_project, python_projects

ROOT = Path(__file__).resolve().parents[1]
PYTHON = Path(".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python")
MOVED_SDKS = {"sdks/agentscope", "sdks/google-adk", "sdks/openai-agents-sdk-v0"}


def quote(value: str) -> str:
    # TOML 基本字符串也支持这里用到的 JSON 路径转义。
    return json.dumps(value, ensure_ascii=False)


def configure(name: str, content: str, *, previous: list[str]) -> None:
    """仅自动迁移与旧脚本输出完全相同的文件，保留用户自己的配置。"""
    path = ROOT / ".openidea" / name
    if path.exists():
        current = path.read_text(encoding="utf-8")
        if current == content:
            return
        if not current or current not in previous or path.is_symlink():
            print("保留已有文件，请手动核对", path.relative_to(ROOT))
            return
        path.write_text(content, encoding="utf-8")
        print("已迁移", path.relative_to(ROOT))
    else:
        with path.open("x", encoding="utf-8") as file:
            file.write(content)
        print("已创建", path.relative_to(ROOT))


def run_config(project: Path, name: str) -> str:
    # 配置都属于仓库根项目，工作目录、模块搜索路径和解释器仍按子目录选择。
    python = quote(str(project / PYTHON))
    if name == "main":
        mode, target, args = "script", "main.py", ["main.py"]
    else:
        mode, target, args = "module", f"{name}.main", ["-m", f"{name}.main"]
    return f"""[[configurations]]
id = {quote(f"user:{project.name}-{name}")}
name = {quote(f"{project.name} / {name}")}
kind = "python"
command = {python}
args = {json.dumps(args)}
cwd = {quote(project.relative_to(ROOT).as_posix())}
debug-adapter = "debugpy"
params = {{ command = {python}, interpreter = {python}, mode = "{mode}", {mode} = "{target}" }}
"""


def run_configs(projects: list[Path], *, legacy_entry: str = "") -> str:
    configs = []
    framework_entries = ("framework", legacy_entry, "demo") if legacy_entry else ("framework", "demo")
    for project in projects:
        entries = framework_entries if project.parent.name == "frameworks" else ("main",)
        configs.extend(run_config(project, entry) for entry in entries)
    return "\n".join(configs)


def workspace(members: list[str]) -> str:
    data = {"version": 1, "name": ROOT.name, "projects": members}
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def main() -> None:
    projects = [p for p in python_projects(ROOT) if include_project(p.relative_to(ROOT).as_posix())]
    missing = [p for p in projects if not (p / PYTHON).is_file()]
    if missing:
        for project in missing:
            print(f"请先在 {project.relative_to(ROOT)} 执行 uv sync --locked")
        raise SystemExit(1)

    # 唯一的工作区成员是仓库自身。状态栏可从当前文件向上查找最近的 .venv。
    (ROOT / ".openidea").mkdir(exist_ok=True)
    settings = '[languages.python]\ninterpreter = ""\n'

    # SDK 迁移前，框架的第三个入口是 sdk.main，更早的配置使用 preset.main。
    # 保留 Pi 和 v1 加入之前的完整输出作为匹配模板，避免覆盖用户手改的配置。
    versions = [projects]
    old_runs = []
    for addition in (ROOT / PI_PROJECT, ROOT / V1_PROJECT):
        if addition in versions[-1]:
            previous = [p for p in versions[-1] if p != addition]
            versions.append(previous)
            old_runs.append(run_configs(previous))
    old_workspaces = []
    old_settings = []
    for group in versions:
        previous = [p for p in group if p.relative_to(ROOT).as_posix() not in MOVED_SDKS]
        old_workspaces.append(workspace([".", *(p.relative_to(ROOT).as_posix() for p in previous)]))
        dependencies = "".join(f"{quote(str(p))} = [{quote(str(ROOT))}]\n" for p in previous)
        old_settings.append(settings + "\n[projectStructure.memberDependencies]\n" + dependencies)
        for entry in ("sdk", "preset"):
            old_runs.append(run_configs(previous, legacy_entry=entry))

    configure("workspace.json", workspace(["."]), previous=old_workspaces)
    configure("settings.toml", settings, previous=old_settings)

    # OpenIDEA 合并加载 run.toml 和个人的 run.local.toml。原有个人入口保持不变。
    configure("run.toml", run_configs(projects), previous=old_runs)


if __name__ == "__main__":
    main()
