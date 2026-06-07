import sys, os, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from dotenv import load_dotenv
load_dotenv()

import streamlit as st

st.set_page_config(page_title="DocuMind", page_icon="🧠", layout="wide")

# ── env check ──────────────────────────────────────────────────────────────────
missing = [k for k in ["OPENAI_API_KEY", "PINECONE_API_KEY"] if not os.getenv(k)]
if missing:
    st.warning(f"Missing: {', '.join(missing)} — add to .env and restart.")

# ── sidebar ────────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("# DocuMind")
    chunk_size    = st.slider("Chunk size (tokens)",    100, 800, 400, 50)
    chunk_overlap = st.slider("Chunk overlap (tokens)",   0, 150,  50, 10)
    top_k         = st.slider("Top-k chunks",             1,  15,   5,  1)

# ── tabs ───────────────────────────────────────────────────────────────────────
tab_ask, tab_docs = st.tabs(["Ask", "Documents"])

# ── Ask ────────────────────────────────────────────────────────────────────────
with tab_ask:
    left, right = st.columns(2, gap="large")

    with left:
        st.markdown("**Upload**")
        uploaded = st.file_uploader("", type=["pdf"], label_visibility="collapsed")

        if uploaded and st.button("Ingest document", use_container_width=True):
            with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
                tmp.write(uploaded.read())
                tmp_path = tmp.name
            try:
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
            except Exception as e:
                st.error(e)

    with right:
        st.markdown("**Question**")
        question    = st.text_area("", placeholder="What is the refund policy?",
                                   height=110, label_visibility="collapsed")
        col1, col2  = st.columns([4, 1])
        show_chunks = col2.toggle("Sources", value=True)
        ask         = col1.button("Ask", use_container_width=True)

        if ask:
            if not question.strip():
                st.warning("Enter a question.")
            else:
                try:
                    from core.pipeline import query_document
                    gen, sources = query_document(question=question, top_k=top_k, stream=True)
                    st.markdown("**Answer**")
                    st.write_stream(gen)

                    if show_chunks and sources:
                        st.divider()
                        st.caption(f"SOURCES — {len(sources)} chunks")
                        for i, chunk in enumerate(sources, 1):
                            pct = int(chunk["score"] * 100)
                            st.markdown(
                                f"**#{i}** · `{chunk['doc_name']}` · p.{chunk['page_num']} · {pct}% match\n\n"
                                f"{chunk['text'][:350]}{'...' if len(chunk['text']) > 350 else ''}"
                            )
                    elif not sources:
                        st.caption("No chunks found — ingest a document first.")
                except Exception as e:
                    st.error(e)

# ── Documents ──────────────────────────────────────────────────────────────────
with tab_docs:
    st.markdown("**Indexed documents**")
    if st.button("Refresh"):
        st.rerun()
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