import json
import re
from pathlib import Path
from datetime import datetime

from phases.stage2_sql.database import get_connection
from phases.stage3_agent.agent import run_agent

REPORT_DIR = Path("data/eval")

#test_set
TEST_SET: list[dict] = [
    #data questions 
     {
        "question": "How many orders breached the delivery SLA? Investigate and give the number.",
        "kind": "data",
        "gold_sql": "SELECT COUNT(*) FROM orders WHERE delivery_days > 5",
        "required_tools": {"query_database"},
    },
    {
        "question": "How many orders were refunded in total?",
        "kind": "data",
        "gold_sql": "SELECT COUNT(*) FROM orders WHERE status = 'refunded'",
        "required_tools": {"query_database"},
    },
    {
        "question": "How many sellers do we have on the marketplace?",
        "kind": "data",
        "gold_sql": "SELECT COUNT(*) FROM sellers",
        "required_tools": {"query_database"},
    },

    #cross query 
      {
        "question": "The policy defines a delivery SLA. Read it, then tell me how "
                    "many orders actually breached that SLA.",
        "kind": "cross_source",
        "gold_sql": "SELECT COUNT(*) FROM orders WHERE delivery_days > 5",
        "required_tools": {"search_documents", "query_database"},
    },
    {
        "question": "According to our policy what is the delivery SLA, and how many "
                    "orders missed it?",
        "kind": "cross_source",
        "gold_sql": "SELECT COUNT(*) FROM orders WHERE delivery_days > 5",
        "required_tools": {"search_documents", "query_database"},
    },

    #open eneded
     {
        "question": "Why might refunds be high? Investigate across the data and explain.",
        "kind": "why",
        "gold_sql": None,
        "required_tools": {"query_database"},
    },
    {
        "question": "Find the seller with the worst delivery performance and explain "
                    "why they are the worst.",
        "kind": "why",
        "gold_sql": None,
        "required_tools": {"query_database"},
    },
]

def _gold_value(con, gold_sql: str)->str:
    val = con.execute(gold_sql).fetchone()[0]
    if isinstance(val, float) and val.is_integer():
        val = int(val)
    return str(val)

def _answer_contains(answer: str, gold: str) -> bool:
    stripped = answer.replace(",","")
    return re.search(rf"(?<!\d){re.escape(gold)}(?!\d)", stripped) is not None

def  _tools_used(result)-> set[str]:
    return {step.tool for step in result.steps}

def _n_sql_errors(result)-> int:
    n=0
    for step in result.steps:
        if step.tool == "query_database" and isinstance(step.result, dict) \
                and "error" in step.result:
            n+=1
    return n

def run_agent_evaluation(test_set: list[dict] | None = None,
                         report_name: str | None = None) -> dict:
    test_set = test_set or TEST_SET
    con = get_connection()
    rows_out: list[dict] = []

    for item in test_set:
        q = item["question"]
        kind = item["kind"]
        required = item["required_tools"]
        gold_sql = item["gold_sql"]
        gold = _gold_value(con, gold_sql) if gold_sql else None

        try:
            result = run_agent(q)
            answer = result.answer
            used = _tools_used(result)
            n_steps = result.n_steps
            sql_errors = _n_sql_errors(result)
            error = ""
        except Exception as e:
            answer, used, n_steps, sql_errors, error = "", set(), 0, 0, str(e)

        answer_ok = _answer_contains(answer, gold) if gold else None
        tools_ok = required.issubset(used)
        multi_step = n_steps >= 2

        rows_out.append(
            {
            "question": q,
            "kind": kind,
            "gold": gold or "",
            "answer_ok": answer_ok,
            "required_tools": ",".join(sorted(required)),
            "tools_used": ",".join(sorted(used)),
            "tools_ok": tools_ok,
            "n_steps": n_steps,
            "multi_step": multi_step,
            "sql_errors_retried": sql_errors,
            "answer": answer[:300],
            "error": error,
            }
        )
    con.close()

    graded = [r for r in rows_out if r["answer_ok"] is not None]
    cross = [r for r in rows_out if r["kind"] == "cross_source"]
    why = [r for r in rows_out if r["kind"] == "why"]

    def frac(num, den):
        return round(num/ den, 3) if den else 0.0

    summary = {
        "answer_accuracy": frac(sum(1 for r in graded if r["answer_ok"]), len(graded)),
        "tool_use_accuracy": frac(sum(1 for r in rows_out if r["tools_ok"]), len(rows_out)),
        "cross_source_success": frac(
            sum(1 for r in cross if r["tools_ok"] and r["answer_ok"]), len(cross)),
        "investigation_depth_rate": frac(
            sum(1 for r in why if r["multi_step"]), len(why)),
        "avg_steps": round(sum(r["n_steps"] for r in rows_out) / len(rows_out), 2)
        if rows_out else 0.0,
        "total_sql_retries": sum(r["sql_errors_retried"] for r in rows_out),
        "n_questions": len(rows_out),
    }

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    name = report_name or f"agent_eval_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    csv_path = REPORT_DIR / f"{name}.csv"
    try:
        import pandas as pd
        pd.DataFrame(rows_out).to_csv(csv_path, index=False)
    except Exception :
        import csv
        with open(csv_path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows_out[0].keys()))
            w.writeheader()
            w.writerows(rows_out)

    summary["report_path"] = str(csv_path)
    (REPORT_DIR / f"{name}_summary.json").write_text(json.dumps(summary, indent=2))
    return {"scores": summary, "rows": rows_out, "report_path": str(csv_path)}

def _print_report(result: dict)-> None:
    s = result["scores"]
    print("\n" + "=" * 64)
    print("  STAGE 3 EVALUATION  ·  agentic investigation")
    print("=" * 64)
    for r in result["rows"]:
        ans = {True: "OK ", False: "XX ", None: "-- "}[r["answer_ok"]]
        tools = "OK" if r["tools_ok"] else "XX"
        print(f"\n[{r['kind']}]  {r['question']}")
        if r["gold"]:
            print(f"   answer [{ans}] gold={r['gold']}")
        print(f"   tools  [{tools}] need={r['required_tools']}  used={r['tools_used'] or '(none)'}")
        print(f"   steps: {r['n_steps']}   sql-retries: {r['sql_errors_retried']}")
        if r["error"]:
            print(f"   ERROR: {r['error']}")
    print("\n" + "-" * 64)
    print(f"  Answer accuracy          {s['answer_accuracy']:.2f}   (numeric questions)")
    print(f"  Tool-use accuracy        {s['tool_use_accuracy']:.2f}   (all questions)")
    print(f"  Cross-source success     {s['cross_source_success']:.2f}   (docs + data)")
    print(f"  Investigation depth      {s['investigation_depth_rate']:.2f}   (why questions, >=2 steps)")
    print(f"  Avg steps / question     {s['avg_steps']}")
    print(f"  SQL retries (self-fix)   {s['total_sql_retries']}")
    print(f"\n  Report: {result['report_path']}")
    print("=" * 64)

if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv()
    _print_report(run_agent_evaluation())
