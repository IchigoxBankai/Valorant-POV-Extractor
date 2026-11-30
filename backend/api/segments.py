from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.database.db import get_conn
from backend.models.segment import SegmentMergeRequest, SegmentSplitRequest, SegmentUpdate
from backend.services.segment_refiner import merge_segments, split_segment, update_segment
from backend.services.timeline_builder import compute_timeline_summary

router = APIRouter(tags=["segments"])


@router.get("/api/matches/{match_id}/segments")
def get_match_segments(match_id: str):
    with get_conn() as conn:
        match = conn.execute("SELECT id, duration FROM matches WHERE id = ?", (match_id,)).fetchone()
        if not match:
            raise HTTPException(status_code=404, detail="Match not found.")
        rows = conn.execute(
            "SELECT * FROM segments WHERE match_id = ? ORDER BY start_time ASC",
            (match_id,),
        ).fetchall()
    return compute_timeline_summary(match_id, float(match["duration"]), [dict(r) for r in rows])


@router.patch("/api/segments/{segment_id}")
def patch_segment(segment_id: str, payload: SegmentUpdate):
    try:
        updated = update_segment(
            segment_id=segment_id,
            state=payload.state,
            start_time=payload.start_time,
            end_time=payload.end_time,
            notes=payload.notes,
        )
        return updated
    except KeyError:
        raise HTTPException(status_code=404, detail="Segment not found.")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/segments/merge")
def post_merge_segments(payload: SegmentMergeRequest):
    try:
        return merge_segments(payload.segment_ids)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/api/segments/split")
def post_split_segment(payload: SegmentSplitRequest):
    try:
        return {"segments": split_segment(payload.segment_id, payload.split_time)}
    except KeyError:
        raise HTTPException(status_code=404, detail="Segment not found.")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
