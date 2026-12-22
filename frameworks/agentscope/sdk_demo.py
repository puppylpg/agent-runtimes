"""业务消费者：不导入 AgentScope，使用自有订单 SDK 的配置/请求/结果接口。"""

import argparse
import asyncio
import sys

from shared.orders import load_scenario

from display import print_tool_event
from order_sdk import OrderAgentClient, OrderAgentConfig, OrderRequest, OrderResult


async def answer_order_question(question: str, config: OrderAgentConfig) -> OrderResult:
    # 在异步应用中直接 await 本函数即可。async with 负责初始化和释放模型连接。
    # 如需连续处理多个独立问题，可以在同一上下文内多次调用 client.ask()。
    async with OrderAgentClient(config, on_tool_event=print_tool_event) as client:
        return await client.ask(OrderRequest(question=question))


def main() -> None:
    parser = argparse.ArgumentParser(description="通过自有 order_sdk 调用订单 Agent 的业务示例")
    parser.add_argument("prompt", nargs="*", help="自定义订单问题；默认查询两笔演示订单")
    parser.add_argument("--check", action="store_true", help="离线验证 SDK、业务消费者与框架循环，不读取 Key 或请求模型")
    args = parser.parse_args()
    if args.check:
        from checks import check_sdk
        asyncio.run(check_sdk())
        return

    config = OrderAgentConfig.from_env()
    # 默认问题属于这个命令行示例。SDK 接收明确的 OrderRequest，也能给其他应用复用。
    question = " ".join(args.prompt).strip() or load_scenario(config.shared_dir)["defaultPrompt"]
    print(f"[用户] {question}\n[自有 SDK 已启动] model={config.model}")
    result = asyncio.run(answer_order_question(question, config))
    print(f"\n[最终回答]\n{result.answer}")
    print(f"[SDK 结果] 工具执行 {len(result.tool_calls)} 次，演示数据={result.is_demo}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[已取消]", file=sys.stderr)
        sys.exit(130)
    except Exception as error:
        print(f"[失败] {error}", file=sys.stderr)
        sys.exit(1)
