from __future__ import annotations
import json
import re
from pathlib import Path
from datetime import datetime

from phases.stage2_sql.database import get_connection

REPORT_DIR = Path("data/eval")

#test set
TEST_SET : list[dict] = [
    # computational questions
    {
        "question": "How many orders breached the delivery SLA?",
        "kind": "computation",
        "gold_sql": "SELECT COUNT(*) FROM orders WHERE delivery_days > 5",
    },
    {
        "question": "How many orders were refunded in total?",
        "kind": "computation",
        "gold_sql": "SELECT COUNT(*) FROM orders WHERE status = 'refunded'",
    },
    {
        "question": "What is the total refunded amount across all refunds?",
        "kind": "computation",
        "gold_sql": "SELECT ROUND(SUM(amount)) FROM refunds",
    },
    # investigative steps
    {
        "question": "Why might refunds be high? Investigate across the data and explain.",
        "kind": "investigation",
        "gold_sql": None,
    },
    {
        "question": "Find the seller with the worst delivery performance and explain why.",
        "kind": "investigation",
        "gold_sql": None,
    }
]

def _gold_value(con, gold_sql: str) -> str:
    val = con.execute(gold_sql).fetchone()[0]
    if isinstance(val, float) and val.is_integer():
        val = int(val)
    return str(val)

def _has_number(answer: str, gold: str) -> bool:
    stripped = (answer or "").replace(",", "")
    return re.search(rf"(?<!\d){re.escape(gold)}(?!\d)", stripped) is not None

def run_stage1_rag(question: str)-> tuple[str, str]:
    from core.pipeline import query_document
    res = query_document(question=question, top_k=5, stream=False)
    return res.answer, 0

def run_stage2_sql(question: str)-> tuple[str, str]:
    from phases.stage2_sql.router import classify
    if classify(question) == "data":
        from phases.stage2_sql.text_to_sql import ask
        _sql, rows = ask(question)
        return str(rows), 1
    from core.pipeline import query_document
    return query_document(question=question, top_k=5, stream=False).answer, 0

def run_stage3_agent(question: str)-> tuple[str, str]:
    from phases.stage3_agent.agent import run_agent
    result = run_agent(question)
    n_lookups = sum(1 for step in result.steps if step.tool == "query_database")
    return result.answer, result.n_steps

SYSTEMS = {
    "RAG": run_stage1_rag,
    "Stage2": run_stage2_sql,
    "Stage3": run_stage3_agent,
}

def _passes(kind: str, gold: str, answer: str, n_lookups: int) -> bool:
    if kind == "computation":
        return _has_number(answer, gold)
    
    return n_lookups >= 2


def run_comparison(test_set: list[dict] | None = None, report_name : str| None = None) -> dict:
    test_set = test_set or TEST_SET
    con = get_connection()
    rows_out: list[dict] = []

    for item in test_set:
        q , kind = item["question"], item["kind"]
        gold = _gold_value(con, item["gold_sql"]) if item["gold_sql"] else None
        row : dict = {"question": q, "kind": kind, "gold": gold or ""}

        for sys_name , runner in SYSTEMS.items():
            try:
                answer, n_lookups = runner(q)
                ok = _passes(kind, gold, answer, n_lookups) 
            except Exception as e:
                answer, n_lookups, ok = f"ERROR: {e}", 0, False
            row[f"{sys_name }_pass"] = ok
            row[f"{sys_name}_lookups"] = n_lookups
        rows_out.append(row)
    con.close()

    n = len(rows_out)
    summary = {
        sys_name: round(sum(1 for r in rows_out if r[f"{sys_name}_pass"])/ n, 3)  if n else 0
        for sys_name in SYSTEMS
    }
    summary["n_questions"] = n

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    name = report_name or f"comparison_{datetime.now().strftime('%Y%m%d_%H%M%S')}"    
    csv_path = REPORT_DIR / f"{name}.csv"
    try:
        import pandas as pd
        pd.DataFrame(rows_out).to_csv(csv_path, index=False)
    except Exception:
        import csv
        with open(csv_path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=rows_out[0].keys())
            writer.writeheader()
            writer.writerows(rows_out)

    summary["report_path"] = str(csv_path)
    (REPORT_DIR / f"{name}.json").write_text(json.dumps(rows_out, indent=2))
    return {"scores": summary, "rows": rows_out, "report_path": str(csv_path)}

    
def _print_report(result: dict)-> None:
    rows = result["rows"]
    s = result["scores"]
    mark = {True: " PASS", False: " ·   "}

    print("\n" + "=" * 78)
    print("  CROSS-STAGE COMPARISON  ·  same questions, three stages")
    print("=" * 78)
    print(f"  {'QUESTION':54s}{'RAG':>7}{'Stage2':>8}{'Stage3':>8}")
    print("  " + "-" * 74)
    for r in rows:
        label = (r["question"][:50] + "…") if len(r["question"]) > 51 else r["question"]
        print(f"  {label:54s}"
              f"{mark[r['RAG_pass']]:>7}{mark[r['Stage2_pass']]:>8}{mark[r['Stage3_pass']]:>8}")
        print(f"  {'  (' + r['kind'] + (', gold=' + r['gold'] if r['gold'] else '') + ')':54s}"
              f"{r['RAG_lookups']:>7}{r['Stage2_lookups']:>8}{r['Stage3_lookups']:>8}"
              "   <- db lookups")
    print("  " + "-" * 74)
    print(f"  {'PASS RATE':54s}{s['RAG']:>7.2f}{s['Stage2']:>8.2f}{s['Stage3']:>8.2f}")
    print(f"\n  Report: {result['report_path']}")
    print("=" * 78)

if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()
    _print_report(run_comparison())