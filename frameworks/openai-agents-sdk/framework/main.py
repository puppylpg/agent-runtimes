"""从原始组件开始，逐轮执行模型和工具。"""

from shared.openai_agents_v0.cli import launch, print_lookup
from shared.deepseek_config import load_deepseek
from shared.openai_agents_v0.components import DeepSeekClient, create_model, order_tool

from .loop import run_loop


async def run(question: str) -> str:
    config = load_deepseek()
    print(f"[用户] {question}\n[手写循环] model={config.model}")
    async with DeepSeekClient(api_key=config.api_key, base_url=config.base_url, timeout=60.0) as client:
        model = create_model(client, config.model)
        answer = await run_loop(question, model, order_tool(print_lookup))
    return answer


if __name__ == "__main__":
    launch("OpenAI Agents SDK 组件与手写循环", run)
