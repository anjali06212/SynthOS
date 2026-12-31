import logging
import re
from typing import Any

from graph.state import RAGState
from services.rag_llm import validate_context

logger = logging.getLogger(__name__)

_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_])\$?\d[\d,]*(?:\.\d+)?%?(?![A-Za-z0-9_])")
_CITATION_RE = re.compile(r"\[(\d+)\]")


def _normalize_number(token: str) -> str:
    return token.replace(",", "").replace("$", "").strip().lower()


def verify_claims_and_citations(
    answer: str,
    context_chunks: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Deterministic claim & citation verification guardrail.

    Cross-checks numerical claims (numbers, percentages, dollar values, years)
    and [n] inline citation markers in the generated answer against the
    retrieved source chunks. Returns a structured report consumed by both
    the API response and the frontend ChatMessageBubble component.
    """
    if not answer or not context_chunks:
        return {
            "score": 1.0 if not answer else 0.0,
            "verified_claims": 0,
            "total_claims": 0,
            "unsupported_claims": [],
            "verified_indices": [],
            "invalid_citations": [],
        }

    chunk_texts = [str(c.get("content", "")).lower() for c in context_chunks]
    corpus_numbers = {
        _normalize_number(m.group(0))
        for text in chunk_texts
        for m in _NUMBER_RE.finditer(text)
    }

    cited_indices: set[int] = set()
    invalid_citations: list[int] = []
    for match in _CITATION_RE.finditer(answer):
        idx = int(match.group(1))
        if 1 <= idx <= len(context_chunks):
            cited_indices.add(idx)
        elif idx not in invalid_citations:
            invalid_citations.append(idx)

    # Remove inline citation markers like [1], [2] before scanning numerical claims
    answer_without_cites = _CITATION_RE.sub("", answer)
    claim_tokens: list[str] = []
    seen_claims: set[str] = set()
    for match in _NUMBER_RE.finditer(answer_without_cites):
        raw = match.group(0)
        norm = _normalize_number(raw)
        if not norm or norm in seen_claims:
            continue
        # Ignore trivial standalone single-digit list markers when not currency/percentage
        if len(norm) == 1 and "%" not in raw and "$" not in raw:
            continue
        seen_claims.add(norm)
        claim_tokens.append(raw)

    verified_claims = 0
    unsupported_claims: list[str] = []
    for token in claim_tokens:
        norm = _normalize_number(token)
        # Allow matching "12%" against "12" if the percent symbol was written differently
        norm_no_pct = norm.rstrip("%")
        if norm in corpus_numbers or norm_no_pct in corpus_numbers:
            verified_claims += 1
        else:
            unsupported_claims.append(token)

    total_claims = len(claim_tokens)
    score = round(verified_claims / total_claims, 3) if total_claims > 0 else 1.0

    # Mark each valid cited chunk as verified when its content shares keywords or numbers
    verified_indices: list[int] = []
    answer_words = {
        w for w in re.findall(r"[a-z0-9]{4,}", answer_without_cites.lower())
    }
    for idx in sorted(cited_indices):
        text = chunk_texts[idx - 1]
        chunk_words = set(re.findall(r"[a-z0-9]{4,}", text))
        if not answer_words or len(answer_words & chunk_words) >= 2:
            verified_indices.append(idx)

    return {
        "score": score,
        "verified_claims": verified_claims,
        "total_claims": total_claims,
        "unsupported_claims": unsupported_claims,
        "verified_indices": verified_indices,
        "invalid_citations": invalid_citations,
    }


def validation_node(state: RAGState) -> dict:
    if state.get("validation_passed"):
        logger.info("validation_node: skipped (empty pool)")
        return {"validation_passed": True}

    passed, missing_query = validate_context(
        state["query"],
        state.get("context_chunks", []),
        user_id=state["user_id"],
    )
    if passed:
        logger.info("validation_node: passed = True")
        return {"validation_passed": True, "missing_query": None}

    logger.info("validation_node: passed = False, missing = %r", missing_query)
    return {"validation_passed": False, "missing_query": missing_query}
