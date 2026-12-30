"""在独立的 v1 环境运行订单助手。"""

import argparse
import asyncio
import json
import sys

from openai_agents import codex

from agent import run_order_agent
from shared.deepseek_config import load_deepseek
from shared.orders import SCENARIO


def show_lookup(order_id: str, order: dict) -> None:
    print("[调用工具] get_order", json.dumps({"orderId": order_id}, ensure_ascii=False))
    print("[工具结果]", json.dumps(order, ensure_ascii=False), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="OpenAI Agents SDK v1 + DeepSeek 订单助手")
    parser.add_argument("prompt", nargs="*", help="自定义问题，默认查询两笔订单")
    parser.add_argument("--mock_llm", action="store_true", help="在本机模拟 Responses 服务，验证运行循环和工具，无需 API Key")
    args = parser.parse_args()
    if args.mock_llm:
        from checks import check_agent

        asyncio.run(check_agent())
        return

    config = load_deepseek()
    prompt = " ".join(args.prompt).strip() or SCENARIO["defaultPrompt"]
    print(f"[用户] {prompt}\n[Agents SDK v1] Codex Core={codex.codex_version()} model={config.model}", flush=True)
    try:
        result = asyncio.run(run_order_agent(prompt, config, show_lookup))
    except TimeoutError:
        raise RuntimeError("等待订单助手超过 120 秒。") from None
    except Exception as error:
        raise RuntimeError(str(error).replace(config.api_key, "[已隐藏]")) from None
    print(f"[模型响应] {len(result.usage.responses)} 次")
    print(f"\n[最终回答]\n{result.output_text}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as error:
        print(f"[失败] {error}", file=sys.stderr)
        sys.exit(1)
