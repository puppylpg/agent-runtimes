"""DeepSeek Harness Python SDK 订单查询演示。"""

import argparse
import sys

from shared.deepseek_config import load_deepseek
from shared.orders import SCENARIO

from agent import run_order_agent


def main() -> None:
    parser = argparse.ArgumentParser(description="DeepSeek Harness SDK 订单助手（Python）")
    parser.add_argument("prompt", nargs="*", help="订单问题，默认查询两笔订单并合计")
    parser.add_argument("--mock_llm", action="store_true", help="模拟模型回复，实际运行 Harness 和 MCP 工具，无需 API Key")
    args = parser.parse_args()
    if args.mock_llm:
        # 这个分支自带临时端点和虚构凭据，仍会启动真实的 dsh 与订单工具进程。
        from checks import check_agent

        check_agent()
        return

    # 与其他项目共用 zsh 导出的环境变量。当前 Harness 使用 Messages 协议，
    # 传入配置中的 anthropic_base_url 后，运行时还会自行追加 /v1/messages。
    config = load_deepseek()
    prompt = " ".join(args.prompt).strip() or SCENARIO["defaultPrompt"]
    print(f"[用户] {prompt}\n[DeepSeek Harness] model={config.model}", flush=True)
    answer = run_order_agent(prompt, api_key=config.api_key, model=config.model, base_url=config.anthropic_base_url)
    print(f"\n[最终回答]\n{answer}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[已取消]", file=sys.stderr)
        sys.exit(130)
    except Exception as error:
        print(f"[失败] {error}", file=sys.stderr)
        sys.exit(1)
