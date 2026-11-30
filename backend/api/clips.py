from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

from backend.api.matches import _range_video_response
from backend.database.db import get_conn, utc_now
from backend.models.clip import ClipExtractRequest, ClipUpdateRequest
from backend.services.clip_extractor import ExtractionInProgressError, extract_clips_for_match

router = APIRouter(prefix="/api/clips", tags=["clips"])


def _format_clip(row: dict) -> dict:
    trim_s = float(row["trim_start"])
    trim_e = float(row["trim_end"])
    return {
        "id": row["id"],
        "match_id": row["match_id"],
        "project_id": row["project_id"],
        "segment_id": row["segment_id"],
        "clip_index": int(row["clip_index"]),
        "name": row["name"],
        "file_path": row["file_path"],
        "thumbnail_path": row["thumbnail_path"],
        "match_start_time": float(row["match_start_time"]),
        "match_end_time": float(row["match_end_time"]),
        "trim_start": trim_s,
        "trim_end": trim_e,
        "trimmed_duration": round(max(0.0, trim_e - trim_s), 3),
        "duration": float(row["duration"]),
        "width": int(row["width"]),
        "height": int(row["height"]),
        "fps": float(row["fps"]),
        "confidence": float(row["confidence"]),
        "status": row["status"],
        "sort_order": int(row["sort_order"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


@router.post("/extract")
def extract_clips(payload: ClipExtractRequest):
    try:
        res = extract_clips_for_match(
            match_id=payload.match_id,
            padding_before=payload.padding_before,
            padding_after=payload.padding_after,
            gap_merge_seconds=payload.gap_merge_seconds,
            include_uncertain=payload.include_uncertain,
            kills_only=payload.kills_only,
            kill_pre_padding=payload.kill_pre_padding,
            kill_post_padding=payload.kill_post_padding,
            stream_copy=payload.stream_copy,
            replace_existing=payload.replace_existing,
        )
        return {
            "match_id": res["match_id"],
            "extracted_count": res["extracted_count"],
            "encoder_used": res["encoder_used"],
            "clips": [_format_clip(c) for c in res["clips"]],
        }
    except KeyError:
        raise HTTPException(status_code=404, detail="Match not found.")
    except ExtractionInProgressError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("")
def list_clips(
    match_id: Optional[str] = Query(default=None),
    project_id: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    sort: str = Query(default="order"),
):
    query = "SELECT * FROM clips WHERE 1=1"
    params: list = []

    if match_id:
        query += " AND match_id = ?"
        params.append(match_id)
    if project_id:
        query += " AND project_id = ?"
        params.append(project_id)
    if status and status != "all":
        query += " AND status = ?"
        params.append(status)
    elif status is None:
        query += " AND status != 'deleted'"
    if search and search.strip():
        query += " AND LOWER(name) LIKE ?"
        params.append(f"%{search.strip().lower()}%")

    order_map = {
        "order": "sort_order ASC, clip_index ASC",
        "confidence_desc": "confidence DESC",
        "duration_desc": "(trim_end - trim_start) DESC",
        "newest": "created_at DESC",
        "timestamp": "match_start_time ASC",
    }
    query += f" ORDER BY {order_map.get(sort, 'sort_order ASC, clip_index ASC')}"

    with get_conn() as conn:
        rows = conn.execute(query, tuple(params)).fetchall()
    return {"clips": [_format_clip(dict(r)) for r in rows]}


@router.get("/{clip_id}")
def get_clip(clip_id: str):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM clips WHERE id = ?", (clip_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Clip not found.")
        return _format_clip(dict(row))


@router.patch("/{clip_id}")
def update_clip(clip_id: str, payload: ClipUpdateRequest):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM clips WHERE id = ?", (clip_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Clip not found.")

        dur = float(row["duration"])
        new_name = payload.name.strip() if payload.name is not None else row["name"]
        new_trim_s = float(payload.trim_start) if payload.trim_start is not None else float(row["trim_start"])
        new_trim_e = float(payload.trim_end) if payload.trim_end is not None else float(row["trim_end"])
        new_status = payload.status if payload.status is not None else row["status"]
        new_order = payload.sort_order if payload.sort_order is not None else int(row["sort_order"])

        new_trim_s = max(0.0, min(dur, new_trim_s))
        new_trim_e = max(0.0, min(dur, new_trim_e))
        if new_trim_e - new_trim_s < 0.2:
            raise HTTPException(status_code=400, detail="Trimmed clip duration must be at least 0.2 seconds.")

        conn.execute(
            """
            UPDATE clips
            SET name = ?, trim_start = ?, trim_end = ?, status = ?, sort_order = ?, updated_at = ?
            WHERE id = ?
            """,
            (new_name, round(new_trim_s, 3), round(new_trim_e, 3), new_status, new_order, utc_now(), clip_id),
        )
        conn.commit()
        updated = dict(conn.execute("SELECT * FROM clips WHERE id = ?", (clip_id,)).fetchone())
        return _format_clip(updated)


class ReorderClipsRequest(BaseModel):
    clip_ids: List[str]


@router.post("/reorder")
def reorder_clips(payload: ReorderClipsRequest):
    with get_conn() as conn:
        for idx, cid in enumerate(payload.clip_ids):
            conn.execute("UPDATE clips SET sort_order = ?, updated_at = ? WHERE id = ?", (idx, utc_now(), cid))
        conn.commit()
    return {"reordered": True, "count": len(payload.clip_ids)}


@router.post("/{clip_id}/restore")
def restore_clip(clip_id: str):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM clips WHERE id = ?", (clip_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Clip not found.")
        conn.execute(
            "UPDATE clips SET status = 'unreviewed', updated_at = ? WHERE id = ?",
            (utc_now(), clip_id),
        )
        conn.commit()
        updated = dict(conn.execute("SELECT * FROM clips WHERE id = ?", (clip_id,)).fetchone())
    return _format_clip(updated)


@router.delete("/{clip_id}")
def delete_clip(clip_id: str, permanent: bool = Query(default=False)):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM clips WHERE id = ?", (clip_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Clip not found.")
        if permanent:
            if row["file_path"]:
                Path(row["file_path"]).unlink(missing_ok=True)
            if row["thumbnail_path"]:
                Path(row["thumbnail_path"]).unlink(missing_ok=True)
            conn.execute("DELETE FROM clips WHERE id = ?", (clip_id,))
            conn.commit()
            return {"deleted": True, "permanent": True, "clip_id": clip_id}

        conn.execute(
            "UPDATE clips SET status = 'deleted', updated_at = ? WHERE id = ?",
            (utc_now(), clip_id),
        )
        conn.commit()
        updated = dict(conn.execute("SELECT * FROM clips WHERE id = ?", (clip_id,)).fetchone())
        return {"deleted": True, "permanent": False, "clip": _format_clip(updated)}


@router.get("/{clip_id}/media")
def stream_clip_media(clip_id: str, request: Request):
    with get_conn() as conn:
        row = conn.execute("SELECT file_path FROM clips WHERE id = ?", (clip_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Clip not found.")
    clip_path = Path(row["file_path"])
    if not clip_path.exists():
        raise HTTPException(status_code=404, detail="Clip media file missing.")
    return _range_video_response(clip_path, request)


@router.get("/{clip_id}/thumbnail")
def get_clip_thumbnail(clip_id: str):
    with get_conn() as conn:
        row = conn.execute("SELECT thumbnail_path FROM clips WHERE id = ?", (clip_id,)).fetchone()
        if not row or not row["thumbnail_path"]:
            raise HTTPException(status_code=404, detail="Thumbnail not found.")
    thumb = Path(row["thumbnail_path"])
    if not thumb.exists():
        raise HTTPException(status_code=404, detail="Thumbnail missing on disk.")
    return FileResponse(str(thumb), media_type="image/jpeg")
