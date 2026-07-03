from __future__ import annotations
import json
import os
from dataclasses import dataclass, field

from openai import OpenAI

from phases.stage2_sql.database import get_connection
from phases.stage2_sql.text_to_sql import SCHEMA

LLM_MODEL = "gpt-4o-mini"
MAX_STEPS = 8   #safety cap

SYSTEM_PROMPT = f""" 
You are DocuMind Agent, an analyst for the NorthMarket marketplace.
You answer questions by investigating across two sources:
  - company policy DOCUMENTS  -> use the search_documents tool
  - the marketplace DATABASE  -> use the query_database tool

How to work:
  1. Break the question into what you actually need to find out.
  2. Call tools to gather facts. You may call them several times, in any order,
     and use what one call returns to decide the next one.
  3. Combine documents and data when a question needs both (e.g. read the SLA
     from the policy, then count breaches in the database).
  4. If a SQL query errors or returns an implausible result, FIX it and retry.
  5. When you have enough evidence, write a clear final answer: state the
     numbers, and say whether each fact came from the policy or the database.

Database schema (DuckDB) for query_database:
{SCHEMA}
SQL rules: SELECT statements only; an SLA breach means delivery_days > 5;
for "last N days" use:  column >= today() - INTERVAL N DAY.
"""

TOOLS = [
    {
        "type": "function",
        "function":{
            "name": "search_documents",
            "description": (
                "Search the company policy/contract documents (RAG). "
                "Use this for what a policy SAYS or MEANS — refund windows, "
                "SLA definitions, onboarding rules, penalties."
            ),
            "parameters":{
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "natural-language search query for the documents."
                    }
                },
                "required": ["query"]
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_database",
            "description": (
                "Run a DuckDB SQL SELECT against the marketplace database and get "
                "rows back. Use this for exact numbers — counts, sums, averages, "
                "comparisons, trends over time."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "sql": {
                        "type": "string",
                        "description": (
                            "a single DuckDB SQL SELECT statement."
                        )
                    }
                },
                "required": ["sql"]
            },
        },
    },
]

def _tool_search_documents(query: str, top_k : int = 5) -> dict:
    from core.pipeline import query_document
    res = query_document(question =query, top_k=top_k, stream = False)
    sources = ";".join(
        f'{s.get("doc_name", "?")} p.{s.get("page_num", "?")}' for s in res.sources[:3]
    )
    return{"answer": res.answer, "sources": sources or "(no documnet found)"}

def _tool_query_database(sql: str) -> dict:
    con = get_connection()
    try:
        cur = con.execute(sql)
        columns = [d[0] for d in cur.description]
        rows = cur.fetchall()
        return {"columns": columns, "rows": rows[:50], "row_count": len(rows)}
    except Exception as e:
        return {"error": str(e)}
    finally:
        con.close()


@dataclass
class AgentStep:
    tool: str
    args: dict
    result : object

@dataclass
class AgentResult:
    answer : str
    steps: list[AgentStep] = field(default_factory=list)

    @property
    def n_steps(self)-> int:
        return len(self.steps)


#the agent loop


def run_agent(question: str, model : str= LLM_MODEL, max_steps: int = MAX_STEPS, top_k: int = 5) -> AgentResult:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise EnvironmentError("OPENAI_API_KEY not set in environment.")
    client = OpenAI(api_key= api_key)

    messages: list[dict] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]
    steps: list[AgentStep] = []

    for _ in range(max_steps):
        resp = client.chat.completions.create(
            model=model,
            temperature=0,
            messages=messages,
            tools=TOOLS,
            tool_choice="auto",
        )
        msg = resp.choices[0].message

        if not msg.tool_calls:
            return AgentResult(answer=msg.content or "", steps=steps)


        messages.append({
            "role": "assistant",
            "content": msg.content,
            "tool_calls": [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.function.name, "arguments": tc.function.arguments},
                }
                for tc in msg.tool_calls
            ],
        })

        for tc in msg.tool_calls:
            name = tc.function.name
            try:
                args= json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}

            if name == "search_documents":
                result = _tool_search_documents(args.get("query", ""), top_k=top_k)
            elif  name == "query_database":
                result = _tool_query_database(args.get("sql", ""))
            else:
                result = {"error": f"Unknown tool: {name}"} 

            steps.append(AgentStep(tool=name, args=args, result=result))
            messages.append({
                "role": "tool",
                "tool_call_id": tc.id,
                "content": json.dumps(result, default=str),
            })

    messages.append({
        "role": "user",
        "content": "Stop investigating and give your best final answer now, "
                   "based on what you've found so far.",
    })
    resp = client.chat.completions.create(model = model, temperature=0, messages=messages)
    return AgentResult(answer=resp.choices[0].message.content or "", steps=steps)


if __name__ == "__main__":
    import sys
    from dotenv import load_dotenv
    load_dotenv()

    questions = sys.argv[1:] or [
        "The policy defines a delivery SLA — how many orders actually breached it?",
        "Why might refunds be high? Investigate and explain.",
    ]
    for q in questions:
        print(f"\n{'=' * 70}\nQ: {q}\n{'=' * 70}")
        result = run_agent(q)
        for i, step in enumerate(result.steps, 1):
            detail = step.args.get("sql") or step.args.get("query") or ""
            print(f"  step {i}: {step.tool}({detail})")
        print(f"\nANSWER:\n{result.answer}")   
