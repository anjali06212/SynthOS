import logging
from typing import Any, cast

from google import genai
from google.genai import types

from config.settings import get_settings

logger = logging.getLogger(__name__)

_DEFAULT_GEMINI_EMBEDDING_MODEL = "gemini-embedding-001"
_DEFAULT_OUTPUT_DIM = 768
_client: genai.Client | None = None
_unavailable: bool = False


def _get_model_name() -> str:
    settings = get_settings()
    configured = (settings.embedding_model or "").strip()
    # Map legacy Ollama / deprecated model names to gemini-embedding-001
    if not configured or configured.lower() in ("embeddinggemma", "text-embedding-004"):
        return _DEFAULT_GEMINI_EMBEDDING_MODEL
    return configured


def _get_client() -> genai.Client | None:
    global _client, _unavailable
    if _unavailable:
        return None
    if _client is not None:
        return _client
    settings = get_settings()
    if not settings.gemini_api_key:
        logger.warning("GEMINI_API_KEY is not set; Gemini embeddings marked unavailable.")
        _unavailable = True
        return None
    _client = genai.Client(api_key=settings.gemini_api_key)
    return _client


def is_embeddings_available() -> bool:
    return not _unavailable and bool(get_settings().gemini_api_key)


def warm_up_embedding_model() -> None:
    """
    Validate Gemini API embedding client readiness at startup using
    gemini-embedding-001 (output_dimensionality=768 to match existing vectors).
    """
    global _unavailable
    model_name = _get_model_name()
    client = _get_client()
    if client is None:
        logger.warning("Skipping embedding warm-up (Gemini client unavailable).")
        return
    try:
        client.models.embed_content(
            model=model_name,
            contents="warmup",
            config=types.EmbedContentConfig(output_dimensionality=_DEFAULT_OUTPUT_DIM),
        )
        _unavailable = False
        logger.info(
            "Gemini embedding model '%s' (%dd) is ready.",
            model_name,
            _DEFAULT_OUTPUT_DIM,
        )
    except Exception as exc:
        _unavailable = True
        logger.warning(
            "Gemini embedding model '%s' unavailable (%s); skipping embeddings with 0ms delay.",
            model_name,
            exc,
        )


def embed_texts(texts: list[str]) -> list[list[float]]:
    """Embed a batch of text chunks using gemini-embedding-001 (768d)."""
    if not texts:
        return []
    client = _get_client()
    if client is None:
        return []

    model_name = _get_model_name()
    response = client.models.embed_content(
        model=model_name,
        contents=cast(Any, texts),
        config=types.EmbedContentConfig(output_dimensionality=_DEFAULT_OUTPUT_DIM),
    )
    embeddings = getattr(response, "embeddings", None) or []
    vectors: list[list[float]] = []
    for item in embeddings:
        values = getattr(item, "values", None)
        if values is not None:
            vectors.append(list(values))
    return vectors
