
from __future__ import annotations
import os
import time
from typing import TYPE_CHECKING

from openai import OpenAI

if TYPE_CHECKING:
    from core.ingestion import Chunk

EMBEDDING_MODEL = "text-embedding-3-small"
EMBEDDING_DIM   = 1536   #  Every chunk becomes a list containing 1536 floating-point numbers.
BATCH_SIZE      = 100    # 100 chunks per API call


def get_client() -> OpenAI:  #Create OpenAI client.
    api_key = os.getenv("OPENAI_API_KEY") #Read API Key
    if not api_key:
        raise EnvironmentError("OPENAI_API_KEY not set in environment.")
    return OpenAI(api_key=api_key)


def embed_texts(texts: list[str], client: OpenAI | None = None) -> list[list[float]]:
    if client is None:   #If caller didn't provide a client:
        client = get_client()

    all_embeddings: list[list[float]] = [] #will store results

    for i in range(0, len(texts), BATCH_SIZE):  #creates batches
        batch = texts[i : i + BATCH_SIZE]  #Extracts current batch.
        response = client.embeddings.create(  #actual api call making
            model=EMBEDDING_MODEL,
            input=batch,
        )
        # response.data is sorted by index
        batch_embeddings = [item.embedding for item in sorted(response.data, key=lambda x: x.index)]
        all_embeddings.extend(batch_embeddings)

        # Polite rate limiting for large batches
        if i + BATCH_SIZE < len(texts):
            time.sleep(0.05)

    return all_embeddings


def embed_chunks(chunks: list["Chunk"], client: OpenAI | None = None) -> list[list[float]]: # Very simple wrapper.
    texts = [c.text for c in chunks]
    return embed_texts(texts, client)

def embed_query(query: str, client: OpenAI | None = None) -> list[float]:  #converts the question into a vector.
    return embed_texts([query], client)[0]
