"""Run YOUR loop against the real API once the tests pass.

Setup: put ANTHROPIC_API_KEY=... in a gitignored `.env` (or set it in your shell).
Never paste the key into chat. This makes a real, billed API call.
"""
import os

import anthropic

from loop import run_agent

TOOLS = [{
    "name": "word_count",
    "description": "Count the words in a piece of text. Use for any word-count question.",
    "input_schema": {"type": "object", "properties": {"text": {"type": "string", "description": "The text to count"}}, "required": ["text"]},
}]

if __name__ == "__main__":
    client = anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from the environment
    answer = run_agent(
        client,
        os.environ.get("MODEL", "claude-sonnet-5-5"),
        TOOLS,
        {"word_count": lambda text: str(len(text.split()))},
        "How many words are in: 'the quick brown fox jumps over the lazy dog'?",
    )
    print(answer)
