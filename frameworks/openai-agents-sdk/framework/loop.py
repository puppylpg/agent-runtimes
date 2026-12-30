"""只用模型和工具组件，自己决定何时调用工具、追加哪些消息、何时结束。"""

from agents import FunctionTool, ItemHelpers, Model, ModelTracing
from agents.tool_context import ToolContext

from shared.orders import SCENARIO
from shared.openai_agents_v0.components import model_settings


class CallLimitExceeded(RuntimeError):
    """用完允许的模型轮数，仍有工具调用需要处理。"""


async def run_loop(
    question: str, model: Model, tool: FunctionTool, *, max_turns: int = 6,
) -> str:
    # 每次提问独立保存历史。一次模型回复里可能有多个工具调用。
    history = ItemHelpers.input_to_new_input_list(question)
    seen_ids: set[str] = set()
    for _ in range(max_turns):
        # get_response 只请求一次模型。应用拿到整批调用，可以在下面决定如何执行和回填。
        # v1 示例使用 Agent.run，等它返回时，一轮问答中的多次模型请求已经结束。
        response = await model.get_response(
            system_instructions=SCENARIO["systemPrompt"],
            input=history,
            model_settings=model_settings(),
            tools=[tool],
            output_schema=None,
            handoffs=[],
            tracing=ModelTracing.DISABLED,
            previous_response_id=None,
            conversation_id=None,
            prompt=None,
        )
        calls = [item for item in response.output if item.type == "function_call"]
        if not calls:
            answer = "".join(ItemHelpers.extract_text(item) or "" for item in response.output)
            if not answer.strip():
                raise RuntimeError("模型没有返回工具调用或最终文本。")
            return answer.strip()

        # 必须保留模型刚才发出的调用，再追加每次工具执行的结果。只追加结果会丢失关联。
        history.extend(response.to_input_items())
        for call in calls:
            if call.name != tool.name:
                raise RuntimeError(f"模型请求了未注册的工具 {call.name}。")
            if not call.call_id or call.call_id in seen_ids:
                raise RuntimeError("工具调用 ID 缺失或重复。")
            seen_ids.add(call.call_id)
            context = ToolContext(
                context=None, tool_name=call.name, tool_call_id=call.call_id,
                tool_arguments=call.arguments, tool_call=call,
            )
            # SDK 解码并校验参数，执行本地 Python 函数。下一轮靠 call_id 区分同名调用。
            output = await tool.on_invoke_tool(context, call.arguments)
            history.append(ItemHelpers.tool_call_output_item(call, output))

    raise CallLimitExceeded(f"调用模型 {max_turns} 轮后仍未得到最终回答。")
