# DocuMind — Production RAG Engineer

Enterprise document assistant built across 4 phases: a core RAG pipeline,
async ingestion, hardening (guardrails + semantic cache + automated eval),
and observability.

## Quick Start

```bash
# 1. Install deps
pip install -r requirements.txt

# 2. Set env vars
cp .env.example .env
# Fill in OPENAI_API_KEY and PINECONE_API_KEY
# (optional) REDIS_URL to enable Phase 2 async + Phase 3 cache

# 3. Run
streamlit run ui/app.py
```

### Optional: async + cache (Phase 2/3)

The semantic cache and background ingestion need Redis + a Celery worker:

```bash
redis-server                                         # broker / cache store
celery -A phases.phase2_async.worker worker --loglevel=info
```

## Architecture

```
documind/
├── core/               # Phase 1 — RAG pipeline
│   ├── ingestion.py    # PDF → chunks
│   ├── embeddings.py   # chunks → vectors
│   ├── vector_store.py # Pinecone CRUD + similarity search
│   ├── generation.py   # LLM call + prompt template
│   └── pipeline.py     # end-to-end orchestrator (guardrails + cache + eval)
│
├── phases/
│   ├── phase2_async/   # Celery + Redis background ingestion
│   ├── phase3_hard/    # guardrails, semantic cache, eval + RAGAS
│   │   ├── guardrails.py   # input/output safety + off-topic gate
│   │   ├── cache.py        # embedding-similarity answer cache
│   │   ├── evaluation.py   # per-query metrics + drift monitoring
│   │   └── ragas_eval.py   # RAGAS faithfulness/relevancy/precision/recall
│   └── phase4_obs/     # cost/latency dashboard (stub)
│
├── ui/
│   └── app.py          # Streamlit interface (Ask / Job Queue / Eval / Docs)
│
├── data/               # Local PDFs + generated eval reports & logs (gitignored)
├── tests/              # Unit tests per module
├── .env.example
└── requirements.txt
```

## Phase Status

| Phase | Weeks | Status |
|-------|-------|--------|
| 1 — Core RAG | 1–5 | ✅ Done |
| 2 — Async (Celery + Redis) | 6–7 | ✅ Done |
| 3 — Hardening (guardrails + cache + eval) | 8–11 | ✅ Done |
| 4 — Observability | 12 | 🔲 Stub ready |

### Phase 3 — Hardening details

- **Guardrails** — block prompt injection on input; off-topic questions are
  refused when the best retrieval score is below threshold.
- **Semantic cache** — answers are cached by embedding similarity (not exact
  string match), backed by Redis. Cache entries store their retrieved
  **sources**, so cache hits return full context.
- **Evaluation** — every query logs faithfulness / retrieval score / latency,
  with drift monitoring. RAGAS runs faithfulness, answer relevancy, context
  precision, and context recall over an uploaded test set. Evaluation bypasses
  the cache so it always measures real retrieval.

## Component Choices

| Component | Choice | Why |
|-----------|--------|-----|
| Embedding | `text-embedding-3-small` | Fast, cheap, good English retrieval |
| Vector DB | Pinecone | Free tier, metadata filtering, managed |
| LLM | `gpt-4o-mini` | Cost-effective for dev; swap to gpt-4o for prod |
| Chunking | Fixed-size, 400 tok, 50 overlap | Debuggable baseline; revisit in Week 2 |
| Framework | Streamlit | Fastest path to a shareable demo UI |
