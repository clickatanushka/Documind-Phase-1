"""
phases/stage2_sql/sql_eval.py
-----------------------------
Stage 2 — DocuMind+ (SQL + Tool Calling)  ·  Evaluation.

Stage 1 used RAGAS because RAG answers are open-ended text — there is no single
correct string, so it needs an LLM judge (faithfulness, relevancy, ...).

Stage 2 is the opposite. The marketplace DB is seeded and deterministic
(database.build_database, seed=42), so every question has ONE objectively
correct answer. That means we can grade correctness EXACTLY and for free — no
LLM judge needed. This is how the real text-to-SQL benchmarks (Spider, BIRD)
score: run the model's SQL, run a hand-written GOLD SQL, compare result sets.

We measure three things across the two LLM components of Stage 2:

  1. Router accuracy      — does router.classify() send the question to the
                            right tool (data vs docs)?                [router.py]
  2. Execution accuracy   — does text_to_sql produce SQL whose RESULT matches
     (EX)                   the gold query's result?              [text_to_sql.py]
  3. Valid-SQL rate       — does the generated SQL even run without error?
                            (separates "wrong answer" from "broken SQL")

Run it:   python -m phases.stage2_sql.sql_eval
"""
from __future__ import annotations
import json
from pathlib import Path
from datetime import datetime

from phases.stage2_sql.database import get_connection
from phases.stage2_sql.router import classify
from phases.stage2_sql.text_to_sql import question_to_sql

REPORT_DIR = Path("data/eval")

# ── Test set ──────────────────────────────────────────────────────────────────
# Each item: the question, the route it SHOULD take, and (for data questions) a
# hand-written GOLD SQL whose result is the source of truth. docs questions have
# gold_sql=None — we only check that the router sends them to RAG, not SQL.
#
# Gold SQL must obey the same rules text_to_sql.py tells the model:
#   - SLA breach  => delivery_days > 5
#   - "last N days" => column >= today() - INTERVAL N DAY
TEST_SET: list[dict] = [
    # ── data questions (router -> SQL, graded on execution accuracy) ──────────
    {
        "question": "How many sellers are there?",
        "route": "data",
        "gold_sql": "SELECT COUNT(*) FROM sellers",
    },
    {
        "question": "How many regions do we operate in?",
        "route": "data",
        "gold_sql": "SELECT COUNT(*) FROM regions",
    },
    {
        "question": "How many orders are there in total?",
        "route": "data",
        "gold_sql": "SELECT COUNT(*) FROM orders",
    },
    {
        "question": "How many orders breached the delivery SLA?",
        "route": "data",
        "gold_sql": "SELECT COUNT(*) FROM orders WHERE delivery_days > 5",
    },
    {
        "question": "How many orders were refunded?",
        "route": "data",
        "gold_sql": "SELECT COUNT(*) FROM orders WHERE status = 'refunded'",
    },
    {
        "question": "How many refunds were processed in the last 30 days?",
        "route": "data",
        "gold_sql": "SELECT COUNT(*) FROM refunds "
                    "WHERE refund_date >= today() - INTERVAL 30 DAY",
    },
    {
        "question": "What is the total value of all orders?",
        "route": "data",
        "gold_sql": "SELECT SUM(amount) FROM orders",
    },
    {
        "question": "What is the total refunded amount?",
        "route": "data",
        "gold_sql": "SELECT SUM(amount) FROM refunds",
    },
    {
        "question": "What is the average delivery time in days?",
        "route": "data",
        "gold_sql": "SELECT AVG(delivery_days) FROM orders",
    },
    {
        "question": "Which seller had the most SLA breaches? "
                    "Show the seller name and the count.",
        "route": "data",
        "gold_sql": "SELECT s.seller_name, COUNT(*) AS breaches "
                    "FROM orders o JOIN sellers s ON o.seller_id = s.seller_id "
                    "WHERE o.delivery_days > 5 "
                    "GROUP BY s.seller_name ORDER BY breaches DESC LIMIT 1",
    },
    # ── docs questions (router -> RAG; no SQL is graded) ──────────────────────
    {
        "question": "What does the SLA policy say about delivery times?",
        "route": "docs", "gold_sql": None,
    },
    {
        "question": "What is our refund window according to the policy?",
        "route": "docs", "gold_sql": None,
    },
    {
        "question": "Explain the seller onboarding requirements in the policy.",
        "route": "docs", "gold_sql": None,
    },
    {
        "question": "What are the penalties for late delivery per the contract?",
        "route": "docs", "gold_sql": None,
    },
]


def _normalise(rows: list[tuple]) -> list[tuple]:
    """Make two result sets comparable: round floats, stringify cells, sort rows.

    Two different SQL queries can be equally correct (different column order,
    aliases, ORDER BY), so we compare VALUES as an unordered multiset, not text.
    """
    out = []
    for row in rows:
        cells = []
        for c in row:
            if isinstance(c, float):
                cells.append(round(c, 2))
            else:
                cells.append(str(c))
        out.append(tuple(cells))
    return sorted(out, key=lambda r: tuple(str(x) for x in r))


def run_sql_evaluation(test_set: list[dict] | None = None,
                       report_name: str | None = None) -> dict:
    """Evaluate the Stage 2 router + text-to-SQL pipeline. Returns a summary dict."""
    test_set = test_set or TEST_SET
    con = get_connection()
    rows_out: list[dict] = []

    for item in test_set:
        q = item["question"]
        expected_route = item["route"]
        gold_sql = item["gold_sql"]

        # 1. Router
        try:
            predicted_route = classify(q)
        except Exception as e:
            predicted_route = f"ERROR: {e}"
        route_ok = (predicted_route == expected_route)

        gen_sql = ""
        exec_ok = None     # None for docs questions (no SQL expected)
        ex_match = None
        if gold_sql is not None:
            # 2. Generate SQL
            try:
                gen_sql = question_to_sql(q)
            except Exception as e:
                gen_sql = f"ERROR: {e}"

            # 3. Valid-SQL rate + execution accuracy
            try:
                got = con.execute(gen_sql).fetchall()
                exec_ok = True
            except Exception:
                got = None
                exec_ok = False

            if exec_ok:
                expected = con.execute(gold_sql).fetchall()
                ex_match = (_normalise(got) == _normalise(expected))
            else:
                ex_match = False

        rows_out.append({
            "question": q,
            "expected_route": expected_route,
            "predicted_route": predicted_route,
            "route_ok": route_ok,
            "gold_sql": gold_sql or "",
            "generated_sql": gen_sql,
            "exec_ok": exec_ok,
            "ex_match": ex_match,
        })

    con.close()

    # ── aggregate ─────────────────────────────────────────────────────────────
    n_total = len(rows_out)
    n_route_ok = sum(1 for r in rows_out if r["route_ok"])
    data_rows = [r for r in rows_out if r["gold_sql"]]
    n_data = len(data_rows)
    n_exec_ok = sum(1 for r in data_rows if r["exec_ok"])
    n_ex_match = sum(1 for r in data_rows if r["ex_match"])

    summary = {
        "router_accuracy": round(n_route_ok / n_total, 3) if n_total else 0.0,
        "sql_execution_accuracy": round(n_ex_match / n_data, 3) if n_data else 0.0,
        "valid_sql_rate": round(n_exec_ok / n_data, 3) if n_data else 0.0,
        "n_questions": n_total,
        "n_data_questions": n_data,
    }

    # ── write reports (same convention as RAGAS: CSV + summary JSON) ───────────
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    name = report_name or f"sql_eval_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    csv_path = REPORT_DIR / f"{name}.csv"
    try:
        import pandas as pd
        pd.DataFrame(rows_out).to_csv(csv_path, index=False)
    except Exception:
        # pandas should be present (text_to_sql.ask_df uses it), but degrade safely
        import csv
        with open(csv_path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows_out[0].keys()))
            w.writeheader()
            w.writerows(rows_out)

    summary["report_path"] = str(csv_path)
    (REPORT_DIR / f"{name}_summary.json").write_text(json.dumps(summary, indent=2))
    return {"scores": summary, "rows": rows_out, "report_path": str(csv_path)}


def _print_report(result: dict) -> None:
    s = result["scores"]
    print("\n" + "=" * 60)
    print("  STAGE 2 EVALUATION  ·  router + text-to-SQL")
    print("=" * 60)
    for r in result["rows"]:
        route = "OK " if r["route_ok"] else "XX "
        print(f"\n[route {route}] {r['question']}")
        print(f"   route: expected={r['expected_route']:4s} "
              f"got={r['predicted_route']}")
        if r["gold_sql"]:
            ex = "OK" if r["ex_match"] else ("RAN-WRONG" if r["exec_ok"] else "FAILED")
            print(f"   sql  [{ex}] {r['generated_sql']}")
    print("\n" + "-" * 60)
    print(f"  Router accuracy:        {s['router_accuracy']:.2f}  "
          f"({s['n_questions']} questions)")
    print(f"  SQL execution accuracy: {s['sql_execution_accuracy']:.2f}  "
          f"({s['n_data_questions']} data questions)")
    print(f"  Valid SQL rate:         {s['valid_sql_rate']:.2f}")
    print(f"\n  Report: {result['report_path']}")
    print("=" * 60)


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()  # standalone run: load OPENAI_API_KEY from .env
    _print_report(run_sql_evaluation())
