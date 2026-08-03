import json
from pathlib import Path

from src.gemini_client import embed_text
from src.logging_config import get_logger

logger = get_logger("ingest")

NOTES_DIR = Path(__file__).resolve().parent.parent / "notes"
STORE_DIR = Path(__file__).resolve().parent.parent / "store"
INDEX_FILE = STORE_DIR / "index.json"

CHUNK_SIZE = 500
CHUNK_OVERLAP = 100


def chunk_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks = []
    buf = ""
    for para in paragraphs:
        if len(buf) + len(para) + 1 <= size:
            buf = f"{buf}\n{para}".strip()
        else:
            if buf:
                chunks.append(buf)
            buf = para
    if buf:
        chunks.append(buf)

    # further split any paragraph that alone exceeds size, with overlap
    final_chunks = []
    for c in chunks:
        if len(c) <= size:
            final_chunks.append(c)
            continue
        start = 0
        while start < len(c):
            end = start + size
            final_chunks.append(c[start:end])
            start = end - overlap
    return final_chunks


def load_notes() -> list[dict]:
    records = []
    if not NOTES_DIR.exists():
        return records
    for path in sorted(NOTES_DIR.glob("**/*")):
        if path.suffix.lower() not in (".md", ".txt"):
            continue
        text = path.read_text(encoding="utf-8")
        for i, chunk in enumerate(chunk_text(text)):
            records.append({"source": str(path.name), "chunk_id": i, "text": chunk})
    return records


def build_index() -> int:
    records = load_notes()
    if not records:
        logger.warning("No notes found under %s", NOTES_DIR)
        return 0

    indexed = []
    for rec in records:
        try:
            embedding = embed_text(rec["text"])
        except Exception:
            logger.exception("Failed to embed chunk %s#%s", rec["source"], rec["chunk_id"])
            continue
        indexed.append({**rec, "embedding": embedding})
        logger.info("Embedded %s chunk %s (%d chars)", rec["source"], rec["chunk_id"], len(rec["text"]))

    STORE_DIR.mkdir(exist_ok=True)
    INDEX_FILE.write_text(json.dumps(indexed), encoding="utf-8")
    logger.info("Wrote %d chunks to %s", len(indexed), INDEX_FILE)
    return len(indexed)


if __name__ == "__main__":
    count = build_index()
    print(f"Indexed {count} chunks into {INDEX_FILE}")
