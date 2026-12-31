"""Zero-Prompt Blind Spot Radar: identifies 3 conspicuously missing items from an uploaded document."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

from config.models import get_gemini_response
from database.db import get_supabase
from services.file_storage import LOCAL_STORAGE_DIR

logger = logging.getLogger(__name__)

_MAX_CHARS = 12_000
_CACHE_PATH = LOCAL_STORAGE_DIR / ".blind_spots_cache.json"

BLIND_SPOT_PROMPT = """You are SynthOS's Zero-Prompt Blind Spot Radar.
Read the document excerpt below and identify STRICTLY 3 concrete things that are CONSPICUOUSLY MISSING from it (e.g., missing metrics/baselines, undefined terms, unaddressed risks, skipped methodology steps, missing timelines/owners, or weak/unsupported evidence).

Do NOT write a generic summary. Focus ONLY on high-signal gaps and omissions.

Document name: {filename}
Document excerpt:
{text}

Respond ONLY with a valid JSON array of exactly 3 objects, with NO markdown fences and NO extra text:
[
  {{
    "title": "Short 3-6 word gap title",
    "why_it_matters": "One concise sentence explaining why this omission matters.",
    "suggested_question": "One specific question the user can click to probe this blind spot."
  }}
]"""


def _read_cache() -> dict[str, list[dict[str, str]]]:
    try:
        if _CACHE_PATH.exists():
            return json.loads(_CACHE_PATH.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}


def _write_cache(cache: dict[str, list[dict[str, str]]]) -> None:
    try:
        _CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        _CACHE_PATH.write_text(json.dumps(cache, indent=2), encoding="utf-8")
    except Exception as exc:
        logger.debug("Blind spot cache write skipped: %s", exc)


def get_cached_blind_spots(item_id: str) -> list[dict[str, str]] | None:
    cache = _read_cache()
    if item_id in cache:
        return cache[item_id]
    try:
        db = get_supabase()
        res = db.table("collection_items").select("blind_spots").eq("id", item_id).limit(1).execute()
        if res.data and res.data[0].get("blind_spots"):
            spots = res.data[0]["blind_spots"]
            if isinstance(spots, list):
                cache[item_id] = spots
                _write_cache(cache)
                return spots
    except Exception:
        pass
    return None


def _persist_blind_spots(item_id: str, spots: list[dict[str, str]]) -> None:
    cache = _read_cache()
    cache[item_id] = spots
    _write_cache(cache)
    try:
        db = get_supabase()
        db.table("collection_items").update({"blind_spots": spots}).eq("id", item_id).execute()
    except Exception as exc:
        logger.debug("collection_items.blind_spots DB column unavailable (using local cache): %s", exc)


def _parse_json_spots(raw: str) -> list[dict[str, str]]:
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned).strip()

    match = re.search(r"\[.*\]", cleaned, flags=re.DOTALL)
    if match:
        cleaned = match.group(0)

    parsed: Any = json.loads(cleaned)
    if not isinstance(parsed, list):
        return []

    spots: list[dict[str, str]] = []
    for entry in parsed[:3]:
        if not isinstance(entry, dict):
            continue
        title = str(entry.get("title", "")).strip()
        why = str(entry.get("why_it_matters", "")).strip()
        question = str(entry.get("suggested_question", "")).strip()
        if title and why and question:
            spots.append(
                {
                    "title": title,
                    "why_it_matters": why,
                    "suggested_question": question,
                }
            )
    return spots


def analyze_blind_spots(
    *,
    item_id: str,
    filename: str,
    text: str,
    user_id: str | None = None,
    force: bool = False,
) -> list[dict[str, str]]:
    """
    Analyze extracted text once with Gemini Flash to identify 3 concrete blind spots.
    Returns cached results instantly when available and fails gracefully on error.
    """
    if not force:
        cached = get_cached_blind_spots(item_id)
        if cached:
            return cached

    excerpt = (text or "").strip()[:_MAX_CHARS]
    if not excerpt:
        return []

    prompt = BLIND_SPOT_PROMPT.format(filename=filename, text=excerpt)
    try:
        raw = get_gemini_response(
            [{"role": "user", "content": prompt}],
            temperature=0.2,
            user_id=user_id,
        )
        spots = _parse_json_spots(raw)
        if spots:
            _persist_blind_spots(item_id, spots)
        return spots
    except Exception as exc:
        logger.warning("Blind spot analysis failed gracefully for %r: %s", filename, exc)
        return []
