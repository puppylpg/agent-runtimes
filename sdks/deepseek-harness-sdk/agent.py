"""用 DeepSeek Harness 驱动一次订单问答。

Python SDK 启动并控制 dsh。模型决定调用什么工具，dsh 把调用交给本机的
MCP 服务执行。dsh 将查询结果发回模型，并把最终回答交给 Python 调用者。
"""

from contextlib import closing
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Event, Timer

from deepseek_harness import DeepSeekHarness, Notification

from shared.orders import SCENARIO

# dsh 把服务名 orders 与工具名 get_order 组合起来，避免多个服务中的同名工具发生冲突。
ORDER_TOOL = "mcp__orders__get_order"


def write_patch(path: Path) -> None:
    """仅修改本次启动使用的插件配置，让读者能看清工具从哪里接入执行循环。"""
    # sdk-minimal 自带 Shell 和图片读取。这个助手只需要一个只读订单工具。
    disabled = (
        "persistent-bash", "persistent-pwsh", "tool-fs", "mcp-resources",
        "session-log-deepseek", "plugin-package-inventory-deepseek", "llm-retry",
    )
    # dsh 用本项目的 Python 解释器启动订单 MCP 服务。这里的 stdio 只连接这两个进程，
    # Python SDK 与 dsh 另有一条管道传递会话请求和通知。
    mcp = {
        "id": "mcp-orders",
        "name": "@deepseek-ai/dsh-mcp-client",
        "config": {
            "serverName": "orders",
            "transport": "stdio",
            "command": sys.executable,
            "args": ["-m", "shared.order_mcp"],
            "failOnStartupError": True,
            "startupTimeoutMs": 15_000,
        },
    }
    # JSON 是 YAML 的子集，序列化后可直接传给 dsh 的 --patch。
    patch = [{"id": name, "disabled": True} for name in disabled]
    patch.append({"insert": [mcp]})
    path.write_text(json.dumps(patch, ensure_ascii=False, indent=2), encoding="utf-8")


def show_tool_event(notification: Notification) -> None:
    """从会话通知中提取调用参数和返回值。回调只展示过程，执行工作由 dsh 调度。"""
    if notification.method != "session.event":
        return
    event = notification.payload["event"]
    if event["type"] == "tool/call":
        data = event["data"]
        print(f"[调用工具] {data['name']} {data['arguments']}", flush=True)
    elif event["type"] == "tool/result":
        # 返回消息可以包含不同类型的内容块。订单工具把业务结果编码在文本块中。
        message = event["data"]["message"]
        text = "".join(part["text"] for part in message["content"] if part["type"] == "text")
        print(f"[工具结果] {text}", flush=True)


def run_order_agent(
    prompt: str, *, api_key: str, model: str, base_url: str,
    timeout: float = 180,
) -> str:
    """为这一次问答创建独立的工作目录和会话，完成后释放子进程与临时配置。"""
    with TemporaryDirectory(prefix="order-harness-") as tmp:
        root = Path(tmp)
        workspace = root / "workspace"
        workspace.mkdir()
        patch = root / "orders.patch.yml"
        write_patch(patch)
        instruction = SCENARIO["systemPrompt"] + f"\n本会话的 get_order 工具全名为 {ORDER_TOOL}。"
        # sdk-minimal 会加载 dsh-agent-loop。补丁只调整本次运行的插件和工具。
        # SDK 把地址与密钥放进子进程的环境，provider 和 model 通过 initialize 发送。
        harness = DeepSeekHarness(
            profile="sdk-minimal",
            patches=(str(patch),),
            dsh_home=str(root / "home"),
            cwd=str(workspace),
            env={"DSH_SYSTEM_PROMPT": instruction},
            provider="deepseek-official",
            api_key=api_key,
            model=model,
            base_url=base_url,
            max_tokens=4096,
            request_timeout_seconds=30,
        )
        # request_timeout_seconds 限制单次 SDK 请求。session.run 会同步等待会话空闲，
        # 一次提问又可能触发多轮模型请求，因此在问答阶段单独启动计时器。
        expired = Event()

        def stop_on_timeout() -> None:
            # 先记录超时原因，再关闭运行时，便于主线程区分主动超时和其他连接错误。
            expired.set()
            harness.close()

        # closing 在退出时调用 close()，包括会话初始化失败或用户按下 Ctrl+C 的情况。
        with closing(harness):
            # 第一次 start_session 才从 deepseek-harness-runtime-bin 启动配套的 dsh。
            session = harness.start_session()
            timer = Timer(timeout, stop_on_timeout)
            timer.start()
            try:
                # SDK 通过 JSON-RPC 提交一次 session/query。dsh 可以多次请求模型，
                # 按 tool_use_id 回填工具结果。回调只接收通知，等会话空闲后 run 才返回。
                result = session.run(prompt, on_notification=show_tool_event)
            except Exception as error:
                if expired.is_set():
                    raise TimeoutError(f"订单问答超过 {timeout:g} 秒，已停止 Harness。") from error
                raise
            finally:
                # cancel 阻止尚未开始的回调，join 等待可能正在执行的回调退出。
                timer.cancel()
                timer.join()

        # 计时器可能恰好在 run 返回时触发。等回调结束后再判断超时与任务状态。
        if expired.is_set():
            raise TimeoutError(f"订单问答超过 {timeout:g} 秒，已停止 Harness。")
        if result.finish_reason != "completed":
            raise RuntimeError(f"Harness 未正常完成任务（{result.finish_reason}），请检查 Key、模型名称和 Messages 端点。")
        if not result.final_response.strip():
            raise RuntimeError("Harness 结束时没有返回最终回答。")
        return result.final_response.strip()
