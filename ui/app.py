# import sys, os, tempfile
# sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
# from dotenv import load_dotenv
# load_dotenv()

# import streamlit as st

# st.set_page_config(page_title="DocuMind", page_icon="🧠", layout="wide")

# st.markdown("""
# <style>
# @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500&display=swap');
# * { font-family: 'Inter', sans-serif; }
# .stApp { background: #0f0f0f; color: #d4d4d4; }
# section[data-testid="stSidebar"] { background: #0f0f0f; border-right: 1px solid #1e1e1e; }
# .block-container { padding-top: 2.5rem; }
# #MainMenu, footer, header { visibility: hidden; }
# .stTabs [data-baseweb="tab-list"] { background: transparent; border-bottom: 1px solid #1e1e1e; gap: 0; }
# .stTabs [data-baseweb="tab"] { background: transparent; color: #6b6b6b; border: none; padding: 8px 20px; font-size: 0.85rem; }
# .stTabs [aria-selected="true"] { color: #fff; border-bottom: 2px solid #fff; }
# .stTextArea textarea, .stTextInput input { background: #161616 !important; border: 1px solid #2a2a2a !important; border-radius: 6px !important; color: #d4d4d4 !important; }
# div[data-testid="stFileUploader"] { background: #161616; border: 1px dashed #2a2a2a; border-radius: 6px; }
# .stButton button { background: #1e1e1e; color: #d4d4d4; border: 1px solid #2a2a2a; border-radius: 6px; font-size: 0.85rem; font-weight: 500; padding: 6px 20px; }
# .stButton button:hover { background: #2a2a2a; color: #fff; }
# .stProgress > div > div > div { background: #fff; }
# hr { border-color: #1e1e1e; }
# .stat-row { display:flex; gap:1px; margin:16px 0; background:#1e1e1e; border-radius:6px; overflow:hidden; }
# .stat-box { flex:1; padding:16px 12px; text-align:center; background:#0f0f0f; }
# .stat-val { font-size:1.3rem; font-weight:600; color:#fff; font-family:'JetBrains Mono',monospace; }
# .stat-lbl { font-size:0.68rem; color:#6b6b6b; text-transform:uppercase; letter-spacing:0.08em; margin-top:3px; }
# .chunk-card { border:1px solid #1e1e1e; border-radius:6px; padding:14px 16px; margin-bottom:8px; background:#0f0f0f; }
# .chunk-meta { font-family:'JetBrains Mono',monospace; font-size:0.72rem; color:#6b6b6b; margin-bottom:8px; }
# .chunk-body { font-size:0.85rem; color:#a3a3a3; line-height:1.6; }
# .job-card { border:1px solid #1e1e1e; border-radius:6px; padding:14px 16px; margin-bottom:8px; background:#0f0f0f; }
# </style>
# """, unsafe_allow_html=True)


# # ── helpers ────────────────────────────────────────────────────────────────────
# def stat(items):
#     boxes = "".join(
#         f'<div class="stat-box"><div class="stat-val">{v}</div><div class="stat-lbl">{k}</div></div>'
#         for k, v in items.items()
#     )
#     return f'<div class="stat-row">{boxes}</div>'


# # ── env + phase detection ──────────────────────────────────────────────────────
# missing = [k for k in ["OPENAI_API_KEY", "PINECONE_API_KEY"] if not os.getenv(k)]
# if missing:
#     st.warning(f"Missing: {', '.join(missing)} — add to .env and restart.")

# from core.pipeline import async_available, phase3_available
# ASYNC  = async_available()    # Phase 2: Redis + Celery running
# P3     = phase3_available()   # Phase 3: guardrails + cache + eval active

# # ── sidebar ────────────────────────────────────────────────────────────────────
# with st.sidebar:
#     phase = "PHASE 3 · HARDENING" if P3 else "PHASE 2 · ASYNC" if ASYNC else "PHASE 1 · CORE"
#     st.markdown(f"# DocuMind\n`{phase}`")
#     chunk_size    = st.slider("Chunk size (tokens)",    100, 800, 400, 50)
#     chunk_overlap = st.slider("Chunk overlap (tokens)",   0, 150,  50, 10)
#     top_k         = st.slider("Top-k chunks",             1,  15,   5,  1)
#     st.divider()
#     st.markdown(f"""
# - ✅ Phase 1 — Core RAG
# - {'✅' if ASYNC else '🔲'} Phase 2 — Async
# - {'✅' if P3    else '🔲'} Phase 3 — Guardrails + cache + eval
# - 🔲 Phase 4 — Observability
# """)

# # ── session state ──────────────────────────────────────────────────────────────
# if "jobs" not in st.session_state:
#     st.session_state.jobs = []

# # auto-refresh in-flight jobs
# if ASYNC and st.session_state.jobs:
#     from core.pipeline import get_ingest_status
#     for j in st.session_state.jobs:
#         if j.get("state") not in ("SUCCESS", "FAILURE"):
#             s = get_ingest_status(j["job_id"])
#             j.update(state=s.state, step=s.step, pct=s.pct, result=s.result, error=s.error)

# tab_main, tab_jobs, tab_eval, tab_docs = st.tabs(["Ask", "Job Queue", "Eval & Metrics", "Documents"])


# # ═══════════════════════════════
# # ASK
# # ═══════════════════════════════
# with tab_main:
#     left, right = st.columns(2, gap="large")

#     with left:
#         st.markdown(f"**Upload** — {'⚡ Async' if ASYNC else '🔄 Sync'}")
#         uploaded = st.file_uploader("", type=["pdf"], label_visibility="collapsed")

#         if uploaded and st.button("Ingest document", use_container_width=True):
#             with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
#                 tmp.write(uploaded.read())
#                 tmp_path = tmp.name

#             if ASYNC:
#                 from core.pipeline import submit_ingest_job
#                 try:
#                     job_id = submit_ingest_job(tmp_path, chunk_size, chunk_overlap)
#                     st.success("Job submitted!")
#                     st.code(job_id)
#                     st.caption("→ Track in Job Queue tab")
#                     st.session_state.jobs.insert(0, {"job_id": job_id, "filename": uploaded.name,
#                                                      "state": "PENDING", "step": "Queued...", "pct": 0.0})
#                 except Exception as e:
#                     st.error(e)
#             else:
#                 from core.pipeline import ingest_document
#                 pb, cap = st.progress(0), st.empty()
#                 r = ingest_document(tmp_path, chunk_size, chunk_overlap,
#                                     lambda step, pct: (pb.progress(pct), cap.caption(step)))
#                 os.unlink(tmp_path)
#                 if r.status == "error":
#                     st.error(r.error)
#                 else:
#                     st.success(f"Ingested: {r.doc_name}")
#                     st.markdown(stat({"Chunks": r.chunk_count, "Pages": r.page_count, "Tokens": f"{r.total_tokens:,}"}), unsafe_allow_html=True)

#         elif not uploaded:
#             st.markdown(stat({"Chunk size": chunk_size, "Overlap": chunk_overlap, "Top-k": top_k}), unsafe_allow_html=True)

#     with right:
#         st.markdown(f"**Question**" + (" — `🛡️ guardrails on`" if P3 else ""))
#         question    = st.text_area("", placeholder="What is the refund policy?",
#                                    height=120, label_visibility="collapsed")
#         col1, col2  = st.columns([2, 1])
#         show_chunks = col2.toggle("Sources", value=True)
#         ask         = col1.button("Ask", use_container_width=True)

#         if ask:
#             if not question.strip():
#                 st.warning("Enter a question.")
#             else:
#                 try:
#                     from core.pipeline import query_document
#                     with st.spinner(""):
#                         gen, sources = query_document(question=question, top_k=top_k, stream=True)
#                     st.markdown("**Answer**")
#                     st.write_stream(gen)

#                     # ── NEW Phase 3: show cache stats after answer ─────────
#                     if P3:
#                         try:
#                             from phases.phase3_hard.cache import SemanticCache
#                             cs = SemanticCache().get_stats()
#                             if cs["total"] > 0:
#                                 st.caption(f"💾 Cache: {cs['hits']} hits / {cs['total']} queries · {cs['hit_rate']}% hit rate · p50: {cs['p50_ms']}ms")
#                         except Exception:
#                             pass

#                     if show_chunks and sources:
#                         st.divider()
#                         st.caption(f"SOURCES — {len(sources)} chunks")
#                         for i, c in enumerate(sources, 1):
#                             pct = int(c["score"] * 100)
#                             st.markdown(f"""<div class="chunk-card">
#                                 <div class="chunk-meta">#{i} · {c["doc_name"]} · p.{c["page_num"]} · {pct}% match</div>
#                                 <div class="chunk-body">{c["text"][:400]}{"…" if len(c["text"])>400 else ""}</div>
#                             </div>""", unsafe_allow_html=True)
#                     elif not sources:
#                         st.caption("No chunks found — ingest a document first.")
#                 except Exception as e:
#                     st.error(e)


# # ═══════════════════════════════
# # JOB QUEUE
# # ═══════════════════════════════
# with tab_jobs:
#     st.markdown("**Ingestion Job Queue**")
#     if not ASYNC:
#         st.info("Phase 2 feature — start Redis + Celery to enable.")
#         st.code("redis-server &\ncelery -A phases.phase2_async.worker worker --loglevel=info")
#     else:
#         if st.button("Refresh", key="rj"):
#             st.rerun()
#         jobs = st.session_state.jobs
#         if not jobs:
#             st.caption("No jobs yet.")
#         else:
#             for job in jobs:
#                 state = job.get("state", "PENDING")
#                 color = {"SUCCESS": "#4ade80", "FAILURE": "#f87171",
#                          "PROGRESS": "#facc15", "STARTED": "#facc15"}.get(state, "#6b6b6b")
#                 st.markdown(f"""<div class="job-card">
#                     <div style="display:flex;justify-content:space-between">
#                         <span>{job.get("filename","—")}</span>
#                         <span style="color:{color};font-weight:600">{state}</span>
#                     </div>
#                     <div style="color:#6b6b6b;font-size:0.75rem;margin-top:4px">{job["job_id"]}</div>
#                     <div style="color:#6b6b6b;font-size:0.8rem;margin-top:4px">{job.get("step","")}</div>
#                 </div>""", unsafe_allow_html=True)
#                 if state == "PROGRESS":
#                     st.progress(job.get("pct", 0))
#                 elif state == "SUCCESS" and job.get("result"):
#                     r = job["result"]
#                     st.markdown(stat({"Chunks": r.get("chunk_count","—"), "Pages": r.get("page_count","—"), "Tokens": f"{r.get('total_tokens',0):,}"}), unsafe_allow_html=True)
#                 elif state == "FAILURE":
#                     st.error(job.get("error",""))


# # ═══════════════════════════════
# # EVAL & METRICS  ← NEW Phase 3
# # ═══════════════════════════════
# with tab_eval:
#     st.markdown("**Evaluation & Drift Monitoring**")

#     if not P3:
#         st.info("Phase 3 feature — metrics appear here after your first query once Phase 3 is active.")
#     else:
#         if st.button("Refresh", key="re"):
#             st.rerun()
#         try:
#             from phases.phase3_hard.evaluation import get_metrics_summary, check_drift
#             s = get_metrics_summary()
#             if s["count"] == 0:
#                 st.caption("No queries logged yet — ask a question first.")
#             else:
#                 st.markdown(stat({
#                     "Queries":        s["count"],
#                     "Faithfulness":   s["avg_faithfulness"],
#                     "Retrieval":      s["avg_retrieval_score"],
#                     "Avg latency":    f"{s['avg_latency_ms']}ms",
#                     "p95 latency":    f"{s['p95_latency_ms']}ms",
#                     "Cache hit rate": f"{s['cache_hit_rate']}%",
#                 }), unsafe_allow_html=True)

#                 alerts = check_drift()
#                 if alerts:
#                     st.divider()
#                     st.caption("DRIFT ALERTS")
#                     for a in alerts:
#                         icon = "🔴" if a.severity == "critical" else "🟡"
#                         st.warning(f"{icon} **{a.metric}** dropped {a.drop_pct}% — was {a.baseline}, now {a.current}")
#                 else:
#                     st.success("No drift detected.")
#         except Exception as e:
#             st.error(e)

#         st.divider()
#         st.caption("RAGAS EVALUATION")
#         ragas_file = st.file_uploader("Upload test set (.json)", type=["json"], key="rf")
#         if ragas_file:
#             import json
#             data = json.load(ragas_file)
#             st.caption(f"{len(data)} pairs loaded")
#             if st.button("Run RAGAS"):
#                 with st.spinner("Running..."):
#                     try:
#                         from phases.phase3_hard.ragas_eval import build_test_set_from_pipeline, run_ragas_evaluation
#                         report = run_ragas_evaluation(build_test_set_from_pipeline(data, top_k=top_k))
#                         if "error" in report:
#                             st.error(report["error"])
#                         else:
#                             sc = report["scores"]
#                             st.markdown(stat({
#                                 "Faithfulness":      sc.get("faithfulness","—"),
#                                 "Relevancy":         sc.get("answer_relevancy","—"),
#                                 "Precision":         sc.get("context_precision","—"),
#                                 "Recall":            sc.get("context_recall","—"),
#                             }), unsafe_allow_html=True)
#                             st.caption(f"Report saved to: `{report.get('report_path','data/eval/')}`")
#                     except Exception as e:
#                         st.error(e)
#         st.caption('Format: [{"question":"...","ground_truth":"..."}]')


# # ═══════════════════════════════
# # DOCUMENTS
# # ═══════════════════════════════
# with tab_docs:
#     st.markdown("**Indexed documents**")
#     if st.button("Refresh", key="rdoc"):
#         st.rerun()
#     if not missing:
#         try:
#             from core.vector_store import list_indexed_documents, get_index_stats
#             s = get_index_stats()
#             st.markdown(stat({"Vectors": f"{s['total_vectors']:,}", "Dimensions": s["dimension"], "Metric": "cosine"}), unsafe_allow_html=True)
#             for doc in list_indexed_documents():
#                 c1, c2 = st.columns([6, 1])
#                 c1.markdown(f"`{doc}`")
#                 if c2.button("Remove", key=f"d_{doc}"):
#                     from core.pipeline import remove_document
#                     remove_document(doc)
#                     st.rerun()
#         except Exception as e:
#             st.error(e)
#     else:
#         st.caption("Add API keys to .env to see documents.")



import sys, os, tempfile, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dotenv import load_dotenv
load_dotenv()

import streamlit as st

st.set_page_config(page_title="DocuMind", page_icon="🧠", layout="wide")

# ── env + phase detection ──────────────────────────────────────────────────────
missing = [k for k in ["OPENAI_API_KEY", "PINECONE_API_KEY"] if not os.getenv(k)]
if missing:
    st.warning(f"Missing: {', '.join(missing)} — add to .env and restart.")

from core.pipeline import async_available, phase3_available
ASYNC = async_available()
P3    = phase3_available()

# ── sidebar ────────────────────────────────────────────────────────────────────
with st.sidebar:
    phase = "PHASE 3 · HARDENING" if P3 else "PHASE 2 · ASYNC" if ASYNC else "PHASE 1 · CORE"
    st.markdown(f"# DocuMind\n`{phase}`")
    chunk_size    = st.slider("Chunk size (tokens)",    100, 800, 400, 50)
    chunk_overlap = st.slider("Chunk overlap (tokens)",   0, 150,  50, 10)
    top_k         = st.slider("Top-k chunks",             1,  15,   5,  1)
    st.divider()
    st.markdown(f"""
- ✅ Phase 1 — Core RAG
- {'✅' if ASYNC else '🔲'} Phase 2 — Async
- {'✅' if P3    else '🔲'} Phase 3 — Guardrails + cache + eval
- 🔲 Phase 4 — Observability
""")

if "jobs" not in st.session_state:
    st.session_state.jobs = []

if ASYNC and st.session_state.jobs:
    from core.pipeline import get_ingest_status
    for j in st.session_state.jobs:
        if j.get("state") not in ("SUCCESS", "FAILURE"):
            s = get_ingest_status(j["job_id"])
            j.update(state=s.state, step=s.step, pct=s.pct, result=s.result, error=s.error)

tab_main, tab_jobs, tab_eval, tab_docs = st.tabs(["Ask", "Job Queue", "Eval & Metrics", "Documents"])


# ═══════════════════════════════
# ASK
# ═══════════════════════════════
with tab_main:
    left, right = st.columns(2, gap="large")

    with left:
        st.markdown(f"**Upload** — {'⚡ Async' if ASYNC else '🔄 Sync'}")
        uploaded = st.file_uploader("", type=["pdf"], label_visibility="collapsed")

        if uploaded and st.button("Ingest document", use_container_width=True):
            with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
                tmp.write(uploaded.read())
                tmp_path = tmp.name
            if ASYNC:
                from core.pipeline import submit_ingest_job
                try:
                    job_id = submit_ingest_job(tmp_path, chunk_size, chunk_overlap)
                    st.success("Job submitted!")
                    st.code(job_id)
                    st.caption("→ Track in Job Queue tab")
                    st.session_state.jobs.insert(0, {"job_id": job_id, "filename": uploaded.name,
                                                     "state": "PENDING", "step": "Queued...", "pct": 0.0})
                except Exception as e:
                    st.error(e)
            else:
                from core.pipeline import ingest_document
                pb, cap = st.progress(0), st.empty()
                r = ingest_document(tmp_path, chunk_size, chunk_overlap,
                                    lambda step, pct: (pb.progress(pct), cap.caption(step)))
                os.unlink(tmp_path)
                if r.status == "error":
                    st.error(r.error)
                else:
                    st.success(f"Ingested: {r.doc_name}")
                    st.caption(f"{r.chunk_count} chunks · {r.page_count} pages · {r.total_tokens:,} tokens")

        elif not uploaded:
            st.caption(f"Chunk size: {chunk_size} · Overlap: {chunk_overlap} · Top-k: {top_k}")

    with right:
        st.markdown("**Question**" + (" — `🛡️ guardrails on`" if P3 else ""))
        question    = st.text_area("", placeholder="What is the refund policy?",
                                   height=120, label_visibility="collapsed")
        col1, col2  = st.columns([2, 1])
        show_chunks = col2.toggle("Sources", value=True)
        ask         = col1.button("Ask", use_container_width=True)

        if ask:
            if not question.strip():
                st.warning("Enter a question.")
            else:
                try:
                    from core.pipeline import query_document
                    with st.spinner(""):
                        gen, sources = query_document(question=question, top_k=top_k, stream=True)
                    st.markdown("**Answer**")
                    st.write_stream(gen)

                    if P3:
                        try:
                            from phases.phase3_hard.cache import SemanticCache
                            cs = SemanticCache().get_stats()
                            if cs["total"] > 0:
                                st.caption(f"💾 Cache: {cs['hits']} hits / {cs['total']} · {cs['hit_rate']}% hit rate · p50: {cs['p50_ms']}ms")
                        except Exception:
                            pass

                    if show_chunks and sources:
                        st.divider()
                        st.caption(f"SOURCES — {len(sources)} chunks")
                        for i, c in enumerate(sources, 1):
                            pct = int(c["score"] * 100)
                            st.caption(f"#{i} · {c['doc_name']} · p.{c['page_num']} · {pct}% match")
                            st.markdown(c["text"][:400] + ("…" if len(c["text"]) > 400 else ""))
                            st.divider()
                    elif not sources:
                        st.caption("No chunks found — ingest a document first.")
                except Exception as e:
                    st.error(e)


# ═══════════════════════════════
# JOB QUEUE
# ═══════════════════════════════
with tab_jobs:
    st.markdown("**Ingestion Job Queue**")
    if not ASYNC:
        st.info("Phase 2 feature — start Redis + Celery to enable.")
        st.code("redis-server &\ncelery -A phases.phase2_async.worker worker --loglevel=info")
    else:
        if st.button("Refresh", key="rj"): st.rerun()
        jobs = st.session_state.jobs
        if not jobs:
            st.caption("No jobs yet.")
        else:
            for job in jobs:
                state = job.get("state", "PENDING")
                color = {"SUCCESS": "green", "FAILURE": "red",
                         "PROGRESS": "orange", "STARTED": "orange"}.get(state, "gray")
                st.markdown(f"**{job.get('filename','—')}** · :{color}[{state}]")
                st.caption(f"`{job['job_id']}` — {job.get('step','')}")
                if state == "PROGRESS":
                    st.progress(job.get("pct", 0))
                elif state == "SUCCESS" and job.get("result"):
                    r = job["result"]
                    st.caption(f"{r.get('chunk_count','—')} chunks · {r.get('page_count','—')} pages · {r.get('total_tokens',0):,} tokens")
                elif state == "FAILURE":
                    st.error(job.get("error", ""))
                st.divider()


# ═══════════════════════════════
# EVAL & METRICS
# ═══════════════════════════════
with tab_eval:
    st.markdown("**Evaluation & Drift Monitoring**")
    if not P3:
        st.info("Phase 3 feature — becomes active once Phase 3 modules are running.")
    else:
        if st.button("Refresh", key="re"): st.rerun()
        try:
            from phases.phase3_hard.evaluation import get_metrics_summary, check_drift
            s = get_metrics_summary()
            if s["count"] == 0:
                st.caption("No queries logged yet — ask a question first.")
            else:
                st.caption(f"Queries: {s['count']} · Faithfulness: {s['avg_faithfulness']} · Retrieval: {s['avg_retrieval_score']} · Avg latency: {s['avg_latency_ms']}ms · p95: {s['p95_latency_ms']}ms · Cache hit: {s['cache_hit_rate']}%")
                for a in check_drift():
                    icon = "🔴" if a.severity == "critical" else "🟡"
                    st.warning(f"{icon} **{a.metric}** dropped {a.drop_pct}% — was {a.baseline}, now {a.current}")
                if not check_drift():
                    st.success("No drift detected.")
        except Exception as e:
            st.error(e)

        st.divider()
        st.caption("RAGAS EVALUATION")
        ragas_file = st.file_uploader("Upload test set (.json)", type=["json"], key="rf")
        if ragas_file:
            data = json.load(ragas_file)
            st.caption(f"{len(data)} pairs loaded")
            if st.button("Run RAGAS"):
                with st.spinner("Running..."):
                    try:
                        from phases.phase3_hard.ragas_eval import build_test_set_from_pipeline, run_ragas_evaluation
                        report = run_ragas_evaluation(build_test_set_from_pipeline(data, top_k=top_k))
                        if "error" in report:
                            st.error(report["error"])
                        else:
                            sc = report["scores"]
                            st.caption(f"Faithfulness: {sc.get('faithfulness','—')} · Relevancy: {sc.get('answer_relevancy','—')} · Precision: {sc.get('context_precision','—')} · Recall: {sc.get('context_recall','—')}")
                            st.caption(f"Report: `{report.get('report_path','data/eval/')}`")
                    except Exception as e:
                        st.error(e)
        st.caption('Format: [{"question":"...","ground_truth":"..."}]')


# ═══════════════════════════════
# DOCUMENTS
# ═══════════════════════════════
with tab_docs:
    st.markdown("**Indexed documents**")
    if st.button("Refresh", key="rdoc"): st.rerun()
    if not missing:
        try:
            from core.vector_store import list_indexed_documents, get_index_stats
            s = get_index_stats()
            st.caption(f"{s['total_vectors']:,} vectors · {s['dimension']} dims · cosine")
            for doc in list_indexed_documents():
                c1, c2 = st.columns([6, 1])
                c1.markdown(f"`{doc}`")
                if c2.button("Remove", key=f"d_{doc}"):
                    from core.pipeline import remove_document
                    remove_document(doc)
                    st.rerun()
        except Exception as e:
            st.error(e)
    else:
        st.caption("Add API keys to .env to see documents.")