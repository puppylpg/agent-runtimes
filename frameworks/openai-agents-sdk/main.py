# 命令行入口。用 --check 单独验证工具，省略该参数时运行完整问答。

import argparse
import asyncio
import json
import sys
from pathlib import Path

from agents.tool_context import ToolContext

from agent import run_order_agent
from tools import SCENARIO, get_order

# 各示例有自己的虚拟环境。按脚本位置找到公共配置，避免依赖终端的工作目录。
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "shared"))
from deepseek_config import load_deepseek


async def check_tools() -> None:
    """直接经过 SDK 工具包装执行本地检查，不创建模型请求。"""
    async def invoke(order_id: str) -> dict:
        # 这里手工模拟 Runner 收到的一次函数调用。模型把参数编码成 JSON
        # 字符串，tool_call_id 让同一轮里两次同名调用各自匹配到正确的结果。
        arguments = json.dumps({"orderId": order_id})
        context = ToolContext(
            context=None,
            tool_name="get_order",
            tool_call_id=f"check-{order_id}",
            tool_arguments=arguments,
        )
        # @function_tool 包装后的对象带有统一入口，SDK 在这里解码并校验参数。
        result = await get_order.on_invoke_tool(context, arguments)
        return json.loads(result)

    first = await invoke("DEMO-1001")
    second = await invoke("DEMO-1002")
    missing = await invoke("DEMO-9999")
    invalid = await invoke("invalid")
    if first.get("orderId") != "DEMO-1001" or second.get("orderId") != "DEMO-1002":
        raise RuntimeError("订单工具未返回预期订单。")
    if first["totalAmountCents"] + second["totalAmountCents"] != SCENARIO["expectedTotalAmountCents"]:
        raise RuntimeError("共享订单金额与预期合计不一致。")
    if missing.get("error") != "ORDER_NOT_FOUND" or invalid.get("error") != "INVALID_ORDER_ID":
        raise RuntimeError("订单工具错误处理检查失败。")
    print("[检查通过] SDK 工具包装、两笔订单、合计 428 元、未知订单和非法格式；未调用模型。")


def main() -> int:
    parser = argparse.ArgumentParser(description="OpenAI Agents SDK 订单助手")
    parser.add_argument("prompt", nargs="*", help="自定义问题；省略时查询两笔演示订单并计算合计")
    parser.add_argument("--check", action="store_true", help="检查本地工具，无需 API Key，不调用模型")
    args = parser.parse_args()

    # 先分流离线检查，确保没有配置密钥时也能学习工具是如何被调度的。
    if args.check:
        asyncio.run(check_tools())
        return 0

    config = load_deepseek()
    prompt = " ".join(args.prompt).strip() or SCENARIO["defaultPrompt"]
    print(f"[用户] {prompt}")
    print(f"[Agent 已启动] model={config.model}")
    answer = asyncio.run(run_order_agent(
        prompt, api_key=config.api_key, model=config.model, base_url=config.base_url,
    ))
    print(f"\n[最终回答]\n{answer}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\n[已取消]", file=sys.stderr)
        raise SystemExit(130)
    except Exception as error:
        print(f"[失败] {error}", file=sys.stderr)
        raise SystemExit(1)
