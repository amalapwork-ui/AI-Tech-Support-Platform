"""RAG Service using FAISS + sentence-transformers for knowledge base search."""
import logging
import pickle
import sys
import threading
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

logger = logging.getLogger(__name__)

# Fix Windows cp1252 console encoding so Unicode characters in KB chunks
# (bullet points, em-dashes, etc.) don't raise UnicodeEncodeError when
# written to stdout/stderr.
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

try:
    from django.conf import settings as _django_settings
    FAISS_DIR = Path(_django_settings.FAISS_INDEX_DIR)
except Exception:
    FAISS_DIR = Path(__file__).parent / "faiss_index"
FAISS_DIR.mkdir(exist_ok=True)

INDEX_PATH = FAISS_DIR / "index.faiss"
META_PATH = FAISS_DIR / "metadata.pkl"
DIMENSIONS = 384  # all-MiniLM-L6-v2

# Chunking parameters — single source of truth used by chunk_text() defaults
# and stored on KBDocument.chunk_size so the UI can reflect the actual value.
CHUNK_SIZE = 100    # maximum words per chunk
CHUNK_OVERLAP = 20  # words shared between consecutive chunks
CHUNK_MIN_WORDS = 10  # discard stub chunks shorter than this

_model = None
_index = None
_metadata = []
_model_lock = threading.Lock()
_index_lock = threading.Lock()


def is_model_ready() -> bool:
    """Non-blocking check: True once get_model() has successfully completed.

    Safe to call without the lock because Python's GIL guarantees atomic reads
    of module-level references, and _model transitions from None→object exactly
    once and never back.  Using this instead of get_model() is None avoids
    blocking the calling thread while the pre-warm is in progress.
    """
    return _model is not None


def get_model():
    """Load fastembed TextEmbedding model exactly once across all threads (double-checked lock).

    fastembed uses ONNX Runtime instead of PyTorch — no torch_cpu.dll (253 MB)
    is ever loaded, so cold-start time drops from 20+ minutes to ~3-5 seconds.
    The model is all-MiniLM-L6-v2 via ONNX, producing identical 384-dim embeddings.

    Lock scope: import and model construction are inside the lock only to prevent
    a double-initialisation race.  The actual import of fastembed is lightweight
    (no DLL scanning) so holding the lock is safe and brief.
    """
    global _model
    if _model is None:
        with _model_lock:
            if _model is None:  # re-check inside lock — prevents double-load race
                try:
                    import time
                    from fastembed import TextEmbedding
                    logger.info("[RAG] Loading fastembed model (all-MiniLM-L6-v2, ONNX)...")
                    t0 = time.monotonic()
                    # fastembed downloads the ONNX model to ~/.cache/fastembed on first run
                    # and loads from there on subsequent runs (~3-5 s, no Defender scan).
                    _model = TextEmbedding("sentence-transformers/all-MiniLM-L6-v2")
                    logger.info("[RAG] fastembed model ready in %.2fs", time.monotonic() - t0)
                except Exception as e:
                    logger.error("[RAG] Failed to load fastembed model: %s", e)
                    # _model stays None; embed_text returns None and
                    # search_knowledge_base returns [] (safe degradation)
    return _model


def get_index():
    """Load FAISS index exactly once across all threads (double-checked lock)."""
    global _index, _metadata
    if _index is None:
        with _index_lock:
            if _index is None:
                try:
                    import faiss
                except Exception as exc:
                    logger.error("[RAG] faiss unavailable — vector search disabled: %s", exc)
                    return _index, _metadata  # (None, []) — callers must guard against None

                if INDEX_PATH.exists() and META_PATH.exists():
                    try:
                        _index = faiss.read_index(str(INDEX_PATH))
                        with open(META_PATH, "rb") as f:
                            _metadata = pickle.load(f)
                        logger.info(f"[RAG] Loaded FAISS index with {_index.ntotal} vectors")
                    except Exception as e:
                        logger.error(f"[RAG] Failed to load FAISS index: {e}")
                        _index = faiss.IndexFlatL2(DIMENSIONS)
                        _metadata = []
                else:
                    _index = faiss.IndexFlatL2(DIMENSIONS)
                    _metadata = []
                    logger.info("[RAG] Initialised empty FAISS index (no index file found)")
    return _index, _metadata


def save_index():
    import faiss
    idx, meta = get_index()
    faiss.write_index(idx, str(INDEX_PATH))
    with open(META_PATH, "wb") as f:
        pickle.dump(meta, f)


def embed_text(text: str) -> Optional[np.ndarray]:
    model = get_model()
    if not model:
        return None
    # fastembed.TextEmbedding.embed() returns a generator of numpy arrays
    embeddings = list(model.embed([text]))
    return np.array(embeddings[0]).astype("float32")


def chunk_text(
    text: str,
    chunk_size: int = CHUNK_SIZE,
    overlap: int = CHUNK_OVERLAP,
    min_words: int = CHUNK_MIN_WORDS,
) -> List[str]:
    """Split *text* into overlapping word-level chunks.

    Parameters
    ----------
    chunk_size : int
        Maximum words per chunk (default 100 — small enough to produce
        multiple chunks per typical page, large enough to preserve context).
    overlap : int
        Words shared between consecutive chunks so context isn't lost at
        boundaries (default 20, i.e. 20 % overlap).
    min_words : int
        Minimum words required for a chunk to be kept.  Prevents tiny
        stub chunks at the end of a document from polluting the index.
    """
    words = text.split()
    chunks = []
    step = max(1, chunk_size - overlap)
    i = 0
    while i < len(words):
        chunk_words = words[i: i + chunk_size]
        if len(chunk_words) >= min_words:
            chunks.append(" ".join(chunk_words))
        i += step
    return chunks


def extract_text(file_path: str) -> str:
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix == ".pdf":
        try:
            from pypdf import PdfReader
            reader = PdfReader(file_path)
            return "\n".join(page.extract_text() or "" for page in reader.pages)
        except Exception as e:
            logger.error(f"PDF extraction error: {e}")
            return ""
    else:
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                return f.read()
        except Exception:
            return ""


def ingest_document(file_path: str, title: str, doc_id: str) -> int:
    """Ingest a document into the FAISS index. Returns number of chunks added."""
    text = extract_text(file_path)
    if not text.strip():
        logger.warning(f"No text extracted from {file_path}")
        return 0

    chunks = chunk_text(text)
    idx, meta = get_index()
    added = 0

    for i, chunk in enumerate(chunks):
        emb = embed_text(chunk)
        if emb is not None:
            idx.add(np.array([emb]))
            meta.append(
                {
                    "doc_id": doc_id,
                    "title": title,
                    "chunk_index": i,
                    "chunk": chunk,
                    "type": "kb",
                }
            )
            added += 1

    if added > 0:
        save_index()

    logger.info(f"Ingested {added} chunks from '{title}'")
    return added


def search_knowledge_base(query: str, top_k: int = 1) -> List[Dict]:
    """Search FAISS index for relevant document chunks."""
    idx, meta = get_index()

    if idx is None or idx.ntotal == 0:
        return []

    query_emb = embed_text(query)
    if query_emb is None:
        return []

    k = min(top_k, idx.ntotal)
    distances, indices = idx.search(np.array([query_emb]), k)

    results = []
    for i, (dist, idx_val) in enumerate(zip(distances[0], indices[0])):
        if idx_val >= 0 and idx_val < len(meta):
            result = meta[idx_val].copy()
            result["score"] = float(1 / (1 + dist))
            result["rank"] = i + 1
            results.append(result)

    return results


def remove_document_embeddings(doc_id: str):
    """Remove all embeddings for a document and rebuild the index."""
    import faiss

    idx, meta = get_index()
    new_meta = []
    new_vectors = []

    for i, m in enumerate(meta):
        if m.get("doc_id") != doc_id:
            new_meta.append(m)
            vec = np.zeros((DIMENSIONS,), dtype="float32")
            try:
                idx.reconstruct(i, vec)
            except Exception:
                pass
            new_vectors.append(vec)

    new_idx = faiss.IndexFlatL2(DIMENSIONS)
    if new_vectors:
        new_idx.add(np.array(new_vectors, dtype="float32"))

    global _index, _metadata
    _index = new_idx
    _metadata = new_meta
    save_index()
    logger.info(f"Removed embeddings for doc {doc_id}")


def rebuild_kb_index() -> Dict:
    """Wipe the current FAISS index and re-ingest every KBDocument from disk.

    Used when chunk parameters change or the index becomes inconsistent.
    Re-chunks every document with the current chunk_text() defaults, updates
    chunk_count in the database, and saves a fresh index file.

    Returns a summary dict: {rebuilt: N, errors: [...], total_vectors: V}
    """
    import faiss

    global _index, _metadata

    logger.info("[REBUILD] Starting KB index rebuild...")

    # 1. Reset to a fresh empty index (under lock so concurrent reads get the
    #    new empty index rather than a partially-cleared one).
    with _index_lock:
        _index = faiss.IndexFlatL2(DIMENSIONS)
        _metadata = []

    rebuilt = 0
    errors = []

    try:
        from django.conf import settings as _s
        from api.models import KBDocument

        kb_dir = Path(_s.MEDIA_ROOT) / "kb_documents"
        docs = KBDocument.objects.all()

        for doc in docs:
            fpath = kb_dir / doc.filename
            if not fpath.exists():
                msg = f"File missing for doc {doc.id} ({doc.original_filename})"
                logger.warning(f"[REBUILD] {msg}")
                errors.append(msg)
                continue

            count = ingest_document(str(fpath), doc.original_filename, str(doc.id))
            doc.chunk_count = count
            doc.chunk_size = CHUNK_SIZE
            doc.status = "ready" if count > 0 else "error"
            doc.save(update_fields=["chunk_count", "chunk_size", "status"])
            rebuilt += 1
            logger.info(
                "[REBUILD] doc %d (%s): %d chunk(s)",
                doc.id, doc.original_filename, count,
            )

    except Exception as exc:
        logger.exception("[REBUILD] Unexpected error: %s", exc)
        errors.append(str(exc))

    summary = {
        "rebuilt": rebuilt,
        "errors": errors,
        "total_vectors": _index.ntotal if _index else 0,
        "total_chunks": len(_metadata),
    }
    logger.info("[REBUILD] Done: %s", summary)
    return summary


def get_index_stats() -> Dict:
    idx, meta = get_index()
    doc_ids = set(m.get("doc_id", "") for m in meta)
    return {
        "total_vectors": idx.ntotal if idx else 0,
        "total_documents": len(doc_ids),
        "total_chunks": len(meta),
    }
