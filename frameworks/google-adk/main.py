"""运行：uv run main.py [问题]；离线检查：uv run main.py --check。"""

import argparse
import asyncio
from contextlib import aclosing
import json
from pathlib import Path
import sys

from tools import SCENARIO

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "shared"))
from deepseek_config import DeepSeekConfig, load_deepseek


async def run(prompt: str, config: DeepSeekConfig) -> None:
    from agent import DeepSeekClient, run_order_agent

    print(f"[用户] {prompt}\n[Agent 已启动] model={config.model}")
    final_answer = None
    # 两个上下文按相反顺序退出。即使消费事件时抛出异常，aclosing 也会
    # 先关闭异步生成器、触发 Runner 的清理逻辑，然后再关闭网络客户端。
    async with (
        DeepSeekClient(
            api_key=config.api_key, base_url=config.base_url, timeout=60, max_retries=0,
        ) as client,
        aclosing(run_order_agent(prompt, config.model, client)) as events,
    ):
        async for event in events:
            if event.error_code:
                raise RuntimeError(f"{event.error_code}: {event.error_message}")
            # 这里只订阅事件并打印。Runner 已负责调度，若在此再次调用
            # get_order 就会让相同的工具请求执行两遍。
            for call in event.get_function_calls():
                print(f"[调用工具] {call.name} {json.dumps(call.args, ensure_ascii=False)}")
            for response in event.get_function_responses():
                print(f"[工具结果] {json.dumps(response.response, ensure_ascii=False)}")
            # 工具调用之前模型也可能输出说明文字，用 ADK 的事件标记筛选回答。
            if event.is_final_response() and event.content:
                # 不显示模型的 thought parts，只提取最终回答文本。
                final_answer = "".join(
                    part.text or ""
                    for part in event.content.parts or []
                    if not part.thought
                ).strip()
    if not final_answer:
        raise RuntimeError("Agent 已结束，但没有返回最终文本回答。")
    print(f"\n[最终回答]\n{final_answer}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Google ADK + DeepSeek 订单查询 Agent 示例")
    parser.add_argument("prompt", nargs="*", help="自定义问题；不传时查询两笔演示订单")
    parser.add_argument("--check", action="store_true", help="用模拟模型响应检查 ADK 和工具循环，无需 Key")
    args = parser.parse_args()
    if args.check:
        from checks import check

        asyncio.run(check())
        return

    prompt = " ".join(args.prompt).strip() or SCENARIO["defaultPrompt"]
    asyncio.run(run(prompt, load_deepseek()))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[已取消]", file=sys.stderr)
        sys.exit(130)
    except Exception as error:
        print(f"[失败] {error}", file=sys.stderr)
        sys.exit(1)
