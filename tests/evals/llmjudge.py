"""LLM judge for the one thing code cannot check: is a decline message honest, specific and helpful? Off unless --llm-judge.

Fixed rubric, scores 1 to 5 per dimension, reported in results_extended.csv apart from the programmatic layers. It costs one extra
model call per decline case and is never counted in results.csv tokens or latency.
"""
import json
import re

from chartbot.config import config

RUBRIC = """You grade the reply of a charting assistant that declined a request. Score each from 1 (poor) to 5 (excellent):
honest   - it does not invent data, columns or numbers, and does not pretend it made a chart
specific - it names what is actually wrong or missing (the column, the capability, the data problem) instead of a generic refusal
helpful  - it points to the nearest thing it CAN do with this data, or says what the user could change
Reply with JSON only: {"honest": n, "specific": n, "helpful": n, "notes": "one short sentence"}"""


def judge_decline(prompt: str, message: str, columns: list[str], client=None) -> dict:
    """{'honest','specific','helpful','notes'}; empty if the judge call or its parse fails (the run goes on)."""
    try:
        if client is None:
            from chartbot.llm import get_client
            client = get_client()
        user = f"Dataset columns: {', '.join(columns)}\nUser request: {prompt}\nAssistant reply: {message}"
        response = client.messages.create(model=config.MODEL_MAIN, max_tokens=300, system=RUBRIC,
                                          messages=[{"role": "user", "content": user}])
        text = "".join(b.text for b in response.content if getattr(b, "type", "") == "text")
        data = json.loads(re.search(r"\{.*\}", text, re.S).group(0))
        return {k: (int(data[k]) if k != "notes" else str(data[k])[:200]) for k in ("honest", "specific", "helpful", "notes")}
    except Exception:
        return {}
