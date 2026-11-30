from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import Callable, Iterator, List, Optional, Tuple

import cv2
import numpy as np

from backend.utils.ffmpeg_utils import find_ffmpeg, find_ffprobe

logger = logging.getLogger("valo_pov.sampler")

SAMPLE_W = 960
SAMPLE_H = 540


class AdaptiveFrameSampler:
    """
    Fast, VFR-accurate streaming frame sampler powered by FFmpeg rawvideo pipes.
    - Uses FFprobe packet scan + `-skip_frame nokey` keyframe decoding in Normal mode when
      keyframe spacing is <= 1.6s (decodes an 18-minute 80fps video in ~12 seconds with exact PTS).
    - Falls back to sequential FFmpeg `fps=1` (normal) or `fps=2` (high) decoding when keyframes
      are sparse or High sensitivity is selected — never relies on OpenCV frame_idx/fps math that
      drifts on Variable Frame Rate (VFR) mobile recordings.
    """

    def __init__(self, file_path: Path, duration: float, fps: float, sensitivity: str = "normal") -> None:
        self.file_path = file_path
        self.duration = max(0.0, duration)
        self.fps = max(1.0, fps)
        self.sensitivity = sensitivity
        self.base_step_sec = 0.5 if sensitivity == "high" else 0.8

    def _get_keyframe_timestamps(self, start_time: float = 0.0) -> List[float]:
        try:
            ffprobe = find_ffprobe()
            cmd = [
                ffprobe,
                "-v", "error",
                "-select_streams", "v:0",
                "-show_entries", "packet=pts_time,flags",
                "-of", "csv=p=0",
                str(self.file_path),
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            if res.returncode != 0:
                return []
            ts_list: List[float] = []
            for line in res.stdout.splitlines():
                parts = line.split(",")
                if len(parts) >= 2 and "K" in parts[1]:
                    try:
                        t = float(parts[0])
                        if t >= start_time - 0.05:
                            ts_list.append(round(t, 3))
                    except ValueError:
                        continue
            return ts_list
        except Exception as exc:
            logger.debug("Keyframe probe failed, using sequential fps pipe: %s", exc)
            return []

    def iter_coarse_samples(
        self,
        start_time: float = 0.0,
        cancel_check: Optional[Callable[[], bool]] = None,
    ) -> Iterator[Tuple[float, np.ndarray]]:
        """
        Stream frames sequentially at 960x540 with accurate timestamps.
        """
        try:
            ffmpeg = find_ffmpeg()
        except RuntimeError:
            yield from self._fallback_opencv_samples(start_time, cancel_check)
            return

        use_nokey = False
        keyframe_ts: List[float] = []
        if self.sensitivity == "normal" and self.duration >= 15.0:
            all_k = self._get_keyframe_timestamps(start_time=0.0)
            if len(all_k) >= 10:
                avg_gap = self.duration / len(all_k)
                if avg_gap <= 0.85:
                    use_nokey = True
                    keyframe_ts = [t for t in all_k if t >= start_time - 0.05]

        frame_bytes = SAMPLE_W * SAMPLE_H * 3

        if use_nokey and keyframe_ts:
            cmd = [ffmpeg, "-v", "error", "-skip_frame", "nokey"]
            if start_time > 0.1:
                cmd.extend(["-ss", f"{start_time:.3f}"])
            cmd.extend([
                "-i", str(self.file_path),
                "-fps_mode", "passthrough",
                "-vf", f"scale={SAMPLE_W}:{SAMPLE_H}",
                "-f", "rawvideo",
                "-pix_fmt", "bgr24",
                "-",
            ])
            logger.info("Using fast FFmpeg keyframe-only scan (%d keyframes)", len(keyframe_ts))
            proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            try:
                idx = 0
                while True:
                    if cancel_check and cancel_check():
                        proc.terminate()
                        break
                    buf = proc.stdout.read(frame_bytes) if proc.stdout else b""
                    if len(buf) < frame_bytes:
                        break
                    ts = keyframe_ts[idx] if idx < len(keyframe_ts) else round(
                        start_time + idx * (self.duration / max(1, len(keyframe_ts))), 3
                    )
                    frame = np.frombuffer(buf, dtype=np.uint8).reshape((SAMPLE_H, SAMPLE_W, 3)).copy()
                    yield ts, frame
                    idx += 1
            finally:
                if proc.stdout:
                    proc.stdout.close()
                if proc.poll() is None:
                    proc.terminate()
                proc.wait(timeout=5)
            return

        # High sensitivity or sparse-keyframe video: sequential FFmpeg fps filter
        sample_fps = 2.0 if self.sensitivity == "high" else 1.5
        cmd = [ffmpeg, "-v", "error"]
        if start_time > 0.1:
            cmd.extend(["-ss", f"{start_time:.3f}"])
        cmd.extend([
            "-i", str(self.file_path),
            "-vf", f"fps={sample_fps},scale={SAMPLE_W}:{SAMPLE_H}",
            "-f", "rawvideo",
            "-pix_fmt", "bgr24",
            "-",
        ])
        logger.info("Using sequential FFmpeg scan at %.2f fps", sample_fps)
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        try:
            idx = 0
            while True:
                if cancel_check and cancel_check():
                    proc.terminate()
                    break
                buf = proc.stdout.read(frame_bytes) if proc.stdout else b""
                if len(buf) < frame_bytes:
                    break
                ts = round(start_time + (idx / sample_fps), 3)
                if ts > self.duration + 0.5:
                    break
                frame = np.frombuffer(buf, dtype=np.uint8).reshape((SAMPLE_H, SAMPLE_W, 3)).copy()
                yield ts, frame
                idx += 1
        finally:
            if proc.stdout:
                proc.stdout.close()
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=5)

    def _fallback_opencv_samples(
        self,
        start_time: float = 0.0,
        cancel_check: Optional[Callable[[], bool]] = None,
    ) -> Iterator[Tuple[float, np.ndarray]]:
        cap = cv2.VideoCapture(str(self.file_path))
        if not cap.isOpened():
            raise RuntimeError(f"Unable to open video for sampling: {self.file_path}")
        try:
            t = start_time
            while t <= self.duration:
                if cancel_check and cancel_check():
                    break
                cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000.0)
                ok, frame = cap.read()
                if not ok or frame is None:
                    break
                actual_ms = cap.get(cv2.CAP_PROP_POS_MSEC)
                ts = round(actual_ms / 1000.0, 3) if actual_ms > 0 else round(t, 3)
                yield ts, cv2.resize(frame, (SAMPLE_W, SAMPLE_H), interpolation=cv2.INTER_AREA)
                t += self.base_step_sec
        finally:
            cap.release()
