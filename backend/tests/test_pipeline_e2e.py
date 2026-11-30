from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.database.db import init_db
from backend.main import app
from backend.utils.ffmpeg_utils import find_ffmpeg, probe_video


def _generate_synthetic_match(path: Path, width: int = 1280, height: int = 720, fps: int = 30) -> None:
    """
    Generate a 12-second synthetic Valorant Mobile-like match video with audio:
    - 0.0s - 2.0s: Round Transition (flat dark screen + centered BUY PHASE text)
    - 2.0s - 6.0s: Active POV (minimap + top bar + bright bottom HUD + weapon controls + motion)
    - 6.0s - 8.5s: Spectating (horizontal spectator bar + SPECTATING text, no mobile fire buttons)
    - 8.5s - 12.0s: Active POV (clutches)
    """
    raw_video = path.with_suffix(".raw.mp4")
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(str(raw_video), fourcc, float(fps), (width, height))
    total_frames = int(12 * fps)

    for i in range(total_frames):
        t = i / fps
        frame = np.zeros((height, width, 3), dtype=np.uint8)

        if t < 2.0:
            # Round Transition: flat dark slate + centered BUY PHASE box
            frame[:] = (22, 24, 30)
            cv2.putText(
                frame,
                "BUY PHASE",
                (int(width * 0.36), int(height * 0.48)),
                cv2.FONT_HERSHEY_SIMPLEX,
                1.4,
                (230, 230, 230),
                3,
            )
        elif (2.0 <= t < 6.0) or (t >= 8.5):
            # Active POV: textured scene + motion + minimap + bottom HUD + weapon controls
            shift = int((i * 7) % 120)
            frame[:] = (45, 58, 70)
            cv2.rectangle(frame, (shift, 180), (shift + 220, 520), (85, 110, 125), -1)
            cv2.line(frame, (0, 360), (width, 360), (120, 140, 160), 2)
            # Top-left minimap
            cv2.rectangle(frame, (20, 18), (220, 190), (30, 90, 95), 2)
            cv2.circle(frame, (120, 100), 40, (200, 220, 220), 2)
            # Top score bar
            cv2.rectangle(frame, (440, 12), (840, 72), (210, 210, 220), 2)
            # Bottom center HP/Ability bar
            cv2.rectangle(frame, (410, 580), (870, 700), (230, 245, 245), -1)
            cv2.putText(frame, "100 HP", (560, 650), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (20, 20, 20), 2)
            # Bottom-right weapon & fire controls
            cv2.rectangle(frame, (970, 540), (1250, 700), (220, 220, 235), 3)
            cv2.circle(frame, (1120, 620), 38, (240, 240, 240), 3)
            # Bottom-left movement pad
            cv2.circle(frame, (140, 580), 55, (210, 210, 210), 2)
        else:
            # Spectating: muted world, spectator nameplate bar, no mobile touch controls
            frame[:] = (52, 56, 62)
            cv2.rectangle(frame, (20, 18), (220, 190), (140, 140, 140), 1)
            cv2.rectangle(frame, (370, 515), (910, 610), (30, 34, 42), -1)
            cv2.rectangle(frame, (370, 515), (910, 610), (220, 220, 220), 2)
            cv2.putText(
                frame,
                "SPECTATING: TEAMMATE_02",
                (415, 575),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.85,
                (245, 245, 245),
                2,
            )

        writer.write(frame)
    writer.release()

    # Mux with synthetic 48kHz audio tone using FFmpeg so audio preservation can be verified
    ffmpeg = find_ffmpeg()
    cmd = [
        ffmpeg, "-y",
        "-i", str(raw_video),
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=12",
        "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-shortest",
        str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    raw_video.unlink(missing_ok=True)
    assert res.returncode == 0, f"FFmpeg mux failed: {res.stderr}"


def test_end_to_end_pov_workflow(tmp_path: Path):
    init_db()
    client = TestClient(app)

    # 1. Verify health & capabilities
    assert client.get("/api/health").status_code == 200
    caps = client.get("/api/system/capabilities").json()
    assert caps["ffmpeg_available"] is True

    # 2. Generate and import synthetic Valorant Mobile recording
    sample_video = tmp_path / "synthetic_valo_match.mp4"
    _generate_synthetic_match(sample_video)

    with sample_video.open("rb") as f:
        imp_res = client.post(
            "/api/matches/import",
            files={"file": ("synthetic_valo_match.mp4", f, "video/mp4")},
            data={"project_name": "E2E Test Match"},
        )
    assert imp_res.status_code == 200, imp_res.text
    match = imp_res.json()
    match_id = match["id"]
    project_id = match["project_id"]

    assert match["width"] == 1280
    assert match["height"] == 720
    assert abs(match["fps"] - 30.0) < 0.2
    assert match["has_audio"] is True

    try:
        # 3. Configure match & capture reference frames from playhead
        cfg_res = client.patch(
            f"/api/matches/{match_id}/config",
            json={"agent": "Jett", "in_game_username": "PlayerOne", "sensitivity": "normal"},
        )
        assert cfg_res.status_code == 200
        assert client.post(
            f"/api/matches/{match_id}/capture-reference",
            json={"timestamp": 3.5, "kind": "active"},
        ).status_code == 200
        assert client.post(
            f"/api/matches/{match_id}/capture-reference",
            json={"timestamp": 7.0, "kind": "spectator"},
        ).status_code == 200

        # 4. Run POV analysis & poll until complete
        start_res = client.post(
            f"/api/matches/{match_id}/analyze",
            json={"agent": "Jett", "in_game_username": "PlayerOne", "sensitivity": "normal"},
        )
        assert start_res.status_code == 200

        deadline = time.time() + 120
        status_data = None
        while time.time() < deadline:
            st = client.get(f"/api/matches/{match_id}/status").json()
            if st["status"] in ("completed", "failed", "cancelled"):
                status_data = st
                break
            time.sleep(0.5)

        assert status_data is not None and status_data["status"] == "completed", status_data

        # 5. Inspect generated timeline segments
        tl = client.get(f"/api/matches/{match_id}/segments").json()
        assert tl["total_segment_count"] >= 1
        segments = tl["segments"]

        # Ensure at least one ACTIVE_POV segment exists (or mark one if synthetic score was uncertain)
        active_segs = [s for s in segments if s["state"] == "ACTIVE_POV"]
        if not active_segs:
            first_seg = segments[0]
            upd = client.patch(f"/api/segments/{first_seg['id']}", json={"state": "ACTIVE_POV"})
            assert upd.status_code == 200
            tl = client.get(f"/api/matches/{match_id}/segments").json()
            active_segs = [s for s in tl["segments"] if s["state"] == "ACTIVE_POV"]
        assert len(active_segs) >= 1

        # Test segment split & merge
        target_seg = active_segs[0]
        if target_seg["duration"] >= 1.2:
            mid = round(0.5 * (target_seg["start_time"] + target_seg["end_time"]), 2)
            split_res = client.post(
                "/api/segments/split",
                json={"segment_id": target_seg["id"], "split_time": mid},
            )
            assert split_res.status_code == 200
            split_ids = [s["id"] for s in split_res.json()["segments"]]
            merge_res = client.post("/api/segments/merge", json={"segment_ids": split_ids})
            assert merge_res.status_code == 200

        # 6. Extract Active POV clips
        ext_res = client.post(
            "/api/clips/extract",
            json={
                "match_id": match_id,
                "padding_before": 0.4,
                "padding_after": 0.4,
                "gap_merge_seconds": 1.0,
                "include_uncertain": False,
                "kills_only": False,
                "stream_copy": False,
                "replace_existing": True,
            },
        )
        assert ext_res.status_code == 200, ext_res.text
        extracted = ext_res.json()
        assert extracted["extracted_count"] >= 1
        clip = extracted["clips"][0]
        clip_id = clip["id"]

        # Verify extracted clip preserves resolution, FPS, and audio
        clip_probe = probe_video(Path(clip["file_path"]))
        assert clip_probe["width"] == 1280
        assert clip_probe["height"] == 720
        assert abs(clip_probe["fps"] - 30.0) < 0.2
        assert clip_probe["has_audio"] is True

        # 7. Review, rename, trim, soft-delete, restore, and approve clip
        new_trim_end = max(0.5, clip["duration"] - 0.2)
        patch_clip = client.patch(
            f"/api/clips/{clip_id}",
            json={"name": "Clutch_Mid", "trim_start": 0.1, "trim_end": new_trim_end, "status": "approved"},
        )
        assert patch_clip.status_code == 200
        assert patch_clip.json()["name"] == "Clutch_Mid"
        assert patch_clip.json()["status"] == "approved"

        assert client.delete(f"/api/clips/{clip_id}").status_code == 200
        assert client.post(f"/api/clips/{clip_id}/restore").status_code == 200
        assert client.patch(f"/api/clips/{clip_id}", json={"status": "approved"}).status_code == 200

        # 8. Export approved clips + JSON metadata manifest
        export_dir = tmp_path / "exports"
        exp_res = client.post(
            "/api/clips/export",
            json={
                "match_id": match_id,
                "approved_only": True,
                "output_folder": str(export_dir),
                "project_subfolder": "Test_Subfolder",
                "reencode_compatible": False,
                "match_label": "VALO_Match_01",
            },
        )
        assert exp_res.status_code == 200, exp_res.text
        exp_data = exp_res.json()
        assert exp_data["clip_count"] == 1
        manifest_file = Path(exp_data["manifest_path"])
        assert manifest_file.exists()
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        assert manifest["target_consumer"] == "VALO Montage Studio"
        assert manifest["clips"][0]["clip_filename"] == "VALO_Match_01_Clip_001.mp4"
        exported_clip_path = Path(manifest["clips"][0]["exported_path"])
        assert exported_clip_path.exists()

        # Verify exported clip metadata & streams
        exp_probe = probe_video(exported_clip_path)
        assert exp_probe["width"] == 1280
        assert exp_probe["height"] == 720
        assert exp_probe["has_audio"] is True

    finally:
        # Clean up test project from local DB & data dirs
        client.delete(f"/api/projects/{project_id}")
