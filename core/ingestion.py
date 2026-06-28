
from __future__ import annotations
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

import tiktoken
from pypdf import PdfReader


# ── Data models 4. This is actually the data structure that represents a chunk.──────────────────────────────────────────────────────────────

@dataclass
class Chunk:
    """One retrievable passage from a document."""
    text: str
    doc_name: str
    page_num: int          # 1-indexed
    chunk_index: int       # position within doc
    token_count: int
    # Phase 3: add `embedding: list[float] | None = None`
    metadata: dict = field(default_factory=dict)

    def to_pinecone_metadata(self) -> dict:  #dictionary that Pinecone can store.
        return {
            "text": self.text,
            "doc_name": self.doc_name,
            "page_num": self.page_num,
            "chunk_index": self.chunk_index,
            "token_count": self.token_count,
            **self.metadata,
        }


# ── PDF extraction 2. ────────────────────────────────────────────────────────────

def extract_text_from_pdf(pdf_path: str | Path) -> list[tuple[int, str]]:
    reader = PdfReader(str(pdf_path))  #Creates a PDF reader
    pages = []       #empty list 
    for i, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""   #extraction of text from page 
        text = _clean_text(text)
        if text.strip():    #for blank pages
            pages.append((i, text))
    return pages


def _clean_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
    text = re.sub(r"(\w)-\s+(\w)", r"\1\2", text)  # dehyphenate
    return text.strip()


# ── Chunking 3.─────────────────────────────────────────────────────────────────

_ENCODER = tiktoken.get_encoding("cl100k_base")  #This loads OpenAI's tokenizer.


def count_tokens(text: str) -> int:
    return len(_ENCODER.encode(text))


def chunk_pages(
    pages: list[tuple[int, str]],
    doc_name: str,
    chunk_size: int = 400,
    chunk_overlap: int = 50,
) -> list[Chunk]:
    # Flatten all pages into tokens, tracking page boundaries
    all_tokens: list[int] = []
    token_page_map: list[int] = []  # token_idx → page_num

    for page_num, text in pages:  #verey page in token
        tokens = _ENCODER.encode(text)   #convert text to tokens 
        all_tokens.extend(tokens)  #store tokens 
        token_page_map.extend([page_num] * len(tokens))  #Suppose Page 1 has 3 tokens:

    chunks: list[Chunk] = []  #prepare chunking 
    start = 0
    chunk_idx = 0

    while start < len(all_tokens):  #loop for token processing 
        end = min(start + chunk_size, len(all_tokens))  #Determine Chunk Boundary
        token_slice = all_tokens[start:end]  #Extract Tokens
        text = _ENCODER.decode(token_slice)  #Convert Tokens Back to Text
        page_num = token_page_map[start]   #Find Starting Page

        chunks.append(Chunk(
            text=text,
            doc_name=doc_name,
            page_num=page_num,
            chunk_index=chunk_idx,
            token_count=len(token_slice),
        ))

        chunk_idx += 1
        start += chunk_size - chunk_overlap  # slide with overlap

    return chunks


# ── Public API 1. ────────────────────────────────────────────────────────────────

def ingest_pdf(
    pdf_path: str | Path,
    chunk_size: int = 400,
    chunk_overlap: int = 50,
) -> list[Chunk]:
    pdf_path = Path(pdf_path)
    doc_name = pdf_path.stem

    pages = extract_text_from_pdf(pdf_path)
    if not pages:
        raise ValueError(f"No extractable text in {pdf_path.name}")

    chunks = chunk_pages(pages, doc_name, chunk_size, chunk_overlap)
    return chunks
