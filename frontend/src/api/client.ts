import type {
  AnalysisProgress,
  AppSettings,
  ClipItem,
  DashboardStats,
  ExportResult,
  MatchInfo,
  POVState,
  ProjectSummary,
  SystemCapabilities,
  TimelineSegment,
  TimelineSummary,
} from "../types";

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      detail = data.detail || data.message || detail;
    } catch {
      // ignore non-json
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getDashboardStats: () => requestJson<DashboardStats>("/api/dashboard/stats"),

  importMatch: (
    file: File,
    options: { projectName?: string; replaceMatchId?: string; onProgress?: (pct: number) => void } = {}
  ): Promise<MatchInfo> => {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      const form = new FormData();
      form.append("file", file);
      if (options.projectName) form.append("project_name", options.projectName);
      if (options.replaceMatchId) form.append("replace_match_id", options.replaceMatchId);

      xhr.upload.onprogress = (ev) => {
        if (ev.lengthComputable && options.onProgress) {
          options.onProgress(Math.round((ev.loaded / ev.total) * 100));
        }
      };
      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(JSON.parse(xhr.responseText) as MatchInfo);
        } else {
          try {
            const err = JSON.parse(xhr.responseText);
            reject(new Error(err.detail || `Import failed (${xhr.status})`));
          } catch {
            reject(new Error(`Import failed (${xhr.status})`));
          }
        }
      };
      xhr.onerror = () => reject(new Error("Network error while importing match video."));
      xhr.open("POST", "/api/matches/import");
      xhr.send(form);
    });
  },

  getMatch: (matchId: string) => requestJson<MatchInfo>(`/api/matches/${matchId}`),

  deleteMatch: (matchId: string) =>
    requestJson<{ deleted: boolean }>(`/api/matches/${matchId}`, { method: "DELETE" }),

  updateMatchConfig: (
    matchId: string,
    payload: {
      agent?: string;
      in_game_username?: string;
      sensitivity?: "normal" | "high";
      project_name?: string;
    }
  ) =>
    requestJson<MatchInfo>(`/api/matches/${matchId}/config`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  uploadReferenceScreenshots: (matchId: string, activeFile?: File | null, spectatorFile?: File | null) => {
    const form = new FormData();
    if (activeFile) form.append("active_screenshot", activeFile);
    if (spectatorFile) form.append("spectator_screenshot", spectatorFile);
    return requestJson<MatchInfo>(`/api/matches/${matchId}/reference-screenshots`, {
      method: "POST",
      body: form,
    });
  },

  captureReferenceFromVideo: (matchId: string, timestamp: number, kind: "active" | "spectator") =>
    requestJson<MatchInfo>(`/api/matches/${matchId}/capture-reference`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ timestamp, kind }),
    }),

  startAnalysis: (
    matchId: string,
    payload: { agent?: string; in_game_username?: string; sensitivity: "normal" | "high"; resume?: boolean }
  ) =>
    requestJson<AnalysisProgress>(`/api/matches/${matchId}/analyze`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  getAnalysisStatus: (matchId: string) =>
    requestJson<AnalysisProgress>(`/api/matches/${matchId}/status`),

  cancelAnalysis: (matchId: string) =>
    requestJson<{ cancelled: boolean }>(`/api/matches/${matchId}/cancel`, { method: "POST" }),

  getMatchSegments: (matchId: string) =>
    requestJson<TimelineSummary>(`/api/matches/${matchId}/segments`),

  updateSegment: (
    segmentId: string,
    payload: { state?: POVState; start_time?: number; end_time?: number; notes?: string }
  ) =>
    requestJson<TimelineSegment>(`/api/segments/${segmentId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  mergeSegments: (segmentIds: string[]) =>
    requestJson<TimelineSegment>(`/api/segments/merge`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ segment_ids: segmentIds }),
    }),

  splitSegment: (segmentId: string, splitTime: number) =>
    requestJson<{ segments: TimelineSegment[] }>(`/api/segments/split`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ segment_id: segmentId, split_time: splitTime }),
    }),

  extractClips: (payload: {
    match_id: string;
    padding_before: number;
    padding_after: number;
    gap_merge_seconds: number;
    include_uncertain: boolean;
    kills_only: boolean;
    kill_pre_padding: number;
    kill_post_padding: number;
    stream_copy: boolean;
    replace_existing: boolean;
  }) =>
    requestJson<{ match_id: string; extracted_count: number; encoder_used: string; clips: ClipItem[] }>(
      `/api/clips/extract`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }
    ),

  listClips: (params?: { match_id?: string; status?: string; search?: string; sort?: string }) => {
    const qs = new URLSearchParams();
    if (params?.match_id) qs.set("match_id", params.match_id);
    if (params?.status) qs.set("status", params.status);
    if (params?.search) qs.set("search", params.search);
    if (params?.sort) qs.set("sort", params.sort);
    return requestJson<{ clips: ClipItem[] }>(`/api/clips?${qs.toString()}`);
  },

  updateClip: (
    clipId: string,
    payload: {
      name?: string;
      trim_start?: number;
      trim_end?: number;
      status?: "unreviewed" | "approved" | "deleted";
      sort_order?: number;
    }
  ) =>
    requestJson<ClipItem>(`/api/clips/${clipId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  reorderClips: (clipIds: string[]) =>
    requestJson<{ reordered: boolean }>(`/api/clips/reorder`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ clip_ids: clipIds }),
    }),

  deleteClip: (clipId: string, permanent = false) =>
    requestJson<{ deleted: boolean }>(`/api/clips/${clipId}?permanent=${permanent}`, {
      method: "DELETE",
    }),

  restoreClip: (clipId: string) =>
    requestJson<ClipItem>(`/api/clips/${clipId}/restore`, { method: "POST" }),

  exportClips: (payload: {
    match_id: string;
    clip_ids?: string[];
    approved_only: boolean;
    output_folder?: string;
    project_subfolder?: string;
    reencode_compatible: boolean;
    match_label?: string;
  }) =>
    requestJson<ExportResult>(`/api/clips/export`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  listProjects: () => requestJson<{ projects: ProjectSummary[] }>(`/api/projects`),

  deleteProject: (projectId: string) =>
    requestJson<{ deleted: boolean }>(`/api/projects/${projectId}`, { method: "DELETE" }),

  getSettings: () => requestJson<AppSettings>(`/api/settings`),

  updateSettings: (payload: Record<string, string | number>) =>
    requestJson<AppSettings>(`/api/settings`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),

  getCapabilities: () => requestJson<SystemCapabilities>(`/api/system/capabilities`),

  cleanupTemp: () => requestJson<{ removed_entries: number; freed_bytes: number }>(`/api/system/cleanup-temp`, { method: "POST" }),

  openFolder: (path: string) =>
    requestJson<{ opened: boolean }>(`/api/system/open-folder`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path }),
    }),

  subscribeAnalysisSocket: (matchId: string, onMessage: (msg: AnalysisProgress) => void): (() => void) => {
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${proto}//${window.location.host}/ws/analysis/${matchId}`);
    ws.onmessage = (ev) => {
      try {
        const data = JSON.parse(ev.data) as AnalysisProgress;
        onMessage(data);
      } catch {
        // ignore parse issues
      }
    };
    return () => {
      if (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING) {
        ws.close();
      }
    };
  },
};
