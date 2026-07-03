"""
phases/stage2_sql/router.py
---------------------------
Stage 2 — DocuMind+ (SQL + Tool Calling)  ·  Step 3: routing.

Phase 2 added text-to-SQL. But the user shouldn't have to know whether their
question is about DOCUMENTS or DATA. This module is the router: it asks the LLM
to classify the question, so DocuMind can send it to the right tool.

    "What does the SLA policy say?"   -> docs  (RAG)
    "Which sellers breached the SLA?" -> data  (SQL)

RAG is now one tool among several, not the whole system.
"""
from __future__ import annotations
import os

from openai import OpenAI

LLM_MODEL = "gpt-4o-mini"

ROUTER_PROMPT = """Classify the user's question into exactly one word:
- "data"  if it needs counts, sums, averages, comparisons, or specific numbers
          (e.g. how many, which seller, total revenue, trends over time).
- "docs"  if it asks what a policy/contract/document says or means.
Reply with only the single word: data or docs."""


def classify(question: str, model: str = LLM_MODEL) -> str:
    """Return 'data' or 'docs' for the given question."""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise EnvironmentError("OPENAI_API_KEY not set in environment.")
    client = OpenAI(api_key=api_key)

    resp = client.chat.completions.create(
        model=model,
        temperature=0,
        messages=[
            {"role": "system", "content": ROUTER_PROMPT},
            {"role": "user", "content": question},
        ],
    )
    answer = resp.choices[0].message.content.strip().lower()
    return "data" if "data" in answer else "docs"


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()
    for q in [
        "What does the SLA policy say about delivery?",
        "Which seller had the most SLA breaches?",
        "How many refunds in the last 30 days?",
        "What is our refund window for electronics?",
    ]:
        print(f"{classify(q):5s}  <-  {q}")