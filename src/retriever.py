import json
from pathlib import Path

import numpy as np

from src.gemini_client import embed_text
from src.logging_config import get_logger

logger = get_logger("retriever")

INDEX_FILE = Path(__file__).resolve().parent.parent / "store" / "index.json"

SIMILARITY_THRESHOLD = 0.5


def load_index() -> list[dict]:
    if not INDEX_FILE.exists():
        raise RuntimeError(
            f"No index found at {INDEX_FILE}. Run `python -m src.main ingest` first."
        )
    return json.loads(INDEX_FILE.read_text(encoding="utf-8"))


def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    denom = (np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0:
        return 0.0
    return float(np.dot(a, b) / denom)


def retrieve(query: str, k: int = 4) -> list[dict]:
    index = load_index()
    query_vec = np.array(embed_text(query))

    scored = []
    for rec in index:
        sim = cosine_similarity(query_vec, np.array(rec["embedding"]))
        scored.append({**{key: rec[key] for key in ("source", "chunk_id", "text")}, "score": sim})

    scored.sort(key=lambda r: r["score"], reverse=True)
    top = scored[:k]
    logger.info("Retrieved top %d for query %r, best score=%.3f", k, query, top[0]["score"] if top else 0.0)
    return top


def retrieve_above_threshold(query: str, k: int = 4, threshold: float = SIMILARITY_THRESHOLD) -> list[dict]:
    results = retrieve(query, k=k)
    return [r for r in results if r["score"] >= threshold]
