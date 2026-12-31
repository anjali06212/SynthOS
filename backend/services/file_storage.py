import logging
import os
from pathlib import Path

from config.settings import get_settings
from database.db import get_supabase

logger = logging.getLogger(__name__)

LOCAL_STORAGE_DIR = Path(os.getenv("SYNTHOS_UPLOAD_DIR", "uploaded_files"))
_LOCAL_PREFIX = "local:"


def _local_file_path(rel_path: str) -> Path:
    clean = rel_path.removeprefix(_LOCAL_PREFIX).lstrip("/\\")
    target = (LOCAL_STORAGE_DIR / clean).resolve()
    root = LOCAL_STORAGE_DIR.resolve()
    if not str(target).startswith(str(root)):
        raise ValueError("Invalid storage path.")
    return target


def upload_collection_file(path: str, data: bytes, content_type: str) -> str:
    """
    Upload (or overwrite) a file's raw bytes.
    Tries Supabase Storage first; if that fails or is unavailable, persists
    durably to local disk under `uploaded_files/` so downloads always succeed.
    Returns the stored path (`path` for Supabase, or `local:<path>` for local).
    """
    # Always write a durable local copy as immediate fallback for local dev/offline downloads.
    local_target = _local_file_path(path)
    local_target.parent.mkdir(parents=True, exist_ok=True)
    local_target.write_bytes(data)

    try:
        db = get_supabase()
        settings = get_settings()
        db.storage.from_(settings.collection_files_bucket).upload(
            path,
            data,
            {"content-type": content_type, "upsert": "true"},
        )
        return path
    except Exception as exc:
        logger.warning(
            "Supabase Storage upload failed for %r (%s); using local storage fallback.",
            path,
            exc,
        )
        return f"{_LOCAL_PREFIX}{path}"


def download_collection_file(path: str) -> bytes:
    """Download a file's raw bytes from local storage or Supabase Storage."""
    if path.startswith(_LOCAL_PREFIX):
        local_target = _local_file_path(path)
        if local_target.exists():
            return local_target.read_bytes()
        raise FileNotFoundError(f"Local file not found for {path!r}")

    try:
        db = get_supabase()
        settings = get_settings()
        return db.storage.from_(settings.collection_files_bucket).download(path)
    except Exception as exc:
        local_target = _local_file_path(path)
        if local_target.exists():
            logger.info("Serving %r from local storage fallback after Supabase error: %s", path, exc)
            return local_target.read_bytes()
        raise


def delete_collection_file(path: str) -> None:
    """Delete a file from local storage and/or Supabase Storage (best-effort)."""
    try:
        local_target = _local_file_path(path)
        if local_target.exists():
            local_target.unlink()
    except Exception as exc:
        logger.warning("Failed to delete local file %r: %s", path, exc)

    if path.startswith(_LOCAL_PREFIX):
        return

    try:
        db = get_supabase()
        settings = get_settings()
        db.storage.from_(settings.collection_files_bucket).remove([path])
    except Exception as exc:
        logger.warning("Failed to delete storage object %r: %s", path, exc)
