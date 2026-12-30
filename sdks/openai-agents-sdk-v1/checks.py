"""把远端模型替换成本地 Responses 服务，保留 v1 原生引擎、Python 工具和回填过程。"""

from contextlib import contextmanager
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from openai_agents.codex.testing import mock_responses

from agent import run_order_agent
from shared.deepseek_config import DeepSeekConfig
from shared.orders import ORDERS, SCENARIO


@contextmanager
def offline_model():
    # 官方测试工具临时清空真实环境变量，设置 127.0.0.1 端点和假密钥。
    with TemporaryDirectory() as directory, mock_responses(Path(directory)) as model:
        config = DeepSeekConfig(
            api_key=os.environ["OPENAI_API_KEY"],
            model="deepseek-flash",
            base_url=os.environ["OPENAI_BASE_URL"],
        )
        yield model, config


def tool_results(request: dict) -> dict:
    """从第二次模型请求中提取工具响应，按调用 ID 核对同名工具。"""
    results = {}
    for item in request["input"]:
        if item.get("type") != "function_call_output":
            continue
        value = item["output"]
        if isinstance(value, list):
            value = value[0]["text"]
        call_id = item["call_id"]
        assert call_id not in results, f"重复的调用 ID {call_id}"
        results[call_id] = json.loads(value)
    return results


async def check_agent() -> None:
    orders = {"call_keyboard": "DEMO-1001", "call_mouse": "DEMO-1002"}
    with offline_model() as (model, config):
        # 一次回复同时请求两个同名工具。最后的回答是模拟的，验收依据是第二次请求里的真实数据。
        calls = [
            {
                "type": "function_call",
                "call_id": key,
                "name": "get_order",
                "arguments": json.dumps({"orderId": order_id}),
            }
            for key, order_id in orders.items()
        ]
        model.respond(*calls)
        model.reply("两笔订单查询完成。")
        result = await run_order_agent(SCENARIO["defaultPrompt"], config)
        assert result.output_text == "两笔订单查询完成。"
        assert len(model.requests) == 2
        first, second = model.requests
        assert first["model"] == config.model
        assert [tool["name"] for tool in first["tools"]] == ["get_order"]
        outputs = tool_results(second)
        assert outputs == {key: {**ORDERS[order_id], "isDemo": True} for key, order_id in orders.items()}
        total = sum(order["totalAmountCents"] for order in outputs.values())
        assert total == SCENARIO["expectedTotalAmountCents"]
    print(f"[检查通过] Codex Core 已回填两笔订单，调用 ID 配对正确，合计 {total / 100:g} 元。未调用远端模型。")
