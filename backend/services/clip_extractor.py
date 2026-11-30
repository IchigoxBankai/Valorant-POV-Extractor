from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import Any, Dict, List

from backend.database.db import get_all_settings, get_conn, utc_now
from backend.utils.ffmpeg_utils import extract_clip_ffmpeg, generate_thumbnail_ffmpeg
from backend.utils.file_utils import CLIPS_DIR, THUMBNAILS_DIR, new_id

logger = logging.getLogger("valo_pov.extractor")

_EXTRACT_GUARD = threading.Lock()
_EXTRACT_ACTIVE: set[str] = set()


class ExtractionInProgressError(RuntimeError):
    pass


def compute_kill_extraction_ranges(
    segments: List[Dict[str, Any]],
    kill_timestamps: List[float],
    match_duration: float,
    kill_pre_padding: float = 4.0,
    kill_post_padding: float = 2.0,
    gap_merge_seconds: float = 2.0,
    include_uncertain: bool = False,
) -> List[Dict[str, Any]]:
    """
    Build tight highlight windows around confirmed player kills while strictly respecting
    Active POV segment boundaries so spectating/transition frames are NEVER included.
    - Adjacent kills within `gap_merge_seconds` in the same Active POV span merge into one multi-kill clip.
    - Manually marked ACTIVE_POV segments with no auto kill events are also preserved if `is_manual`.
    """
    ordered = sorted(segments, key=lambda s: float(s["start_time"]))
    target_states = {"ACTIVE_POV", "UNCERTAIN"} if include_uncertain else {"ACTIVE_POV"}

    # Cluster nearby kill timestamps <= 2.2s apart (same kill banner staying on screen)
    clustered_kills: List[float] = []
    for kt in sorted(kill_timestamps):
        if not clustered_kills or kt - clustered_kills[-1] > 2.2:
            clustered_kills.append(kt)

    candidates: List[Dict[str, Any]] = []
    for seg in ordered:
        if seg["state"] not in target_states:
            continue
        seg_start = float(seg["start_time"])
        seg_end = float(seg["end_time"])

        # Collect kill timestamps stored on the segment OR from analysis_samples
        signals = seg.get("signals_json")
        if isinstance(signals, str):
            try:
                signals = json.loads(signals)
            except json.JSONDecodeError:
                signals = {}
        elif not isinstance(signals, dict):
            signals = {}

        seg_kills = [
            kt for kt in clustered_kills if seg_start - 0.4 <= kt <= seg_end + 0.4
        ]
        for kt in signals.get("kill_timestamps") or []:
            if not any(abs(kt - existing) <= 2.2 for existing in seg_kills):
                seg_kills.append(float(kt))
        seg_kills.sort()

        if not seg_kills:
            # If the user manually marked this segment ACTIVE_POV, preserve it!
            if bool(seg.get("is_manual")):
                candidates.append(
                    {
                        "segment_id": seg["id"],
                        "start_time": round(seg_start, 3),
                        "end_time": round(seg_end, 3),
                        "raw_end": seg_end,
                        "confidence": float(seg["confidence"]),
                        "duration_weight": max(0.01, seg_end - seg_start),
                        "kill_count": 0,
                    }
                )
            continue

        # Build padded kill windows strictly clamped within [seg_start, seg_end]
        for kt in seg_kills:
            win_s = max(0.0, seg_start, kt - kill_pre_padding)
            win_e = min(match_duration, seg_end, kt + kill_post_padding)
            if win_e - win_s < 0.8:
                continue

            if (
                candidates
                and candidates[-1]["segment_id"] == seg["id"]
                and win_s - candidates[-1]["end_time"] <= gap_merge_seconds
            ):
                candidates[-1]["end_time"] = round(max(candidates[-1]["end_time"], win_e), 3)
                candidates[-1]["kill_count"] += 1
            else:
                candidates.append(
                    {
                        "segment_id": seg["id"],
                        "start_time": round(win_s, 3),
                        "end_time": round(win_e, 3),
                        "raw_end": seg_end,
                        "confidence": float(seg["confidence"]),
                        "duration_weight": max(0.01, win_e - win_s),
                        "kill_count": 1,
                    }
                )

    return candidates


def compute_padded_extraction_ranges(
    segments: List[Dict[str, Any]],
    match_duration: float,
    padding_before: float,
    padding_after: float,
    gap_merge_seconds: float,
    include_uncertain: bool = False,
) -> List[Dict[str, Any]]:
    ordered = sorted(segments, key=lambda s: float(s["start_time"]))
    target_states = {"ACTIVE_POV", "UNCERTAIN"} if include_uncertain else {"ACTIVE_POV"}

    candidates: List[Dict[str, Any]] = []
    for idx, seg in enumerate(ordered):
        if seg["state"] not in target_states:
            continue
        start_t = float(seg["start_time"])
        end_t = float(seg["end_time"])

        prev_seg = ordered[idx - 1] if idx > 0 else None
        next_seg = ordered[idx + 1] if idx + 1 < len(ordered) else None

        pad_b = padding_before
        if prev_seg and prev_seg["state"] in ("SPECTATING", "ROUND_TRANSITION"):
            pad_b = 0.0
        elif prev_seg and prev_seg["state"] == "DEATH_STATE":
            pad_b = min(padding_before, 0.25)

        pad_a = padding_after
        if next_seg and next_seg["state"] in ("SPECTATING", "ROUND_TRANSITION"):
            pad_a = 0.0
        elif next_seg and next_seg["state"] == "DEATH_STATE":
            pad_a = min(padding_after, 0.25)

        adj_start = max(0.0, start_t - pad_b)
        adj_end = min(match_duration, end_t + pad_a)
        if adj_end - adj_start < 0.3:
            continue

        if candidates:
            prev_c = candidates[-1]
            gap = adj_start - prev_c["end_time"]
            between_states = [
                s["state"]
                for s in ordered
                if float(s["start_time"]) >= prev_c["raw_end"] - 0.05
                and float(s["end_time"]) <= start_t + 0.05
                and s["state"] not in target_states
            ]
            has_blocking_state = any(st in ("SPECTATING", "ROUND_TRANSITION", "DEATH_STATE") for st in between_states)
            if gap <= gap_merge_seconds and not has_blocking_state:
                total_w = prev_c["duration_weight"] + (end_t - start_t)
                prev_c["confidence"] = (
                    prev_c["confidence"] * prev_c["duration_weight"] + float(seg["confidence"]) * (end_t - start_t)
                ) / max(0.01, total_w)
                prev_c["duration_weight"] = total_w
                prev_c["end_time"] = max(prev_c["end_time"], adj_end)
                prev_c["raw_end"] = end_t
                continue

        candidates.append(
            {
                "segment_id": seg["id"],
                "start_time": round(adj_start, 3),
                "end_time": round(adj_end, 3),
                "raw_end": end_t,
                "confidence": float(seg["confidence"]),
                "duration_weight": max(0.01, end_t - start_t),
            }
        )
    return candidates


def extract_clips_for_match(
    match_id: str,
    padding_before: float,
    padding_after: float,
    gap_merge_seconds: float,
    include_uncertain: bool = False,
    kills_only: bool = True,
    kill_pre_padding: float = 4.0,
    kill_post_padding: float = 2.0,
    stream_copy: bool = False,
    replace_existing: bool = True,
) -> Dict[str, Any]:
    with _EXTRACT_GUARD:
        if match_id in _EXTRACT_ACTIVE:
            raise ExtractionInProgressError(
                "Clip extraction is already running for this match. Please wait for it to finish."
            )
        _EXTRACT_ACTIVE.add(match_id)

    try:
        settings = get_all_settings()
        hw_pref = settings.get("hw_acceleration", "auto")

        with get_conn() as conn:
            match = conn.execute("SELECT * FROM matches WHERE id = ?", (match_id,)).fetchone()
            if not match:
                raise KeyError("Match not found")
            seg_rows = conn.execute(
                "SELECT * FROM segments WHERE match_id = ? ORDER BY start_time ASC",
                (match_id,),
            ).fetchall()
            segments = [dict(r) for r in seg_rows]
            kill_rows = conn.execute(
                "SELECT timestamp FROM analysis_samples WHERE match_id = ? AND reasons_json LIKE '%kill_event%' ORDER BY timestamp ASC",
                (match_id,),
            ).fetchall()
            kill_timestamps = [float(kr["timestamp"]) for kr in kill_rows]

        source_path = Path(match["file_path"])
        if not source_path.exists():
            raise RuntimeError(f"Original match video file missing: {source_path}")

        if kills_only:
            ranges = compute_kill_extraction_ranges(
                segments=segments,
                kill_timestamps=kill_timestamps,
                match_duration=float(match["duration"]),
                kill_pre_padding=kill_pre_padding,
                kill_post_padding=kill_post_padding,
                gap_merge_seconds=gap_merge_seconds,
                include_uncertain=include_uncertain,
            )
        else:
            ranges = compute_padded_extraction_ranges(
                segments=segments,
                match_duration=float(match["duration"]),
                padding_before=padding_before,
                padding_after=padding_after,
                gap_merge_seconds=gap_merge_seconds,
                include_uncertain=include_uncertain,
            )

        match_clips_dir = CLIPS_DIR / match_id
        match_thumbs_dir = THUMBNAILS_DIR / match_id
        match_clips_dir.mkdir(parents=True, exist_ok=True)
        match_thumbs_dir.mkdir(parents=True, exist_ok=True)

        created_clips: List[Dict[str, Any]] = []
        used_encoder = "none"
        now = utc_now()

        for idx, rng in enumerate(ranges, start=1):
            clip_id = new_id("clip")
            kc = int(rng.get("kill_count") or 0)
            clip_name = f"Clip_{idx:03d}" if kc <= 1 else f"Clip_{idx:03d}_{kc}K"
            out_path = match_clips_dir / f"{clip_id}_{clip_name}.mp4"
            thumb_path = match_thumbs_dir / f"{clip_id}.jpg"

            used_encoder = extract_clip_ffmpeg(
                source_path=source_path,
                output_path=out_path,
                start_time=rng["start_time"],
                end_time=rng["end_time"],
                has_audio=bool(match["has_audio"]),
                hw_preference=hw_pref,
                stream_copy=stream_copy,
            )
            clip_duration = round(max(0.1, rng["end_time"] - rng["start_time"]), 3)
            thumb_ts = min(max(0.1, clip_duration * 0.5), max(0.1, clip_duration - 0.1))
            has_thumb = generate_thumbnail_ffmpeg(out_path, thumb_path, timestamp=thumb_ts)

            row_data = {
                "id": clip_id,
                "match_id": match_id,
                "project_id": match["project_id"],
                "segment_id": rng["segment_id"],
                "clip_index": idx,
                "name": clip_name,
                "file_path": str(out_path),
                "thumbnail_path": str(thumb_path) if has_thumb else None,
                "match_start_time": rng["start_time"],
                "match_end_time": rng["end_time"],
                "trim_start": 0.0,
                "trim_end": clip_duration,
                "duration": clip_duration,
                "width": int(match["width"]),
                "height": int(match["height"]),
                "fps": float(match["fps"]),
                "confidence": round(float(rng["confidence"]), 4),
                "status": "unreviewed",
                "sort_order": idx - 1,
                "created_at": now,
                "updated_at": now,
            }
            created_clips.append(row_data)

        old_files_to_unlink: List[Path] = []
        with get_conn() as conn:
            if replace_existing:
                old_clips = conn.execute(
                    "SELECT file_path, thumbnail_path FROM clips WHERE match_id = ?", (match_id,)
                ).fetchall()
                for oc in old_clips:
                    if oc["file_path"]:
                        old_files_to_unlink.append(Path(oc["file_path"]))
                    if oc["thumbnail_path"]:
                        old_files_to_unlink.append(Path(oc["thumbnail_path"]))
                conn.execute("DELETE FROM clips WHERE match_id = ?", (match_id,))

            for c in created_clips:
                conn.execute(
                    """
                    INSERT INTO clips (
                        id, match_id, project_id, segment_id, clip_index, name, file_path, thumbnail_path,
                        match_start_time, match_end_time, trim_start, trim_end, duration,
                        width, height, fps, confidence, status, sort_order, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        c["id"], c["match_id"], c["project_id"], c["segment_id"], c["clip_index"],
                        c["name"], c["file_path"], c["thumbnail_path"],
                        c["match_start_time"], c["match_end_time"], c["trim_start"], c["trim_end"],
                        c["duration"], c["width"], c["height"], c["fps"], c["confidence"],
                        c["status"], c["sort_order"], c["created_at"], c["updated_at"],
                    ),
                )
            conn.execute(
                "UPDATE matches SET hw_accel_used = ?, updated_at = ? WHERE id = ?",
                (used_encoder, utc_now(), match_id),
            )
            conn.execute(
                "UPDATE projects SET status = 'extracted', updated_at = ? WHERE id = ?",
                (utc_now(), match["project_id"]),
            )
            conn.commit()

        for fp in old_files_to_unlink:
            fp.unlink(missing_ok=True)

        logger.info("Extracted %d clips for match %s using %s", len(created_clips), match_id, used_encoder)
        return {
            "match_id": match_id,
            "extracted_count": len(created_clips),
            "encoder_used": used_encoder,
            "clips": created_clips,
        }
    finally:
        with _EXTRACT_GUARD:
            _EXTRACT_ACTIVE.discard(match_id)
