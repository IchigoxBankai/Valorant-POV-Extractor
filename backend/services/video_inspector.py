from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict

import cv2

from backend.utils.ffmpeg_utils import probe_video

logger = logging.getLogger("valo_pov.inspector")


def inspect_video_file(file_path: Path) -> Dict[str, Any]:
    """
    Inspect a video recording using FFprobe and validate frame readability with OpenCV.
    Raises RuntimeError with a clear user-facing message if unreadable or corrupted.
    """
    if not file_path.exists():
        raise RuntimeError(f"Video file does not exist: {file_path}")

    file_size = file_path.stat().st_size
    if file_size <= 0:
        raise RuntimeError("Video file is empty (0 bytes).")

    meta = probe_video(file_path)

    cap = cv2.VideoCapture(str(file_path))
    try:
        if not cap.isOpened():
            raise RuntimeError("OpenCV could not open the video stream. The file may be corrupted or unsupported.")
        ok, frame = cap.read()
        if not ok or frame is None:
            raise RuntimeError("Video stream opened, but no readable video frames were found.")
    finally:
        cap.release()

    meta["file_size"] = file_size
    logger.info(
        "Inspected video %s: %sx%s @ %.2ffps, duration=%.2fs, codec=%s, audio=%s",
        file_path.name,
        meta["width"],
        meta["height"],
        meta["fps"],
        meta["duration"],
        meta["codec"],
        meta["has_audio"],
    )
    return meta
