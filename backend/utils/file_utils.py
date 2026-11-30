from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"
IMPORTS_DIR = DATA_DIR / "imports"
PROJECTS_DIR = DATA_DIR / "projects"
CLIPS_DIR = DATA_DIR / "clips"
EXPORTS_DIR = DATA_DIR / "exports"
THUMBNAILS_DIR = DATA_DIR / "thumbnails"
TEMP_DIR = DATA_DIR / "temp"
MODELS_DIR = BASE_DIR / "models"
HUD_TEMPLATES_DIR = MODELS_DIR / "hud_templates"

SUPPORTED_VIDEO_EXTENSIONS = {
    ".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".ts", ".flv", ".wmv"
}
SUPPORTED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def ensure_directories() -> None:
    for d in (
        IMPORTS_DIR,
        PROJECTS_DIR,
        CLIPS_DIR,
        EXPORTS_DIR,
        THUMBNAILS_DIR,
        TEMP_DIR,
        HUD_TEMPLATES_DIR,
    ):
        d.mkdir(parents=True, exist_ok=True)


def new_id(prefix: str = "") -> str:
    uid = uuid.uuid4().hex[:12]
    return f"{prefix}_{uid}" if prefix else uid


def sanitize_filename(name: str, fallback: str = "item") -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    return cleaned or fallback


def get_dir_size_bytes(path: Path) -> int:
    if not path.exists():
        return 0
    total = 0
    for root, _, files in os.walk(path):
        for f in files:
            fp = Path(root) / f
            try:
                total += fp.stat().st_size
            except OSError:
                pass
    return total


def clear_temp_files() -> dict:
    removed_files = 0
    freed_bytes = 0
    if TEMP_DIR.exists():
        for entry in TEMP_DIR.iterdir():
            try:
                if entry.is_file() or entry.is_symlink():
                    freed_bytes += entry.stat().st_size
                    entry.unlink(missing_ok=True)
                    removed_files += 1
                elif entry.is_dir():
                    freed_bytes += get_dir_size_bytes(entry)
                    shutil.rmtree(entry, ignore_errors=True)
                    removed_files += 1
            except OSError:
                pass
    return {"removed_entries": removed_files, "freed_bytes": freed_bytes}


def open_folder_in_explorer(folder: Path) -> bool:
    if not folder.exists():
        return False
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(folder))
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(folder)])
        else:
            subprocess.Popen(["xdg-open", str(folder)])
        return True
    except Exception:
        return False
