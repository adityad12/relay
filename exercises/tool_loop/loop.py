"""Exercise: write the agent tool loop by hand (Lesson 2).

Protocol source: https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls

Fill in `run_agent`. Run the tests with:  python -m pytest exercises/tool_loop -v
"""
from typing import Any, Callable


def run_agent(
    client: Any,
    model: str,
    tools: list[dict],
    tool_functions: dict[str, Callable[..., str]],
    user_prompt: str,
    max_iterations: int = 10,
) -> str:
    """Run the loop until the model answers without calling a tool.

    Returns the final text. Raises RuntimeError if `max_iterations` model
    calls pass without a final answer.
    """
    messages = [
        {"role": "user", "content": user_prompt}
    ]

    for _ in range(max_iterations):
        response = client.messages.create(
            model=model,
            max_tokens=1024,
            tools=tools,
            messages=messages,
        )

        tool_calls = [b for b in response.content if b.type == "tool_use"]

        # If no tools were called, the model is done!
        if not tool_calls:
            return "".join(b.text for b in response.content if b.type == "text")

        # 1. Append assistant turn with content as-is
        messages.append({"role": "assistant", "content": response.content})

        # 2. Execute each tool and collect results
        tool_results = []
        for call in tool_calls:
            if call.name not in tool_functions:
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": call.id,
                    "content": f"Unknown tool: {call.name}",
                    "is_error": True,
                })
                continue

            try:
                out = tool_functions[call.name](**call.input)
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": call.id,
                    "content": str(out),
                })
            except Exception as e:
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": call.id,
                    "content": f"Error: {e}",
                    "is_error": True,
                })

        # 3. Append user turn with all tool results
        messages.append({"role": "user", "content": tool_results})

    raise RuntimeError(f"Agent exceeded {max_iterations} iterations without finishing.")
