from __future__ import annotations

from typing import List, Optional
from pydantic import BaseModel, Field


class ClipExtractRequest(BaseModel):
    match_id: str
    padding_before: float = Field(default=1.0, ge=0.0, le=10.0)
    padding_after: float = Field(default=1.0, ge=0.0, le=10.0)
    gap_merge_seconds: float = Field(default=2.0, ge=0.0, le=10.0)
    include_uncertain: bool = False
    kills_only: bool = True
    kill_pre_padding: float = Field(default=4.0, ge=0.5, le=15.0)
    kill_post_padding: float = Field(default=2.0, ge=0.5, le=10.0)
    stream_copy: bool = False
    replace_existing: bool = True


class ClipUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    trim_start: Optional[float] = Field(default=None, ge=0.0)
    trim_end: Optional[float] = Field(default=None, gt=0.0)
    status: Optional[str] = Field(default=None, pattern="^(unreviewed|approved|deleted)$")
    sort_order: Optional[int] = Field(default=None, ge=0)


class ClipOut(BaseModel):
    id: str
    match_id: str
    project_id: str
    segment_id: Optional[str] = None
    clip_index: int
    name: str
    file_path: str
    thumbnail_path: Optional[str] = None
    match_start_time: float
    match_end_time: float
    trim_start: float
    trim_end: float
    trimmed_duration: float
    duration: float
    width: int
    height: int
    fps: float
    confidence: float
    status: str
    sort_order: int
    created_at: str
    updated_at: str


class ClipExportRequest(BaseModel):
    match_id: str
    clip_ids: Optional[List[str]] = None
    approved_only: bool = True
    output_folder: Optional[str] = None
    project_subfolder: Optional[str] = None
    reencode_compatible: bool = False
    match_label: Optional[str] = None


class SettingsUpdateRequest(BaseModel):
    default_export_folder: Optional[str] = None
    default_padding_before: Optional[float] = Field(default=None, ge=0.0, le=10.0)
    default_padding_after: Optional[float] = Field(default=None, ge=0.0, le=10.0)
    analysis_sensitivity: Optional[str] = Field(default=None, pattern="^(normal|high)$")
    hw_acceleration: Optional[str] = Field(default=None, pattern="^(auto|nvenc|amf|qsv|cpu)$")
    min_active_duration: Optional[float] = Field(default=None, ge=0.5, le=15.0)
    gap_merge_threshold: Optional[float] = Field(default=None, ge=0.0, le=5.0)
