from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, Field


class MatchConfigUpdate(BaseModel):
    agent: Optional[str] = Field(default=None, max_length=64)
    in_game_username: Optional[str] = Field(default=None, max_length=64)
    sensitivity: Optional[str] = Field(default=None, pattern="^(normal|high)$")
    project_name: Optional[str] = Field(default=None, max_length=120)


class AnalyzeRequest(BaseModel):
    agent: Optional[str] = None
    in_game_username: Optional[str] = None
    sensitivity: str = Field(default="normal", pattern="^(normal|high)$")
    resume: bool = False


class MatchOut(BaseModel):
    id: str
    project_id: str
    project_name: Optional[str] = None
    filename: str
    file_path: str
    file_size: int
    duration: float
    width: int
    height: int
    fps: float
    codec: str
    audio_codec: Optional[str] = None
    has_audio: bool
    agent: str = ""
    in_game_username: str = ""
    sensitivity: str = "normal"
    active_ref_path: Optional[str] = None
    spectator_ref_path: Optional[str] = None
    analysis_status: str
    analysis_progress: float
    analysis_stage: str
    analysis_message: str
    analysis_error: Optional[str] = None
    ocr_available: bool
    hw_accel_used: Optional[str] = None
    created_at: str
    updated_at: str
