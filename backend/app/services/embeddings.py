"""Embedding generation and numpy cosine similarity helpers."""

from __future__ import annotations

from functools import lru_cache
import hashlib
import logging
import re
from typing import Sequence

import numpy as np

logger = logging.getLogger(__name__)

EMBEDDING_DIM = 384
MODEL_NAME = "all-MiniLM-L6-v2"


@lru_cache(maxsize=1)
def _load_model():
    """Load SentenceTransformer model once (preferring local cache), returning None if unavailable."""
    try:
        from sentence_transformers import SentenceTransformer

        try:
            return SentenceTransformer(MODEL_NAME, local_files_only=True)
        except Exception:
            # Avoid long huggingface_hub retry backoffs when offline
            import httpx

            httpx.head("https://huggingface.co", timeout=1.5)
            return SentenceTransformer(MODEL_NAME)
    except Exception as exc:  # pragma: no cover - environment dependent
        logger.warning("Could not load %s (%s); using deterministic fallback embeddings.", MODEL_NAME, exc)
        return None


def _fallback_embed(text: str) -> list[float]:
    """Deterministic 384-d hashed token/trigram embedding for offline fallback."""
    vec = np.zeros(EMBEDDING_DIM, dtype=np.float32)
    cleaned = re.sub(r"[^a-z0-9\s+#.]", " ", (text or "").lower())
    tokens = [t for t in cleaned.split() if t]
    if not tokens:
        return vec.tolist()

    features: list[str] = []
    for tok in tokens:
        features.append(f"w:{tok}")
        if len(tok) >= 3:
            for i in range(len(tok) - 2):
                features.append(f"c:{tok[i:i+3]}")

    for feat in features:
        digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % EMBEDDING_DIM
        sign = 1.0 if (digest[4] & 1) == 0 else -1.0
        vec[idx] += sign

    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec /= norm
    return vec.astype(float).tolist()


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Embed a batch of strings into normalized float vectors."""
    if not texts:
        return []
    model = _load_model()
    if model is not None:
        try:
            vectors = model.encode(texts, normalize_embeddings=True)
            return [np.asarray(v, dtype=float).tolist() for v in vectors]
        except Exception as exc:  # pragma: no cover
            logger.warning("SentenceTransformer encode failed (%s); falling back.", exc)
    return [_fallback_embed(t) for t in texts]


def embed_text(text: str) -> list[float]:
    """Embed a single string into a normalized float vector."""
    return embed_texts([text])[0]


def cosine_similarity(vec_a: Sequence[float] | None, vec_b: Sequence[float] | None) -> float:
    """Compute cosine similarity between two vectors clamped to [0.0, 1.0]."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    a = np.asarray(vec_a, dtype=np.float32)
    b = np.asarray(vec_b, dtype=np.float32)
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0.0:
        return 0.0
    sim = float(np.dot(a, b) / denom)
    return max(0.0, min(1.0, sim))

