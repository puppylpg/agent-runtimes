# 用 OpenIDEA 调试 Python 示例

在 OpenIDEA 中打开仓库根目录 `agent-runtimes/`，就可以切换各个子项目的入口。

**每个 Python 子项目都有自己的 uv 环境，同一子项目的多个入口共用它。** 例如，AgentScope 的三个入口都用 `frameworks/agentscope/.venv/bin/python`。OpenAI Agents SDK v0 与 v1 使用同名发行包 `openai-agents`，两个子项目分别锁定版本，调试时也各用自己的解释器。

## 生成运行配置

先[批量安装 Python 依赖](./running.md#批量安装-python-依赖)。如果当前平台支持的子项目都已有虚拟环境，只需在仓库根目录运行下面一条命令。

```bash
python3 scripts/setup_openidea.py
```

[配置脚本](../scripts/setup_openidea.py) 在根目录的 `.openidea/run.toml` 里生成 13 个 Run/Debug 配置（跳过 v1 时为 12 个）。每个配置分别指定工作目录和解释器。[根目录的 pyproject.toml](../pyproject.toml) 为各示例指定独立的依赖搜索路径，方便在同一个项目里阅读和调试代码。

**默认运行会请求真实模型并计费。** 离线调试时，在 `Run → Edit Configurations…` 的 Arguments 中填入 `--check`。调用真实模型前，先让 IDE 继承 [DeepSeek 环境变量](./running.md#配置-deepseek)。

## 从哪里打断点

以 [AgentScope](../frameworks/agentscope/) 为例。展开 `frameworks/agentscope/`，在运行菜单切换以下配置。

| 配置 | 观察什么 |
| --- | --- |
| `agentscope / framework` | 在 [`run_loop()`](../frameworks/agentscope/framework/loop.py#L50) 的 `reply = await model(...)` 打断点。第二次停下时，在 `history` 里检查两个工具调用和两份结果怎样按 ID 配对。 |
| `agentscope / sdk` | 在 [`agent.reply()`](../frameworks/agentscope/sdk/agent.py) 前后对照，看看框架把哪些步骤收进了这一次调用。 |
| `agentscope / demo` | 从[业务方](../frameworks/agentscope/demo/main.py)跟进 [`OrderAgentClient.ask()`](../frameworks/agentscope/custom_sdk/client.py)，最后回到手写循环。`custom_sdk/` 是库，从 `demo/` 启动调试。 |

OpenAI Agents SDK v0 和 Google ADK 也用这三个入口。顶层 [sdks/](../sdks/) 中的项目选择各自的 `main`。

## 手动配置一个入口

只想手动配置一个入口时，可以直接在 `Run → Edit Configurations…` 新建 Python 配置。以打开整个仓库、调试 AgentScope 为例。

| 配置项 | 填写内容 |
| --- | --- |
| Working directory | `frameworks/agentscope` |
| Interpreter | 选子项目的 `.venv/bin/python`（Windows 下为 `.venv/Scripts/python.exe`），也可以在 `Custom command` 里填同一路径 |
| Execute | `Module` |
| Module | `framework.main`、`sdk.main` 或 `demo.main`，填其中一个 |
| Arguments | `--check` |

用模块名启动可让 Python 从子项目根目录找到相邻的包。切换到 OpenAI Agents SDK v0 或 Google ADK 时，相应调整工作目录和虚拟环境。旧的 `main.py` 脚本入口仍会转到内置循环。

要单独调试根目录的 `shared/` 模块，可在根目录执行 `uv venv --python 3.12`，再运行 `uv pip install --python .venv/bin/python -e '.[mcp]'`。已有根环境时跳过创建步骤。

## 从旧版升级

重新执行 `python3 scripts/setup_openidea.py`，再重新打开仓库。脚本会更新与旧版输出完全一致的工作区、解释器和运行配置，保留手动修改过的文件和个人的 `run.local.toml`。如果自己配过内置循环的入口，请将模块名改为 `sdk.main`。
