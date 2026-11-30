export type NavSection = "dashboard" | "analysis" | "clips" | "projects" | "settings";

export type POVState =
  | "ACTIVE_POV"
  | "SPECTATING"
  | "DEATH_STATE"
  | "ROUND_TRANSITION"
  | "UNCERTAIN";

export type AnalysisStatus =
  | "idle"
  | "queued"
  | "running"
  | "completed"
  | "cancelled"
  | "failed";

export interface MatchInfo {
  id: string;
  project_id: string;
  project_name?: string | null;
  filename: string;
  file_path: string;
  file_size: number;
  duration: number;
  width: number;
  height: number;
  fps: number;
  codec: string;
  audio_codec?: string | null;
  has_audio: boolean;
  agent: string;
  in_game_username: string;
  sensitivity: "normal" | "high";
  active_ref_path?: string | null;
  spectator_ref_path?: string | null;
  analysis_status: AnalysisStatus;
  analysis_progress: number;
  analysis_stage: string;
  analysis_message: string;
  analysis_error?: string | null;
  ocr_available: boolean;
  hw_accel_used?: string | null;
  created_at: string;
  updated_at: string;
}

export interface AnalysisProgress {
  match_id: string;
  status: AnalysisStatus;
  progress: number;
  stage: string;
  message: string;
  error?: string | null;
  ocr_available?: boolean;
  samples_processed?: number;
}

export interface TimelineSegment {
  id: string;
  match_id: string;
  start_time: number;
  end_time: number;
  duration: number;
  state: POVState;
  confidence: number;
  confidence_band: "high" | "medium" | "low";
  original_state: POVState;
  is_manual: boolean;
  notes: string;
  signals: {
    reasons?: string[];
    sample_count?: number;
    kill_timestamps?: number[];
    kill_count?: number;
  };
  sort_order: number;
}

export interface TimelineSummary {
  match_id: string;
  match_duration: number;
  active_duration: number;
  spectating_duration: number;
  death_transition_duration: number;
  excluded_duration: number;
  uncertain_duration: number;
  active_segment_count: number;
  uncertain_segment_count: number;
  total_segment_count: number;
  detected_kills_count?: number;
  segments: TimelineSegment[];
}

export type ClipStatus = "unreviewed" | "approved" | "deleted";

export interface ClipItem {
  id: string;
  match_id: string;
  project_id: string;
  segment_id?: string | null;
  clip_index: number;
  name: string;
  file_path: string;
  thumbnail_path?: string | null;
  match_start_time: number;
  match_end_time: number;
  trim_start: number;
  trim_end: number;
  trimmed_duration: number;
  duration: number;
  width: number;
  height: number;
  fps: number;
  confidence: number;
  status: ClipStatus;
  sort_order: number;
  created_at: string;
  updated_at: string;
}

export interface ProjectSummary {
  id: string;
  name: string;
  status: string;
  created_at: string;
  updated_at: string;
  match_id?: string | null;
  filename?: string | null;
  duration?: number | null;
  width?: number | null;
  height?: number | null;
  fps?: number | null;
  agent?: string | null;
  analysis_status?: AnalysisStatus | null;
  analysis_progress?: number | null;
  clip_count: number;
  approved_count?: number;
}

export interface ExportClipEntry {
  clip_id: string;
  display_name: string;
  original_match_filename: string;
  clip_filename: string;
  exported_path: string;
  original_match_start_time: number;
  original_match_end_time: number;
  final_clip_duration: number;
  original_video_resolution: string;
  original_fps: number;
  detection_confidence: number;
  approval_status: string;
  export_mode: string;
}

export interface ExportResult {
  export_id: string;
  output_dir: string;
  manifest_path: string;
  clip_count: number;
  clips: ExportClipEntry[];
}

export interface DashboardStats {
  total_projects: number;
  total_matches_analyzed: number;
  total_clips_extracted: number;
  total_clips_approved: number;
  recent_projects: ProjectSummary[];
  recent_exports: Array<{
    id: string;
    project_id: string;
    match_id: string;
    output_dir: string;
    manifest_path: string;
    clip_count: number;
    created_at: string;
    clips: ExportClipEntry[];
  }>;
}

export interface AppSettings {
  default_export_folder: string;
  default_padding_before: string;
  default_padding_after: string;
  analysis_sensitivity: "normal" | "high";
  hw_acceleration: "auto" | "nvenc" | "amf" | "qsv" | "cpu";
  min_active_duration: string;
  gap_merge_threshold: string;
}

export interface SystemCapabilities {
  ffmpeg_available: boolean;
  ffmpeg_path?: string | null;
  detected_hw_encoder: string;
  paddle_ocr_status: string;
  paddle_ocr_initialized: boolean;
  yolo_detector: {
    available: boolean;
    status: string;
  };
  hud_regions_count: number;
  storage: {
    imports_bytes: number;
    clips_bytes: number;
    temp_bytes: number;
  };
}
