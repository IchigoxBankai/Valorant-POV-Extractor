from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, Optional

from backend.utils.file_utils import EXPORTS_DIR, PROJECTS_DIR, ensure_directories

DB_PATH = PROJECTS_DIR / "valo_pov.db"
_DB_LOCK = threading.RLock()

DEFAULT_SETTINGS: Dict[str, str] = {
    "default_export_folder": str(EXPORTS_DIR),
    "default_padding_before": "1.0",
    "default_padding_after": "1.0",
    "analysis_sensitivity": "normal",
    "hw_acceleration": "auto",
    "min_active_duration": "1.5",
    "gap_merge_threshold": "1.2",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db() -> None:
    ensure_directories()
    with get_conn() as conn:
        conn.executescript(
            """
            PRAGMA journal_mode=WAL;
            PRAGMA foreign_keys=ON;

            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'imported',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS matches (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                filename TEXT NOT NULL,
                file_path TEXT NOT NULL,
                file_size INTEGER NOT NULL,
                duration REAL NOT NULL,
                width INTEGER NOT NULL,
                height INTEGER NOT NULL,
                fps REAL NOT NULL,
                codec TEXT NOT NULL,
                audio_codec TEXT,
                has_audio INTEGER NOT NULL DEFAULT 1,
                agent TEXT DEFAULT '',
                in_game_username TEXT DEFAULT '',
                sensitivity TEXT NOT NULL DEFAULT 'normal',
                active_ref_path TEXT,
                spectator_ref_path TEXT,
                analysis_status TEXT NOT NULL DEFAULT 'idle',
                analysis_progress REAL NOT NULL DEFAULT 0.0,
                analysis_stage TEXT NOT NULL DEFAULT 'idle',
                analysis_message TEXT NOT NULL DEFAULT '',
                analysis_error TEXT,
                ocr_available INTEGER NOT NULL DEFAULT 0,
                hw_accel_used TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS analysis_samples (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                match_id TEXT NOT NULL,
                timestamp REAL NOT NULL,
                state TEXT NOT NULL,
                confidence REAL NOT NULL,
                scores_json TEXT NOT NULL,
                reasons_json TEXT NOT NULL,
                ocr_text TEXT DEFAULT '',
                FOREIGN KEY (match_id) REFERENCES matches(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_samples_match_time ON analysis_samples(match_id, timestamp);

            CREATE TABLE IF NOT EXISTS segments (
                id TEXT PRIMARY KEY,
                match_id TEXT NOT NULL,
                start_time REAL NOT NULL,
                end_time REAL NOT NULL,
                state TEXT NOT NULL,
                confidence REAL NOT NULL,
                original_state TEXT NOT NULL,
                is_manual INTEGER NOT NULL DEFAULT 0,
                notes TEXT DEFAULT '',
                signals_json TEXT DEFAULT '{}',
                sort_order INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY (match_id) REFERENCES matches(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_segments_match_order ON segments(match_id, sort_order);

            CREATE TABLE IF NOT EXISTS clips (
                id TEXT PRIMARY KEY,
                match_id TEXT NOT NULL,
                project_id TEXT NOT NULL,
                segment_id TEXT,
                clip_index INTEGER NOT NULL,
                name TEXT NOT NULL,
                file_path TEXT NOT NULL,
                thumbnail_path TEXT,
                match_start_time REAL NOT NULL,
                match_end_time REAL NOT NULL,
                trim_start REAL NOT NULL DEFAULT 0.0,
                trim_end REAL NOT NULL,
                duration REAL NOT NULL,
                width INTEGER NOT NULL,
                height INTEGER NOT NULL,
                fps REAL NOT NULL,
                confidence REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'unreviewed',
                sort_order INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (match_id) REFERENCES matches(id) ON DELETE CASCADE,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_clips_match_order ON clips(match_id, sort_order);

            CREATE TABLE IF NOT EXISTS exports (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                match_id TEXT NOT NULL,
                output_dir TEXT NOT NULL,
                manifest_path TEXT NOT NULL,
                clip_count INTEGER NOT NULL,
                reencode INTEGER NOT NULL DEFAULT 0,
                clips_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )
        for k, v in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                (k, v),
            )
        conn.commit()


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    with _DB_LOCK:
        conn = sqlite3.connect(str(DB_PATH), check_same_thread=False, timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            yield conn
        finally:
            conn.close()


def get_all_settings() -> Dict[str, str]:
    with get_conn() as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
        result = dict(DEFAULT_SETTINGS)
        for row in rows:
            result[row["key"]] = row["value"]
        return result


def update_settings(updates: Dict[str, Any]) -> Dict[str, str]:
    with get_conn() as conn:
        for k, v in updates.items():
            if v is not None:
                conn.execute(
                    "INSERT INTO settings (key, value) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (k, str(v)),
                )
        conn.commit()
    return get_all_settings()


def row_to_dict(row: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
    if row is None:
        return None
    return dict(row)


def parse_json_field(raw: Optional[str], default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return default
