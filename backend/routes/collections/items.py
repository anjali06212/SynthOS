from typing import Any, cast

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import Response

from config.auth import get_current_user
from database.chroma_client import delete_item_chunks
from database.db import get_supabase
from models.collection import BulkItemsUpdateRequest, CollectionItemOut, CollectionItemUpdate
from routes.collections._shared import _own_collection
from services.blind_spots import analyze_blind_spots, get_cached_blind_spots
from services.extraction import extract_pdf, extract_txt
from services.file_storage import delete_collection_file, download_collection_file

router = APIRouter()


@router.get("/collections/{collection_id}/items", response_model=list[CollectionItemOut])
async def list_items(
    collection_id: str,
    current_user: dict = Depends(get_current_user),
):
    _own_collection(collection_id, current_user["sub"])
    db = get_supabase()
    result = (
        db.table("collection_items")
        .select("*")
        .eq("collection_id", collection_id)
        .order("created_at", desc=False)
        .execute()
    )
    return result.data


@router.patch("/collections/{collection_id}/items/bulk", response_model=list[CollectionItemOut])
async def bulk_update_items(
    collection_id: str,
    body: BulkItemsUpdateRequest,
    current_user: dict = Depends(get_current_user),
):
    """
    Apply many is_active changes in a single request. Used by the collections
    panel's "Save Changes" button, so toggling several checkboxes only ever
    triggers one API call instead of one per click.
    """
    _own_collection(collection_id, current_user["sub"])
    db = get_supabase()

    results: list[dict] = []
    for update in body.updates:
        result = (
            db.table("collection_items")
            .update({"is_active": update.is_active})
            .eq("id", update.item_id)
            .eq("collection_id", collection_id)
            .execute()
        )
        if result.data:
            results.append(cast(dict[str, Any], result.data[0]))

    return results


@router.patch("/collections/{collection_id}/items/{item_id}", response_model=CollectionItemOut)
async def update_item(
    collection_id: str,
    item_id: str,
    body: CollectionItemUpdate,
    current_user: dict = Depends(get_current_user),
):
    """Toggle whether an item is included as LLM context (is_active)."""
    _own_collection(collection_id, current_user["sub"])
    db = get_supabase()
    result = (
        db.table("collection_items")
        .update({"is_active": body.is_active})
        .eq("id", item_id)
        .eq("collection_id", collection_id)
        .execute()
    )
    if not result.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found.")
    return result.data[0]


@router.get("/collections/{collection_id}/items/{item_id}/content")
async def get_item_content(
    collection_id: str,
    item_id: str,
    current_user: dict = Depends(get_current_user),
):
    """
    Stream a PDF/TXT item's original file so the frontend can preview it in
    a modal — the actual PDF (rendered by the browser) or the exact original
    text, not a reconstruction from RAG chunks. URL items have nothing to
    serve here; the frontend just opens those in a new tab instead.
    """
    _own_collection(collection_id, current_user["sub"])
    db = get_supabase()
    result = db.table("collection_items").select("*").eq("id", item_id).eq("collection_id", collection_id).execute()
    if not result.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found.")
    item: Any = result.data[0]

    if item["source_type"] not in ("pdf", "txt"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This item type has no viewable content.",
        )
    if not item.get("storage_path"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No stored file for this item. Try re-uploading it.",
        )

    try:
        raw_bytes = download_collection_file(item["storage_path"])
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not retrieve the file from storage.",
        ) from exc

    media_type = "application/pdf" if item["source_type"] == "pdf" else "text/plain; charset=utf-8"
    return Response(
        content=raw_bytes,
        media_type=media_type,
        headers={"Content-Disposition": f'inline; filename="{item["name"]}"'},
    )


def _download_media_type(source_type: str) -> str:
    return {
        "pdf": "application/pdf",
        "txt": "text/plain; charset=utf-8",
        "csv": "text/csv; charset=utf-8",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }.get(source_type, "application/octet-stream")


@router.get("/collections/{collection_id}/items/{item_id}/download")
async def download_item_file(
    collection_id: str,
    item_id: str,
    current_user: dict = Depends(get_current_user),
):
    """Download the original uploaded file (PDF, TXT, CSV, XLSX) as an attachment."""
    _own_collection(collection_id, current_user["sub"])
    db = get_supabase()
    result = db.table("collection_items").select("*").eq("id", item_id).eq("collection_id", collection_id).execute()
    if not result.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found.")
    item: Any = result.data[0]
    if not item.get("storage_path"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No stored file for this item. Try re-uploading it.",
        )

    try:
        raw_bytes = download_collection_file(item["storage_path"])
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not retrieve the file from storage.",
        ) from exc

    return Response(
        content=raw_bytes,
        media_type=_download_media_type(item.get("source_type", "")),
        headers={"Content-Disposition": f'attachment; filename="{item["name"]}"'},
    )


@router.get("/collections/items/{item_id}/download")
async def download_item_by_id(
    item_id: str,
    current_user: dict = Depends(get_current_user),
):
    """Convenience download endpoint keyed only by item_id."""
    db = get_supabase()
    result = db.table("collection_items").select("*").eq("id", item_id).limit(1).execute()
    if not result.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found.")
    item: Any = result.data[0]
    _own_collection(item["collection_id"], current_user["sub"])
    return await download_item_file(item["collection_id"], item_id, current_user)


@router.get("/collections/{collection_id}/items/{item_id}/blind-spots")
async def get_item_blind_spots(
    collection_id: str,
    item_id: str,
    current_user: dict = Depends(get_current_user),
):
    """Return cached Zero-Prompt Blind Spot Radar insights for an uploaded item."""
    _own_collection(collection_id, current_user["sub"])
    spots = get_cached_blind_spots(item_id) or []
    return {"item_id": item_id, "blind_spots": spots}


@router.post("/collections/{collection_id}/items/{item_id}/blind-spots")
async def generate_item_blind_spots(
    collection_id: str,
    item_id: str,
    current_user: dict = Depends(get_current_user),
):
    """Compute (or return cached) 3 concrete blind spots for an uploaded document."""
    _own_collection(collection_id, current_user["sub"])
    cached = get_cached_blind_spots(item_id)
    if cached:
        return {"item_id": item_id, "blind_spots": cached}

    db = get_supabase()
    result = (
        db.table("collection_items")
        .select("*")
        .eq("id", item_id)
        .eq("collection_id", collection_id)
        .limit(1)
        .execute()
    )
    if not result.data:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found.")
    item: Any = result.data[0]
    storage_path = item.get("storage_path")
    if not storage_path:
        return {"item_id": item_id, "blind_spots": []}

    try:
        raw_bytes = download_collection_file(storage_path)
        source_type = item.get("source_type", "txt")
        if source_type == "pdf":
            text = extract_pdf(raw_bytes)
        elif source_type == "txt":
            text = extract_txt(raw_bytes)
        else:
            text = raw_bytes[:12_000].decode("utf-8", errors="ignore")
    except Exception:
        return {"item_id": item_id, "blind_spots": []}

    spots = analyze_blind_spots(
        item_id=item_id,
        filename=item.get("name", "document"),
        text=text,
        user_id=current_user["sub"],
    )
    return {"item_id": item_id, "blind_spots": spots}


@router.delete(
    "/collections/{collection_id}/items/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_item(
    collection_id: str,
    item_id: str,
    current_user: dict = Depends(get_current_user),
):
    _own_collection(collection_id, current_user["sub"])
    db = get_supabase()

    existing = (
        db.table("collection_items")
        .select("storage_path")
        .eq("id", item_id)
        .eq("collection_id", collection_id)
        .execute()
    )

    delete_item_chunks(collection_id, item_id)
    db.table("collection_items").delete().eq("id", item_id).eq("collection_id", collection_id).execute()

    storage_path = cast(dict[str, Any], existing.data[0]).get("storage_path") if existing.data else None
    if storage_path:
        delete_collection_file(cast(str, storage_path))
