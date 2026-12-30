"""用 OpenAI Agents SDK v0 的内置 Runner 查询订单。"""

from shared.openai_agents_v0.cli import launch, print_lookup
from shared.openai_agents_v0.components import DeepSeekClient, create_model
from shared.deepseek_config import load_deepseek

from agent import run_order_agent


async def run(question: str) -> str:
    config = load_deepseek()
    print(f"[用户] {question}\n[内置 Runner] model={config.model}")
    async with DeepSeekClient(api_key=config.api_key, base_url=config.base_url, timeout=60.0) as client:
        answer = await run_order_agent(question, create_model(client, config.model), print_lookup)
    return answer


def main() -> None:
    launch("OpenAI Agents SDK 内置循环", run)


if __name__ == "__main__":
    main()
