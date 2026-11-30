from __future__ import annotations

import json
import logging
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.database.db import get_all_settings, get_conn, utc_now
from backend.utils.ffmpeg_utils import build_encoder_args, find_ffmpeg, resolve_video_encoder
from backend.utils.file_utils import EXPORTS_DIR, new_id, sanitize_filename

logger = logging.getLogger("valo_pov.export")


def export_clips(
    match_id: str,
    clip_ids: Optional[List[str]] = None,
    approved_only: bool = True,
    output_folder: Optional[str] = None,
    project_subfolder: Optional[str] = None,
    reencode_compatible: bool = False,
    match_label: Optional[str] = None,
) -> Dict[str, Any]:
    settings = get_all_settings()
    base_dir = Path(output_folder.strip()) if output_folder and output_folder.strip() else Path(settings["default_export_folder"])
    hw_pref = settings.get("hw_acceleration", "auto")

    with get_conn() as conn:
        match = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()
        if not match:
            raise KeyError("Match not found")
        project = conn.execute("SELECT * FROM projects WHERE id = ?", (match["project_id"],)).fetchone()
        all_clips = conn.execute(
            "SELECT * FROM clips WHERE match_id = ? AND status != 'deleted' ORDER BY sort_order ASC, clip_index ASC",
            (match_id,),
        ).fetchall()

        # Determine sequential match index for naming VALO_Match_XX_Clip_YYY.mp4
        project_count = conn.execute("SELECT COUNT(*) AS cnt FROM matches WHERE created_at <= ?", (match["created_at"],)).fetchone()["cnt"]

    selected_rows = []
    for c in all_clips:
        if clip_ids is not None:
            if c["id"] in clip_ids:
                selected_rows.append(dict(c))
        elif approved_only:
            if c["status"] == "approved":
                selected_rows.append(dict(c))
        else:
            selected_rows.append(dict(c))

    if not selected_rows:
        raise ValueError("No eligible clips selected or approved for export.")

    sub_name = sanitize_filename(
        project_subfolder or (project["name"] if project else f"Match_{project_count:02d}"),
        fallback=f"Match_{project_count:02d}",
    )
    export_dir = (base_dir if base_dir.is_absolute() else EXPORTS_DIR / base_dir) / sub_name
    export_dir.mkdir(parents=True, exist_ok=True)

    prefix = sanitize_filename(match_label or f"VALO_Match_{project_count:02d}", fallback=f"VALO_Match_{project_count:02d}")

    exported_entries: List[Dict[str, Any]] = []
    ffmpeg = find_ffmpeg()

    for idx, clip in enumerate(selected_rows, start=1):
        src_clip = Path(clip["file_path"])
        if not src_clip.exists():
            raise RuntimeError(f"Clip source missing on disk: {src_clip}")

        out_filename = f"{prefix}_Clip_{idx:03d}.mp4"
        out_path = export_dir / out_filename

        trim_s = max(0.0, float(clip["trim_start"]))
        trim_e = min(float(clip["duration"]), float(clip["trim_end"]))
        if trim_e <= trim_s:
            trim_s = 0.0
            trim_e = float(clip["duration"])
        is_trimmed = (trim_s > 0.02) or (abs(trim_e - float(clip["duration"])) > 0.02)
        final_dur = round(trim_e - trim_s, 3)

        if not is_trimmed and not reencode_compatible:
            shutil.copy2(src_clip, out_path)
            mode = "original_copy"
        else:
            encoder = resolve_video_encoder(hw_pref)
            v_args = build_encoder_args(encoder) if (reencode_compatible or is_trimmed) else ["-c:v", "copy"]
            a_args = ["-c:a", "aac", "-b:a", "192k"] if bool(match["has_audio"]) and reencode_compatible else (
                ["-c:a", "copy"] if bool(match["has_audio"]) else ["-an"]
            )
            cmd = [
                ffmpeg, "-y",
                "-ss", f"{trim_s:.3f}",
                "-i", str(src_clip),
                "-t", f"{final_dur:.3f}",
                *v_args,
                *a_args,
                "-movflags", "+faststart",
                str(out_path),
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
            if res.returncode != 0 and encoder != "libx264":
                # CPU fallback
                cmd_cpu = [
                    ffmpeg, "-y",
                    "-ss", f"{trim_s:.3f}",
                    "-i", str(src_clip),
                    "-t", f"{final_dur:.3f}",
                    *build_encoder_args("libx264"),
                    "-c:a", "aac", "-b:a", "192k" if bool(match["has_audio"]) else "-an",
                    "-movflags", "+faststart",
                    str(out_path),
                ]
                res = subprocess.run(cmd_cpu, capture_output=True, text=True, timeout=600)
            if res.returncode != 0 or not out_path.exists():
                raise RuntimeError(f"Export failed for {clip['name']}: {res.stderr[-400:]}")
            mode = "compatible_reencode" if reencode_compatible else "trimmed_export"

        orig_start = round(float(clip["match_start_time"]) + trim_s, 3)
        orig_end = round(float(clip["match_start_time"]) + trim_e, 3)

        exported_entries.append(
            {
                "clip_id": clip["id"],
                "display_name": clip["name"],
                "original_match_filename": match["filename"],
                "clip_filename": out_filename,
                "exported_path": str(out_path),
                "original_match_start_time": orig_start,
                "original_match_end_time": orig_end,
                "final_clip_duration": final_dur,
                "original_video_resolution": f"{clip['width']}x{clip['height']}",
                "width": int(clip["width"]),
                "height": int(clip["height"]),
                "original_fps": float(clip["fps"]),
                "detection_confidence": float(clip["confidence"]),
                "approval_status": clip["status"],
                "export_mode": mode,
            }
        )

    manifest = {
        "schema_version": "1.0",
        "target_consumer": "VALO Montage Studio",
        "project_id": match["project_id"],
        "match_id": match_id,
        "original_match_filename": match["filename"],
        "exported_at": utc_now(),
        "export_directory": str(export_dir),
        "clip_count": len(exported_entries),
        "clips": exported_entries,
    }
    manifest_path = export_dir / f"{prefix}_metadata.json"
    with manifest_path.open("w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    export_id = new_id("exp")
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO exports (
                id, project_id, match_id, output_dir, manifest_path,
                clip_count, reencode, clips_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                export_id,
                match["project_id"],
                match_id,
                str(export_dir),
                str(manifest_path),
                len(exported_entries),
                1 if reencode_compatible else 0,
                json.dumps(exported_entries),
                utc_now(),
            ),
        )
        conn.execute(
            "UPDATE projects SET status = 'exported', updated_at = ? WHERE id = ?",
            (utc_now(), match["project_id"]),
        )
        conn.commit()

    logger.info("Exported %d clips to %s", len(exported_entries), export_dir)
    return {
        "export_id": export_id,
        "output_dir": str(export_dir),
        "manifest_path": str(manifest_path),
        "clip_count": len(exported_entries),
        "clips": exported_entries,
    }
