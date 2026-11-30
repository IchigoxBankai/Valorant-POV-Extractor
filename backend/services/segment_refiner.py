from __future__ import annotations

import json
from typing import Any, Dict, List

from backend.database.db import get_conn
from backend.utils.file_utils import new_id


def update_segment(
    segment_id: str,
    state: str | None = None,
    start_time: float | None = None,
    end_time: float | None = None,
    notes: str | None = None,
) -> Dict[str, Any]:
    with get_conn() as conn:
        seg = conn.execute("SELECT * FROM segments WHERE id = ?", (segment_id,)).fetchone()
        if not seg:
            raise KeyError("Segment not found")

        match = conn.execute("SELECT duration FROM matches WHERE id = ?", (seg["match_id"],)).fetchone()
        max_dur = float(match["duration"]) if match else 999999.0

        new_state = state if state is not None else seg["state"]
        new_start = float(start_time) if start_time is not None else float(seg["start_time"])
        new_end = float(end_time) if end_time is not None else float(seg["end_time"])
        new_notes = notes if notes is not None else seg["notes"]

        new_start = max(0.0, min(max_dur, new_start))
        new_end = max(0.0, min(max_dur, new_end))
        if new_end - new_start < 0.2:
            raise ValueError("Segment duration must be at least 0.2 seconds.")

        is_manual = 1 if (state is not None or start_time is not None or end_time is not None) else seg["is_manual"]
        conn.execute(
            """
            UPDATE segments
            SET state = ?, start_time = ?, end_time = ?, notes = ?, is_manual = ?
            WHERE id = ?
            """,
            (new_state, round(new_start, 3), round(new_end, 3), new_notes, is_manual, segment_id),
        )
        conn.commit()
        updated = conn.execute("SELECT * FROM segments WHERE id = ?", (segment_id,)).fetchone()
        return dict(updated)


def merge_segments(segment_ids: List[str]) -> Dict[str, Any]:
    if len(segment_ids) < 2:
        raise ValueError("Select at least two segments to merge.")

    with get_conn() as conn:
        placeholders = ",".join("?" for _ in segment_ids)
        rows = conn.execute(
            f"SELECT * FROM segments WHERE id IN ({placeholders}) ORDER BY start_time ASC",
            tuple(segment_ids),
        ).fetchall()

        if len(rows) != len(set(segment_ids)):
            raise KeyError("One or more selected segments do not exist.")

        match_ids = {r["match_id"] for r in rows}
        if len(match_ids) != 1:
            raise ValueError("All merged segments must belong to the same match.")
        match_id = rows[0]["match_id"]

        # Verify selected segments are contiguous in timeline order (or active neighbors separated only by selected items)
        all_rows = conn.execute(
            "SELECT id FROM segments WHERE match_id = ? ORDER BY start_time ASC",
            (match_id,),
        ).fetchall()
        ordered_ids = [r["id"] for r in all_rows]
        indices = sorted(ordered_ids.index(r["id"]) for r in rows)
        if indices != list(range(indices[0], indices[-1] + 1)):
            raise ValueError("Only neighboring segments can be merged together.")

        start_time = min(float(r["start_time"]) for r in rows)
        end_time = max(float(r["end_time"]) for r in rows)
        # Duration-weighted confidence
        total_dur = sum(max(0.01, float(r["end_time"]) - float(r["start_time"])) for r in rows)
        weighted_conf = sum(
            float(r["confidence"]) * max(0.01, float(r["end_time"]) - float(r["start_time"]))
            for r in rows
        ) / total_dur

        # If any merged segment is ACTIVE_POV and user merges neighboring active segments, keep ACTIVE_POV
        states = [r["state"] for r in rows]
        merged_state = "ACTIVE_POV" if all(s == "ACTIVE_POV" for s in states) else rows[0]["state"]

        keep_id = rows[0]["id"]
        delete_ids = [r["id"] for r in rows[1:]]

        conn.execute(
            """
            UPDATE segments
            SET start_time = ?, end_time = ?, state = ?, confidence = ?, is_manual = 1,
                notes = ?
            WHERE id = ?
            """,
            (
                round(start_time, 3),
                round(end_time, 3),
                merged_state,
                round(weighted_conf, 4),
                "Merged manually",
                keep_id,
            ),
        )
        del_placeholders = ",".join("?" for _ in delete_ids)
        conn.execute(f"DELETE FROM segments WHERE id IN ({del_placeholders})", tuple(delete_ids))
        _resequence_segments(conn, match_id)
        conn.commit()

        merged = conn.execute("SELECT * FROM segments WHERE id = ?", (keep_id,)).fetchone()
        return dict(merged)


def split_segment(segment_id: str, split_time: float) -> List[Dict[str, Any]]:
    with get_conn() as conn:
        seg = conn.execute("SELECT * FROM segments WHERE id = ?", (segment_id,)).fetchone()
        if not seg:
            raise KeyError("Segment not found")

        start_t = float(seg["start_time"])
        end_t = float(seg["end_time"])
        if split_time <= start_t + 0.25 or split_time >= end_t - 0.25:
            raise ValueError(
                f"Split time ({split_time:.2f}s) must leave at least 0.25s on both sides "
                f"(within [{start_t:.2f}s, {end_t:.2f}s])."
            )

        conn.execute(
            "UPDATE segments SET end_time = ?, is_manual = 1 WHERE id = ?",
            (round(split_time, 3), segment_id),
        )
        second_id = new_id("seg")
        conn.execute(
            """
            INSERT INTO segments (
                id, match_id, start_time, end_time, state, confidence,
                original_state, is_manual, notes, signals_json, sort_order
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
            """,
            (
                second_id,
                seg["match_id"],
                round(split_time, 3),
                round(end_t, 3),
                seg["state"],
                seg["confidence"],
                seg["original_state"],
                seg["notes"] or "Split manually",
                seg["signals_json"] or json.dumps({}),
                int(seg["sort_order"]) + 1,
            ),
        )
        _resequence_segments(conn, seg["match_id"])
        conn.commit()

        first = dict(conn.execute("SELECT * FROM segments WHERE id = ?", (segment_id,)).fetchone())
        second = dict(conn.execute("SELECT * FROM segments WHERE id = ?", (second_id,)).fetchone())
        return [first, second]


def _resequence_segments(conn: Any, match_id: str) -> None:
    rows = conn.execute(
        "SELECT id FROM segments WHERE match_id = ? ORDER BY start_time ASC",
        (match_id,),
    ).fetchall()
    for idx, row in enumerate(rows):
        conn.execute("UPDATE segments SET sort_order = ? WHERE id = ?", (idx, row["id"]))
