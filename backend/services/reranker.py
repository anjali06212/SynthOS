import logging
from typing import Any, cast

try:
    import torch
    from sentence_transformers import CrossEncoder

    _TORCH_AVAILABLE = True
except ImportError:
    torch = None  # type: ignore[assignment]
    CrossEncoder = None  # type: ignore[assignment,misc]
    _TORCH_AVAILABLE = False

from config.settings import get_settings

logger = logging.getLogger(__name__)

_model: Any = None
_unavailable: bool = not _TORCH_AVAILABLE


def _select_device() -> str:
    if torch is not None and torch.cuda.is_available():
        return "cuda"
    if torch is not None and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def is_reranker_available() -> bool:
    return _model is not None and not _unavailable


def warm_up_reranker() -> None:
    """
    Load the cross-encoder once at backend startup.
    If torch/sentence-transformers are missing or fail to load, mark it
    unavailable so chat requests skip reranking with 0ms delay instead
    of crashing, retrying, or timing out.
    """
    global _model, _unavailable

    if not _TORCH_AVAILABLE or CrossEncoder is None:
        _model = None
        _unavailable = True
        logger.info("torch/sentence-transformers not installed; reranker disabled.")
        return

    settings = get_settings()
    try:
        device = _select_device()
        model = CrossEncoder(settings.reranker_model_name, max_length=512, device=device)
        model.predict([("warmup", "warmup")])
        _model = model
        _unavailable = False
        logger.info(
            "Reranker '%s' is warmed up on %s.",
            settings.reranker_model_name,
            device.upper(),
        )
    except Exception as exc:
        _model = None
        _unavailable = True
        logger.warning(
            "Could not warm up reranker '%s' (%s); marking unavailable to skip with 0ms delay.",
            settings.reranker_model_name,
            exc,
        )


def _get_model() -> Any:
    if _unavailable:
        return None
    if _model is None:
        warm_up_reranker()
    return _model


def rerank(query: str, chunks: list[dict], top_k: int = 5) -> list[dict]:
    """
    Re-score a candidate pool of chunks against the query with the cross-encoder
    and return the top_k highest-scoring ones.
    If the reranker is unavailable, returns the top_k chunks immediately (0ms delay).
    """
    if not chunks:
        return []

    model = _get_model()
    if model is None:
        return chunks[:top_k]

    pairs = [(query, chunk["content"]) for chunk in chunks]
    scores = model.predict(cast(Any, pairs))
    scored = [
        {**chunk, "rerank_score": float(score)}
        for chunk, score in zip(chunks, scores, strict=True)
    ]
    scored.sort(key=lambda c: c["rerank_score"], reverse=True)
    return scored[:top_k]
