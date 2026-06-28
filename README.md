# DocuMind — Production RAG Engineer

Enterprise document assistant built across 4 phases.

## Quick Start

```bash
# 1. Install deps
pip install -r requirements.txt

# 2. Set env vars
cp .env.example .env
# Fill in OPENAI_API_KEY and PINECONE_API_KEY
# (Phase 2) also set REDIS_URL / CELERY_BROKER_URL — defaults to redis://localhost:6379/0

# 3. Run the UI
streamlit run ui/app.py
```

### Phase 2 — Async ingestion (optional)

With Redis + Celery running, the UI switches into **async mode**: uploads are
queued as background jobs and tracked live in the **Job Queue** tab instead of
blocking the page. Start both before launching Streamlit:

```bash
# Terminal 1 — message broker / result backend
redis-server

# Terminal 2 — ingestion worker
celery -A phases.phase2_async.worker worker --loglevel=info
```

If Redis isn't running, the app automatically falls back to synchronous
(Phase 1) ingestion — no config change needed.

## Architecture

```
documind/
├── core/               # Phase 1 — RAG pipeline
│   ├── ingestion.py    # PDF → chunks
│   ├── embeddings.py   # chunks → vectors
│   ├── vector_store.py # Pinecone CRUD
│   ├── retrieval.py    # similarity search
│   ├── generation.py   # LLM call + prompt template
│   └── pipeline.py     # end-to-end orchestrator
│
├── phases/
│   ├── phase2_async/   # Phase 2 — Celery + Redis async ingestion ✅
│   │   ├── worker.py       # Celery app config
│   │   ├── tasks.py        # ingest task (PDF → chunks → embed → upsert)
│   │   └── job_status.py   # submit job + poll status helpers
│   ├── phase3_hard/    # Week 8-11: guardrails, cache, eval, RAGAS (stub)
│   └── phase4_obs/     # Week 12: cost/latency dashboard (stub)
│
├── ui/
│   └── app.py          # Streamlit interface
│
├── data/               # Local PDF storage
├── tests/              # Unit tests per module
├── .env.example
└── requirements.txt
```

## Phase Status

| Phase | Weeks | Status |
|-------|-------|--------|
| 1 — Build Core | 1–5 | ✅ Active |
| 2 — Production Shape | 6–7 | ✅ Active — async ingestion (Celery + Redis) |
| 3 — Hardening | 8–11 | 🔲 Stub ready |
| 4 — Observability | 12 | 🔲 Stub ready |

## Component Choices

| Component | Choice | Why |
|-----------|--------|-----|
| Embedding | `text-embedding-3-small` | Fast, cheap, good English retrieval |
| Vector DB | Pinecone | Free tier, metadata filtering, managed |
| LLM | `gpt-4o-mini` | Cost-effective for dev; swap to gpt-4o for prod |
| Chunking | Fixed-size, 400 tok, 50 overlap | Debuggable baseline; revisit in Week 2 |
| Framework | Streamlit | Fastest path to a shareable demo UI |
