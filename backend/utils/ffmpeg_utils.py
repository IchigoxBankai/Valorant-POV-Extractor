from __future__ import annotations

import json
import logging
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger("valo_pov.ffmpeg")

_CACHED_HW_ENCODER: Optional[str] = None
_HW_ENCODER_CHECKED = False


def find_ffmpeg() -> str:
    path = shutil.which("ffmpeg")
    if not path:
        raise RuntimeError("FFmpeg executable not found on PATH. Install FFmpeg and add it to PATH.")
    return path


def find_ffprobe() -> str:
    path = shutil.which("ffprobe")
    if not path:
        raise RuntimeError("FFprobe executable not found on PATH. Install FFmpeg/FFprobe and add it to PATH.")
    return path


def probe_video(file_path: Path) -> Dict[str, Any]:
    ffprobe = find_ffprobe()
    cmd = [
        ffprobe,
        "-v", "error",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        str(file_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if proc.returncode != 0:
        stderr = (proc.stderr or "").strip()
        raise RuntimeError(f"FFprobe failed to inspect video: {stderr or 'Unsupported or corrupted file'}")

    try:
        data = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"FFprobe returned invalid JSON: {exc}") from exc

    streams = data.get("streams", [])
    fmt = data.get("format", {})
    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not video_stream:
        raise RuntimeError("No video stream found in file.")
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    fps = _parse_fps(video_stream.get("avg_frame_rate") or video_stream.get("r_frame_rate"))
    duration = _parse_float(video_stream.get("duration")) or _parse_float(fmt.get("duration")) or 0.0
    width = int(video_stream.get("width") or 0)
    height = int(video_stream.get("height") or 0)
    if width <= 0 or height <= 0:
        raise RuntimeError("Invalid video dimensions detected.")

    return {
        "duration": round(duration, 3),
        "width": width,
        "height": height,
        "fps": round(fps, 3),
        "codec": video_stream.get("codec_name") or "unknown",
        "pix_fmt": video_stream.get("pix_fmt") or "unknown",
        "has_audio": audio_stream is not None,
        "audio_codec": audio_stream.get("codec_name") if audio_stream else None,
        "bitrate": int(fmt.get("bit_rate") or 0),
        "format_name": fmt.get("format_name") or "unknown",
    }


def _parse_fps(rate_str: Optional[str]) -> float:
    if not rate_str:
        return 30.0
    if "/" in rate_str:
        num_s, den_s = rate_str.split("/", 1)
        try:
            num = float(num_s)
            den = float(den_s)
            if den > 0:
                return num / den
        except ValueError:
            return 30.0
    try:
        val = float(rate_str)
        return val if val > 0 else 30.0
    except ValueError:
        return 30.0


def _parse_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    try:
        parsed = float(val)
        return parsed if parsed > 0 else None
    except (TypeError, ValueError):
        return None


def detect_hardware_encoder(force_refresh: bool = False) -> str:
    """Test whether NVENC, AMF, or QSV actually initializes on this Windows machine; fallback to libx264."""
    global _CACHED_HW_ENCODER, _HW_ENCODER_CHECKED
    if _HW_ENCODER_CHECKED and not force_refresh and _CACHED_HW_ENCODER is not None:
        return _CACHED_HW_ENCODER

    ffmpeg = find_ffmpeg()
    candidates = ["h264_nvenc", "h264_amf", "h264_qsv"]
    try:
        proc = subprocess.run(
            [ffmpeg, "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        listed = proc.stdout or ""
    except Exception:
        listed = ""

    for encoder in candidates:
        if encoder not in listed:
            continue
        # Dry-run encode 1 black frame to verify hardware/driver actually works
        test_cmd = [
            ffmpeg,
            "-y",
            "-f", "lavfi",
            "-i", "color=c=black:s=256x144:r=30:d=0.1",
            "-c:v", encoder,
            "-f", "null",
            "-",
        ]
        try:
            res = subprocess.run(test_cmd, capture_output=True, text=True, timeout=10)
            if res.returncode == 0:
                logger.info("Hardware H.264 encoder verified: %s", encoder)
                _CACHED_HW_ENCODER = encoder
                _HW_ENCODER_CHECKED = True
                return encoder
        except Exception:
            continue

    logger.info("Using reliable CPU H.264 encoder: libx264")
    _CACHED_HW_ENCODER = "libx264"
    _HW_ENCODER_CHECKED = True
    return "libx264"


def resolve_video_encoder(hw_preference: str = "auto") -> str:
    pref = (hw_preference or "auto").lower()
    if pref == "cpu":
        return "libx264"
    if pref in ("nvenc", "h264_nvenc"):
        return "h264_nvenc"
    if pref in ("amf", "h264_amf"):
        return "h264_amf"
    if pref in ("qsv", "h264_qsv"):
        return "h264_qsv"
    return detect_hardware_encoder()


def build_encoder_args(encoder: str) -> List[str]:
    if encoder == "h264_nvenc":
        return ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", "18", "-pix_fmt", "yuv420p"]
    if encoder == "h264_amf":
        return ["-c:v", "h264_amf", "-quality", "quality", "-qp_i", "18", "-qp_p", "18", "-pix_fmt", "yuv420p"]
    if encoder == "h264_qsv":
        return ["-c:v", "h264_qsv", "-global_quality", "18", "-pix_fmt", "yuv420p"]
    return ["-c:v", "libx264", "-preset", "fast", "-crf", "16", "-pix_fmt", "yuv420p"]


def extract_clip_ffmpeg(
    source_path: Path,
    output_path: Path,
    start_time: float,
    end_time: float,
    has_audio: bool,
    hw_preference: str = "auto",
    stream_copy: bool = False,
) -> str:
    """
    Extract [start_time, end_time] cleanly without altering resolution, FPS, or aspect ratio.
    Falls back to libx264 automatically if hardware encoder fails at runtime.
    """
    ffmpeg = find_ffmpeg()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    duration = max(0.1, end_time - start_time)

    if stream_copy:
        cmd = [
            ffmpeg, "-y",
            "-ss", f"{start_time:.3f}",
            "-i", str(source_path),
            "-t", f"{duration:.3f}",
            "-c", "copy",
            "-avoid_negative_ts", "make_zero",
            "-movflags", "+faststart",
            str(output_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        if res.returncode == 0 and output_path.exists() and output_path.stat().st_size > 0:
            return "stream_copy"
        logger.warning("Stream copy failed, falling back to accurate encode: %s", res.stderr[-300:])

    encoder = resolve_video_encoder(hw_preference)
    attempts = [encoder] if encoder == "libx264" else [encoder, "libx264"]

    last_err = ""
    for enc in attempts:
        v_args = build_encoder_args(enc)
        a_args = ["-c:a", "copy"] if has_audio else ["-an"]
        cmd = [
            ffmpeg, "-y",
            "-ss", f"{start_time:.3f}",
            "-i", str(source_path),
            "-t", f"{duration:.3f}",
            *v_args,
            *a_args,
            "-movflags", "+faststart",
            str(output_path),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
        if res.returncode == 0 and output_path.exists() and output_path.stat().st_size > 0:
            return enc
        # If audio copy fails (e.g. non-mp4 audio codec into mp4), retry with AAC
        if has_audio:
            cmd_aac = [
                ffmpeg, "-y",
                "-ss", f"{start_time:.3f}",
                "-i", str(source_path),
                "-t", f"{duration:.3f}",
                *v_args,
                "-c:a", "aac", "-b:a", "192k",
                "-movflags", "+faststart",
                str(output_path),
            ]
            res2 = subprocess.run(cmd_aac, capture_output=True, text=True, timeout=900)
            if res2.returncode == 0 and output_path.exists() and output_path.stat().st_size > 0:
                return enc
            last_err = res2.stderr
        else:
            last_err = res.stderr

    raise RuntimeError(f"FFmpeg extraction failed: {last_err[-500:]}")


def generate_thumbnail_ffmpeg(video_path: Path, thumb_path: Path, timestamp: float = 0.5) -> bool:
    ffmpeg = find_ffmpeg()
    thumb_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg, "-y",
        "-ss", f"{max(0.0, timestamp):.3f}",
        "-i", str(video_path),
        "-frames:v", "1",
        "-vf", "scale=480:-2",
        "-q:v", "3",
        str(thumb_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    return res.returncode == 0 and thumb_path.exists()
