from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class SegmentOut(BaseModel):
    id: str
    match_id: str
    start_time: float
    end_time: float
    duration: float
    state: str
    confidence: float
    confidence_band: str
    original_state: str
    is_manual: bool
    notes: str = ""
    signals: Dict[str, Any] = Field(default_factory=dict)
    sort_order: int


class SegmentUpdate(BaseModel):
    state: Optional[str] = Field(
        default=None,
        pattern="^(ACTIVE_POV|SPECTATING|DEATH_STATE|ROUND_TRANSITION|UNCERTAIN)$",
    )
    start_time: Optional[float] = Field(default=None, ge=0.0)
    end_time: Optional[float] = Field(default=None, ge=0.0)
    notes: Optional[str] = Field(default=None, max_length=500)


class SegmentMergeRequest(BaseModel):
    segment_ids: List[str] = Field(min_length=2)


class SegmentSplitRequest(BaseModel):
    segment_id: str
    split_time: float = Field(gt=0.0)


class TimelineSummaryOut(BaseModel):
    match_id: str
    match_duration: float
    active_duration: float
    spectating_duration: float
    death_transition_duration: float
    excluded_duration: float
    uncertain_duration: float
    active_segment_count: int
    uncertain_segment_count: int
    total_segment_count: int
    detected_kills_count: int = 0
    segments: List[SegmentOut]
