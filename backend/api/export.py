from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.database.db import get_all_settings, get_conn, update_settings
from backend.models.clip import ClipExportRequest, SettingsUpdateRequest
from backend.services.export_manager import export_clips
from backend.services.hud_detector import YOLODetectorAdapter, load_hud_config
from backend.services.ocr_service import ocr_service
from backend.utils.ffmpeg_utils import detect_hardware_encoder, find_ffmpeg
from backend.utils.file_utils import (
    CLIPS_DIR,
    IMPORTS_DIR,
    TEMP_DIR,
    clear_temp_files,
    get_dir_size_bytes,
    open_folder_in_explorer,
)

router = APIRouter(tags=["export-settings"])


@router.post("/api/clips/export")
def post_export_clips(payload: ClipExportRequest):
    try:
        return export_clips(
            match_id=payload.match_id,
            clip_ids=payload.clip_ids,
            approved_only=payload.approved_only,
            output_folder=payload.output_folder,
            project_subfolder=payload.project_subfolder,
            reencode_compatible=payload.reencode_compatible,
            match_label=payload.match_label,
        )
    except KeyError:
        raise HTTPException(status_code=404, detail="Match not found.")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.get("/api/exports")
def list_exports(match_id: Optional[str] = None):
    with get_conn() as conn:
        if match_id:
            rows = conn.execute(
                "SELECT * FROM exports WHERE match_id = ? ORDER BY created_at DESC",
                (match_id,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM exports ORDER BY created_at DESC LIMIT 20").fetchall()
    return {
        "exports": [
            {
                "id": r["id"],
                "project_id": r["project_id"],
                "match_id": r["match_id"],
                "output_dir": r["output_dir"],
                "manifest_path": r["manifest_path"],
                "clip_count": int(r["clip_count"]),
                "reencode": bool(r["reencode"]),
                "clips": json.loads(r["clips_json"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ]
    }


class OpenFolderRequest(BaseModel):
    path: str


@router.post("/api/system/open-folder")
def post_open_folder(payload: OpenFolderRequest):
    folder = Path(payload.path)
    if not folder.exists():
        raise HTTPException(status_code=404, detail="Folder does not exist.")
    ok = open_folder_in_explorer(folder)
    if not ok:
        raise HTTPException(status_code=500, detail="Could not open folder in OS file explorer.")
    return {"opened": True, "path": str(folder)}


@router.get("/api/settings")
def get_settings():
    return get_all_settings()


@router.patch("/api/settings")
def patch_settings(payload: SettingsUpdateRequest):
    updates = {
        "default_export_folder": payload.default_export_folder,
        "default_padding_before": payload.default_padding_before,
        "default_padding_after": payload.default_padding_after,
        "analysis_sensitivity": payload.analysis_sensitivity,
        "hw_acceleration": payload.hw_acceleration,
        "min_active_duration": payload.min_active_duration,
        "gap_merge_threshold": payload.gap_merge_threshold,
    }
    return update_settings(updates)


@router.post("/api/system/cleanup-temp")
def cleanup_temp():
    result = clear_temp_files()
    return result


@router.get("/api/system/capabilities")
def get_system_capabilities():
    try:
        ffmpeg_path = find_ffmpeg()
        ffmpeg_ok = True
    except RuntimeError:
        ffmpeg_path = None
        ffmpeg_ok = False

    hw_enc = detect_hardware_encoder() if ffmpeg_ok else "unavailable"
    yolo = YOLODetectorAdapter()
    hud_cfg = load_hud_config()

    return {
        "ffmpeg_available": ffmpeg_ok,
        "ffmpeg_path": ffmpeg_path,
        "detected_hw_encoder": hw_enc,
        "paddle_ocr_status": ocr_service.status_message,
        "paddle_ocr_initialized": ocr_service.is_available,
        "yolo_detector": {
            "available": yolo.available,
            "status": yolo.status,
        },
        "hud_regions_count": len(hud_cfg.get("regions", {})),
        "storage": {
            "imports_bytes": get_dir_size_bytes(IMPORTS_DIR),
            "clips_bytes": get_dir_size_bytes(CLIPS_DIR),
            "temp_bytes": get_dir_size_bytes(TEMP_DIR),
        },
    }
