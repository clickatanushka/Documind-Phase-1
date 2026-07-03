"""
phases/stage2_sql/text_to_sql.py
--------------------------------
Stage 2 — DocuMind+ (SQL + Tool Calling)  ·  Step 2: text-to-SQL.

Phase 1 built the marketplace database. RAG still can't COUNT or AGGREGATE it.
This module closes that gap: it takes a plain-English question, asks the LLM to
write a DuckDB SQL query against our schema, runs it, and returns the real rows.

    question -> LLM writes SQL -> run on marketplace.duckdb -> answer

Run it:   python -m phases.stage2_sql.text_to_sql
"""
from __future__ import annotations
import os

from openai import OpenAI

from phases.stage2_sql.database import get_connection

LLM_MODEL = "gpt-4o-mini"   # same model the RAG side uses (core/generation.py)

# The schema we let the model see. Keep it in sync with database.py.
SCHEMA = """
regions(region_id INT, region_name TEXT)
sellers(seller_id INT, seller_name TEXT, region_id INT)
orders(order_id INT, seller_id INT, order_date DATE, amount DOUBLE,
       delivery_days INT, status TEXT)        -- status: 'delivered' | 'refunded'
refunds(refund_id INT, order_id INT, refund_date DATE, amount DOUBLE, reason TEXT)
sla_policy(metric TEXT, threshold_days INT, description TEXT)
"""

SYSTEM_PROMPT = f"""You write SQL for a DuckDB database. Schema:
{SCHEMA}
Rules:
1. Return ONE SQL SELECT statement only. No prose, no markdown fences.
2. Use only the tables/columns above. An SLA breach means delivery_days > 5.
3. For "last N days" use: column >= today() - INTERVAL N DAY.
4. Do NOT add any date/time filter unless the question explicitly mentions a
   time period (e.g. "last month", "in 2024"). A plain "how many..." with no
   time period means ALL matching rows — never restrict by order_date.
"""


def question_to_sql(question: str, model: str = LLM_MODEL) -> str:
    """Ask the LLM to turn a natural-language question into a DuckDB SQL query."""
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise EnvironmentError("OPENAI_API_KEY not set in environment.")
    client = OpenAI(api_key=api_key)

    resp = client.chat.completions.create(
        model=model,
        temperature=0,  # deterministic SQL
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": question},
        ],
    )
    sql = resp.choices[0].message.content.strip()
    # Strip ```sql ... ``` fences if the model adds them anyway.
    if sql.startswith("```"):
        sql = sql.strip("`").removeprefix("sql").strip()
    return sql


def ask(question: str) -> tuple[str, list[tuple]]:
    """Full pipeline: question -> SQL -> executed rows."""
    sql = question_to_sql(question)
    con = get_connection()
    rows = con.execute(sql).fetchall()
    con.close()
    return sql, rows


# ── Step 3 (routing/UI) addition ──────────────────────────────────────────────
# ask() returns raw tuples; the Streamlit UI wants column names + a chartable
# shape, so this variant returns a pandas DataFrame instead.
def ask_df(question: str):
    """Like ask(), but returns the result as a pandas DataFrame (for the UI)."""
    sql = question_to_sql(question)
    con = get_connection()
    df = con.execute(sql).df()
    con.close()
    return sql, df


if __name__ == "__main__":
    import sys
    from dotenv import load_dotenv
    load_dotenv()  # standalone run: load OPENAI_API_KEY from .env

    # A question typed on the command line wins; otherwise run the demo pair
    # (the two questions the PDF says RAG could NOT answer).
    questions = sys.argv[1:] or [
        "How many refunds were processed in the last 30 days?",
        "Which seller had the most SLA breaches? Show seller name and the count.",
    ]
    for q in questions:
        sql, rows = ask(q)
        print(f"\nQ: {q}")
        print(f"SQL: {sql}")
        print(f"Answer: {rows}")