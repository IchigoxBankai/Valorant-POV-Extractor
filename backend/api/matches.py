from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path
from typing import Optional

import cv2
from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from backend.database.db import get_all_settings, get_conn, utc_now
from backend.models.match import MatchConfigUpdate
from backend.services.video_inspector import inspect_video_file
from backend.utils.file_utils import (
    IMPORTS_DIR,
    SUPPORTED_IMAGE_EXTENSIONS,
    SUPPORTED_VIDEO_EXTENSIONS,
    TEMP_DIR,
    new_id,
    sanitize_filename,
)

logger = logging.getLogger("valo_pov.api.matches")
router = APIRouter(prefix="/api/matches", tags=["matches"])


def _format_match_row(row: dict, project_name: Optional[str] = None) -> dict:
    return {
        "id": row["id"],
        "project_id": row["project_id"],
        "project_name": project_name,
        "filename": row["filename"],
        "file_path": row["file_path"],
        "file_size": int(row["file_size"]),
        "duration": float(row["duration"]),
        "width": int(row["width"]),
        "height": int(row["height"]),
        "fps": float(row["fps"]),
        "codec": row["codec"],
        "audio_codec": row["audio_codec"],
        "has_audio": bool(row["has_audio"]),
        "agent": row["agent"] or "",
        "in_game_username": row["in_game_username"] or "",
        "sensitivity": row["sensitivity"] or "normal",
        "active_ref_path": row["active_ref_path"],
        "spectator_ref_path": row["spectator_ref_path"],
        "analysis_status": row["analysis_status"],
        "analysis_progress": float(row["analysis_progress"]),
        "analysis_stage": row["analysis_stage"],
        "analysis_message": row["analysis_message"],
        "analysis_error": row["analysis_error"],
        "ocr_available": bool(row["ocr_available"]),
        "hw_accel_used": row["hw_accel_used"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


@router.post("/import")
async def import_match(
    file: UploadFile = File(...),
    project_name: Optional[str] = Form(default=None),
    replace_match_id: Optional[str] = Form(default=None),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="No filename provided.")

    orig_name = Path(file.filename).name
    ext = Path(orig_name).suffix.lower()
    if ext not in SUPPORTED_VIDEO_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported video format '{ext}'. Supported: {', '.join(sorted(SUPPORTED_VIDEO_EXTENSIONS))}",
        )

    match_id = new_id("match")
    safe_name = sanitize_filename(Path(orig_name).stem, fallback="match") + ext
    dest_dir = IMPORTS_DIR / match_id
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_path = dest_dir / safe_name

    # Stream upload in 1 MB chunks to disk so huge match recordings never bloat RAM
    try:
        with dest_path.open("wb") as out_f:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                out_f.write(chunk)
    except Exception as exc:
        shutil.rmtree(dest_dir, ignore_errors=True)
        raise HTTPException(status_code=500, detail=f"Failed to save uploaded video: {exc}") from exc
    finally:
        await file.close()

    try:
        meta = inspect_video_file(dest_path)
    except Exception as exc:
        shutil.rmtree(dest_dir, ignore_errors=True)
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    # If replacing an existing un-analyzed/previous recording, clean up the old match
    if replace_match_id:
        _delete_match_internal(replace_match_id)

    settings = get_all_settings()
    now = utc_now()
    proj_id = new_id("proj")
    proj_title = (project_name or "").strip() or Path(orig_name).stem

    with get_conn() as conn:
        conn.execute(
            "INSERT INTO projects (id, name, status, created_at, updated_at) VALUES (?, ?, 'imported', ?, ?)",
            (proj_id, proj_title, now, now),
        )
        conn.execute(
            """
            INSERT INTO matches (
                id, project_id, filename, file_path, file_size, duration, width, height, fps,
                codec, audio_codec, has_audio, sensitivity, analysis_status, analysis_progress,
                analysis_stage, analysis_message, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'idle', 0.0, 'idle', 'Ready for configuration', ?, ?)
            """,
            (
                match_id,
                proj_id,
                orig_name,
                str(dest_path),
                meta["file_size"],
                meta["duration"],
                meta["width"],
                meta["height"],
                meta["fps"],
                meta["codec"],
                meta["audio_codec"],
                1 if meta["has_audio"] else 0,
                settings.get("analysis_sensitivity", "normal"),
                now,
                now,
            ),
        )
        conn.commit()
        row = dict(conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone())

    logger.info("Imported match %s (%s)", match_id, orig_name)
    return _format_match_row(row, project_name=proj_title)


@router.get("/{match_id}")
def get_match(match_id: str):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Match not found.")
        proj = conn.execute("SELECT name FROM projects WHERE id = ?", (row["project_id"],)).fetchone()
        return _format_match_row(dict(row), project_name=proj["name"] if proj else None)


@router.patch("/{match_id}/config")
def update_match_config(match_id: str, payload: MatchConfigUpdate):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Match not found.")

        agent = payload.agent if payload.agent is not None else row["agent"]
        username = payload.in_game_username if payload.in_game_username is not None else row["in_game_username"]
        sensitivity = payload.sensitivity if payload.sensitivity is not None else row["sensitivity"]

        conn.execute(
            """
            UPDATE matches
            SET agent = ?, in_game_username = ?, sensitivity = ?, updated_at = ?
            WHERE id = ?
            """,
            (agent, username, sensitivity, utc_now(), match_id),
        )
        if payload.project_name and payload.project_name.strip():
            conn.execute(
                "UPDATE projects SET name = ?, updated_at = ? WHERE id = ?",
                (payload.project_name.strip(), utc_now(), row["project_id"]),
            )
        conn.commit()
        updated = dict(conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone())
        proj = conn.execute("SELECT name FROM projects WHERE id = ?", (updated["project_id"],)).fetchone()
        return _format_match_row(updated, project_name=proj["name"] if proj else None)


@router.post("/{match_id}/reference-screenshots")
async def upload_reference_screenshots(
    match_id: str,
    active_screenshot: Optional[UploadFile] = File(default=None),
    spectator_screenshot: Optional[UploadFile] = File(default=None),
):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Match not found.")

    ref_dir = IMPORTS_DIR / match_id / "refs"
    ref_dir.mkdir(parents=True, exist_ok=True)
    active_path = row["active_ref_path"]
    spec_path = row["spectator_ref_path"]

    for upload, label in ((active_screenshot, "active"), (spectator_screenshot, "spectator")):
        if upload is None or not upload.filename:
            continue
        ext = Path(upload.filename).suffix.lower()
        if ext not in SUPPORTED_IMAGE_EXTENSIONS:
            raise HTTPException(status_code=400, detail=f"Unsupported image extension '{ext}'.")
        target = ref_dir / f"{label}_ref{ext}"
        with target.open("wb") as f:
            f.write(await upload.read())
        await upload.close()
        if label == "active":
            active_path = str(target)
        else:
            spec_path = str(target)

    with get_conn() as conn:
        conn.execute(
            "UPDATE matches SET active_ref_path = ?, spectator_ref_path = ?, updated_at = ? WHERE id = ?",
            (active_path, spec_path, utc_now(), match_id),
        )
        conn.commit()
        updated = dict(conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone())
    return _format_match_row(updated)


class CaptureRefRequest(BaseModel):
    timestamp: float
    kind: str  # 'active' or 'spectator'


@router.post("/{match_id}/capture-reference")
def capture_reference_from_video(match_id: str, req: CaptureRefRequest):
    if req.kind not in ("active", "spectator"):
        raise HTTPException(status_code=400, detail="kind must be 'active' or 'spectator'.")

    with get_conn() as conn:
        row = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Match not found.")

    cap = cv2.VideoCapture(str(row["file_path"]))
    try:
        cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, req.timestamp) * 1000.0)
        ok, frame = cap.read()
        if not ok or frame is None:
            raise HTTPException(status_code=422, detail="Could not extract frame at the requested timestamp.")
    finally:
        cap.release()

    ref_dir = IMPORTS_DIR / match_id / "refs"
    ref_dir.mkdir(parents=True, exist_ok=True)
    target = ref_dir / f"{req.kind}_ref.png"
    cv2.imwrite(str(target), frame)

    col = "active_ref_path" if req.kind == "active" else "spectator_ref_path"
    with get_conn() as conn:
        conn.execute(
            f"UPDATE matches SET {col} = ?, updated_at = ? WHERE id = ?",
            (str(target), utc_now(), match_id),
        )
        conn.commit()
        updated = dict(conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone())
    return _format_match_row(updated)


@router.get("/{match_id}/reference/{kind}")
def get_reference_screenshot(match_id: str, kind: str):
    if kind not in ("active", "spectator"):
        raise HTTPException(status_code=400, detail="kind must be 'active' or 'spectator'")
    with get_conn() as conn:
        row = conn.execute("SELECT active_ref_path, spectator_ref_path FROM matches WHERE id = ?", (match_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Match not found.")
    path_str = row["active_ref_path"] if kind == "active" else row["spectator_ref_path"]
    if not path_str or not Path(path_str).exists():
        raise HTTPException(status_code=404, detail="Reference screenshot not set.")
    return FileResponse(path_str)


@router.delete("/{match_id}")
def delete_match(match_id: str):
    deleted = _delete_match_internal(match_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Match not found.")
    return {"deleted": True, "match_id": match_id}


def _delete_match_internal(match_id: str) -> bool:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()
        if not row:
            return False
        proj_id = row["project_id"]
        conn.execute("DELETE FROM projects WHERE id = ?", (proj_id,))
        conn.commit()
    shutil.rmtree(IMPORTS_DIR / match_id, ignore_errors=True)
    return True


@router.get("/{match_id}/video")
def stream_match_video(match_id: str, request: Request):
    with get_conn() as conn:
        row = conn.execute("SELECT file_path FROM matches WHERE id = ?", (match_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Match not found.")
    video_path = Path(row["file_path"])
    if not video_path.exists():
        raise HTTPException(status_code=404, detail="Video file missing from disk.")
    return _range_video_response(video_path, request)


def _range_video_response(file_path: Path, request: Request):
    file_size = file_path.stat().st_size
    ext = file_path.suffix.lower()
    media_type = {
        ".mp4": "video/mp4",
        ".m4v": "video/mp4",
        ".mov": "video/quicktime",
        ".mkv": "video/x-matroska",
        ".webm": "video/webm",
        ".avi": "video/x-msvideo",
    }.get(ext, "application/octet-stream")

    range_header = request.headers.get("range")
    if not range_header:
        return FileResponse(str(file_path), media_type=media_type)

    try:
        unit, range_spec = range_header.strip().split("=", 1)
        if unit != "bytes":
            raise ValueError()
        start_str, end_str = range_spec.split("-", 1)
        start = int(start_str) if start_str else 0
        end = int(end_str) if end_str else min(start + 4 * 1024 * 1024 - 1, file_size - 1)
    except ValueError:
        return FileResponse(str(file_path), media_type=media_type)

    start = max(0, start)
    end = min(file_size - 1, end)
    chunk_len = end - start + 1

    def iter_bytes():
        with file_path.open("rb") as f:
            f.seek(start)
            remaining = chunk_len
            while remaining > 0:
                buf = f.read(min(256 * 1024, remaining))
                if not buf:
                    break
                remaining -= len(buf)
                yield buf

    headers = {
        "Content-Range": f"bytes {start}-{end}/{file_size}",
        "Accept-Ranges": "bytes",
        "Content-Length": str(chunk_len),
    }
    return StreamingResponse(iter_bytes(), status_code=206, headers=headers, media_type=media_type)
