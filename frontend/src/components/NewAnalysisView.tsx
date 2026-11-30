import React, { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  Camera,
  CheckCircle2,
  Cpu,
  Film,
  Loader2,
  Play,
  RefreshCw,
  Square,
  Trash2,
  Upload,
  Wand2,
} from "lucide-react";
import { api } from "../api/client";
import type { AnalysisProgress, MatchInfo, POVState, TimelineSummary } from "../types";
import { VALORANT_AGENTS, formatBytes, formatDurationCompact, formatTime } from "../utils/format";
import { TimelinePanel } from "./TimelinePanel";
import { useFeedback } from "./FeedbackUI";

interface NewAnalysisViewProps {
  activeMatchId: string | null;
  onMatchChanged: (match: MatchInfo | null) => void;
  onGoToClips: (matchId: string) => void;
}

export const NewAnalysisView: React.FC<NewAnalysisViewProps> = ({
  activeMatchId,
  onMatchChanged,
  onGoToClips,
}) => {
  const { notify, confirmAction } = useFeedback();
  const [match, setMatch] = useState<MatchInfo | null>(null);
  const [timeline, setTimeline] = useState<TimelineSummary | null>(null);
  const [uploadPct, setUploadPct] = useState<number | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Configuration state
  const [projectName, setProjectName] = useState("");
  const [agent, setAgent] = useState("");
  const [username, setUsername] = useState("");
  const [sensitivity, setSensitivity] = useState<"normal" | "high">("normal");
  const [configSavedMsg, setConfigSavedMsg] = useState<string | null>(null);

  // Analysis progress state
  const [progress, setProgress] = useState<AnalysisProgress | null>(null);
  const [currentTime, setCurrentTime] = useState(0);

  // Extraction state
  const [paddingBefore, setPaddingBefore] = useState(1.0);
  const [paddingAfter, setPaddingAfter] = useState(1.0);
  const [gapMerge, setGapMerge] = useState(2.0);
  const [killsOnly, setKillsOnly] = useState(true);
  const [killPrePadding, setKillPrePadding] = useState(4.0);
  const [killPostPadding, setKillPostPadding] = useState(2.0);
  const [includeUncertain, setIncludeUncertain] = useState(false);
  const [streamCopy, setStreamCopy] = useState(false);
  const [extracting, setExtracting] = useState(false);
  const [extractMsg, setExtractMsg] = useState<string | null>(null);
  const extractMutexRef = useRef(false);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const replaceInputRef = useRef<HTMLInputElement>(null);
  const activeRefInput = useRef<HTMLInputElement>(null);
  const specRefInput = useRef<HTMLInputElement>(null);
  const videoRef = useRef<HTMLVideoElement>(null);

  // Load default settings on mount
  useEffect(() => {
    api.getSettings().then((s) => {
      setPaddingBefore(parseFloat(s.default_padding_before) || 1.0);
      setPaddingAfter(parseFloat(s.default_padding_after) || 1.0);
      setGapMerge(parseFloat(s.gap_merge_threshold) || 1.2);
      setSensitivity(s.analysis_sensitivity || "normal");
    }).catch(() => {});
  }, []);

  // Load activeMatchId when selected from Dashboard or Projects
  useEffect(() => {
    if (!activeMatchId) {
      setMatch(null);
      setTimeline(null);
      setProgress(null);
      return;
    }
    let mounted = true;
    api
      .getMatch(activeMatchId)
      .then(async (m) => {
        if (!mounted) return;
        setMatch(m);
        setProjectName(m.project_name || m.filename);
        setAgent(m.agent || "");
        setUsername(m.in_game_username || "");
        setSensitivity(m.sensitivity || "normal");
        setProgress({
          match_id: m.id,
          status: m.analysis_status,
          progress: m.analysis_progress,
          stage: m.analysis_stage,
          message: m.analysis_message,
          error: m.analysis_error,
          ocr_available: m.ocr_available,
        });
        if (m.analysis_status === "completed") {
          const tl = await api.getMatchSegments(m.id);
          if (mounted) setTimeline(tl);
        } else {
          setTimeline(null);
        }
      })
      .catch((err) => {
        if (mounted) setError(err instanceof Error ? err.message : "Failed to load match.");
      });
    return () => {
      mounted = false;
    };
  }, [activeMatchId]);

  // Subscribe to live WebSocket + polling fallback while running/queued
  useEffect(() => {
    if (!match) return;
    const isActive =
      progress?.status === "running" ||
      progress?.status === "queued" ||
      match.analysis_status === "running" ||
      match.analysis_status === "queued";
    if (!isActive) return;

    const unsub = api.subscribeAnalysisSocket(match.id, (msg) => {
      setProgress(msg);
      if (msg.status === "completed") {
        api.getMatch(match.id).then((m) => {
          setMatch(m);
          onMatchChanged(m);
        });
        api.getMatchSegments(match.id).then(setTimeline);
      }
    });

    const timer = window.setInterval(() => {
      api
        .getAnalysisStatus(match.id)
        .then((st) => {
          setProgress(st);
          if (st.status === "completed") {
            api.getMatch(match.id).then((m) => {
              setMatch(m);
              onMatchChanged(m);
            });
            api.getMatchSegments(match.id).then(setTimeline);
          } else if (st.status === "failed" || st.status === "cancelled") {
            api.getMatch(match.id).then(setMatch);
          }
        })
        .catch(() => {});
    }, 1500);

    return () => {
      unsub();
      window.clearInterval(timer);
    };
  }, [match?.id, progress?.status]);

  const handleImportFile = async (file: File, replaceId?: string) => {
    setError(null);
    setExtractMsg(null);
    setUploadPct(0);
    try {
      const imported = await api.importMatch(file, {
        replaceMatchId: replaceId,
        onProgress: (pct) => setUploadPct(pct),
      });
      setMatch(imported);
      onMatchChanged(imported);
      setProjectName(imported.project_name || imported.filename);
      setAgent(imported.agent || "");
      setUsername(imported.in_game_username || "");
      setTimeline(null);
      setProgress({
        match_id: imported.id,
        status: imported.analysis_status,
        progress: imported.analysis_progress,
        stage: imported.analysis_stage,
        message: imported.analysis_message,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to import match video.");
    } finally {
      setUploadPct(null);
    }
  };

  const handleRemoveMatch = async () => {
    if (!match) return;
    const ok = await confirmAction({
      title: "Remove imported recording?",
      message: "This removes the imported match copy, timeline segments, and project metadata.",
      confirmLabel: "Remove Recording",
      danger: true,
    });
    if (!ok) return;
    try {
      await api.deleteMatch(match.id);
      setMatch(null);
      setTimeline(null);
      setProgress(null);
      onMatchChanged(null);
      notify("Removed match recording.", "info");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to remove match.");
    }
  };

  const handleSaveConfig = async () => {
    if (!match) return;
    setError(null);
    try {
      const updated = await api.updateMatchConfig(match.id, {
        agent,
        in_game_username: username,
        sensitivity,
        project_name: projectName,
      });
      setMatch(updated);
      onMatchChanged(updated);
      setConfigSavedMsg("Configuration saved.");
      window.setTimeout(() => setConfigSavedMsg(null), 2500);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save configuration.");
    }
  };

  const handleUploadRefs = async (activeFile?: File | null, specFile?: File | null) => {
    if (!match) return;
    try {
      const updated = await api.uploadReferenceScreenshots(match.id, activeFile, specFile);
      setMatch(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Reference upload failed.");
    }
  };

  const handleCaptureRef = async (kind: "active" | "spectator") => {
    if (!match) return;
    const t = videoRef.current ? videoRef.current.currentTime : currentTime;
    try {
      const updated = await api.captureReferenceFromVideo(match.id, t, kind);
      setMatch(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not capture reference frame.");
    }
  };

  const handleStartAnalysis = async (resume = false) => {
    if (!match) return;
    setError(null);
    setExtractMsg(null);
    try {
      await api.updateMatchConfig(match.id, {
        agent,
        in_game_username: username,
        sensitivity,
        project_name: projectName,
      });
      const st = await api.startAnalysis(match.id, {
        agent,
        in_game_username: username,
        sensitivity,
        resume,
      });
      setProgress(st);
      setTimeline(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start analysis.");
    }
  };

  const handleCancelAnalysis = async () => {
    if (!match) return;
    try {
      await api.cancelAnalysis(match.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Cancel failed.");
    }
  };

  const refreshTimeline = async () => {
    if (!match) return;
    const tl = await api.getMatchSegments(match.id);
    setTimeline(tl);
  };

  const handleUpdateSegment = async (
    segmentId: string,
    payload: { state?: POVState; start_time?: number; end_time?: number; notes?: string }
  ) => {
    await api.updateSegment(segmentId, payload);
    await refreshTimeline();
  };

  const handleMergeSegments = async (segmentIds: string[]) => {
    await api.mergeSegments(segmentIds);
    await refreshTimeline();
  };

  const handleSplitSegment = async (segmentId: string, splitTime: number) => {
    await api.splitSegment(segmentId, splitTime);
    await refreshTimeline();
  };

  const handleExtractClips = async () => {
    if (!match || extractMutexRef.current) return;
    extractMutexRef.current = true;
    setExtracting(true);
    setError(null);
    setExtractMsg(null);
    try {
      const res = await api.extractClips({
        match_id: match.id,
        padding_before: paddingBefore,
        padding_after: paddingAfter,
        gap_merge_seconds: gapMerge,
        include_uncertain: includeUncertain,
        kills_only: killsOnly,
        kill_pre_padding: killPrePadding,
        kill_post_padding: killPostPadding,
        stream_copy: streamCopy,
        replace_existing: true,
      });
      if (res.extracted_count === 0) {
        setExtractMsg(
          killsOnly
            ? "0 kill clips detected. Try turning off 'Kills Only' or manually mark Active POV segments."
            : "0 clips extracted."
        );
      } else {
        setExtractMsg(
          `Extracted ${res.extracted_count} clips cleanly using ${res.encoder_used}.`
        );
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Clip extraction failed.");
    } finally {
      setExtracting(false);
      extractMutexRef.current = false;
    }
  };

  const isAnalyzing =
    progress?.status === "running" || progress?.status === "queued";

  const activeStep = !match
    ? 1
    : isAnalyzing
    ? 3
    : timeline
    ? extractMsg
      ? 5
      : 4
    : 2;

  const workflowSteps = [
    { num: 1, label: "Import Match" },
    { num: 2, label: "Configure" },
    { num: 3, label: "AI Analysis" },
    { num: 4, label: "Timeline" },
    { num: 5, label: "Extract Clips" },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-white">Match POV Analysis & Extraction</h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Import a Valorant Mobile match recording, configure detection cues, review the timeline, and extract clean POV clips.
          </p>
        </div>
        {match && (
          <div className="flex items-center gap-2">
            <button
              onClick={() => replaceInputRef.current?.click()}
              className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 inline-flex items-center gap-1.5"
            >
              <RefreshCw className="w-3.5 h-3.5" /> Replace Video
            </button>
            <button
              onClick={handleRemoveMatch}
              className="px-3 py-1.5 rounded-lg bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/30 text-xs text-rose-300 inline-flex items-center gap-1.5"
            >
              <Trash2 className="w-3.5 h-3.5" /> Remove
            </button>
            <input
              ref={replaceInputRef}
              type="file"
              accept="video/*,.mkv,.mov,.mp4,.avi,.webm"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) handleImportFile(f, match.id);
                e.target.value = "";
              }}
            />
          </div>
        )}
      </div>

      {/* 5-Step Workflow Stepper */}
      <div className="rounded-xl bg-[#111622] border border-slate-800/80 px-4 py-3 grid grid-cols-2 sm:grid-cols-5 gap-2">
        {workflowSteps.map((st) => {
          const done = st.num < activeStep || (st.num === 5 && Boolean(extractMsg));
          const current = st.num === activeStep && !done;
          return (
            <div
              key={st.num}
              className={`rounded-lg px-3 py-2 border flex items-center gap-2 text-xs transition-colors ${
                done
                  ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-300"
                  : current
                  ? "bg-rose-500/15 border-rose-500/40 text-rose-200 font-semibold"
                  : "bg-slate-900/50 border-slate-800/70 text-slate-500"
              }`}
            >
              <span
                className={`w-5 h-5 rounded-full text-[11px] font-bold flex items-center justify-center shrink-0 ${
                  done
                    ? "bg-emerald-500 text-slate-950"
                    : current
                    ? "bg-rose-500 text-white"
                    : "bg-slate-800 text-slate-400"
                }`}
              >
                {done ? "✓" : st.num}
              </span>
              <span className="truncate">{st.label}</span>
            </div>
          );
        })}
      </div>

      {error && (
        <div className="rounded-lg bg-rose-500/10 border border-rose-500/30 px-4 py-3 text-xs text-rose-300 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* STEP 1 — IMPORT MATCH */}
      {!match ? (
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragActive(false);
            const file = e.dataTransfer.files?.[0];
            if (file) handleImportFile(file);
          }}
          className={`rounded-xl border-2 border-dashed p-12 text-center transition-colors ${
            dragActive
              ? "border-rose-500 bg-rose-500/10"
              : "border-slate-700/80 bg-[#111622] hover:border-slate-600"
          }`}
        >
          <div className="w-14 h-14 mx-auto rounded-full bg-slate-900 border border-slate-700 flex items-center justify-center text-rose-400 mb-4">
            <Upload className="w-6 h-6" />
          </div>
          <h2 className="text-base font-semibold text-white">
            Drop your Valorant Mobile match recording here
          </h2>
          <p className="text-xs text-slate-400 mt-1 max-w-md mx-auto">
            Supports MP4, MOV, MKV, AVI, WebM and other FFmpeg-compatible formats. Video streams directly to disk without loading the full file into browser memory.
          </p>

          {uploadPct !== null ? (
            <div className="mt-6 max-w-sm mx-auto space-y-2">
              <div className="h-2 rounded-full bg-slate-800 overflow-hidden">
                <div
                  className="h-full bg-rose-500 transition-all"
                  style={{ width: `${uploadPct}%` }}
                />
              </div>
              <div className="text-xs text-slate-300">
                {uploadPct < 100 ? `Uploading & streaming to disk... ${uploadPct}%` : "Inspecting video stream with FFprobe..."}
              </div>
            </div>
          ) : (
            <button
              onClick={() => fileInputRef.current?.click()}
              className="mt-5 px-5 py-2.5 rounded-lg bg-rose-600 hover:bg-rose-500 text-xs font-semibold text-white inline-flex items-center gap-2"
            >
              <Upload className="w-4 h-4" /> Select Video File
            </button>
          )}
          <input
            ref={fileInputRef}
            type="file"
            accept="video/*,.mkv,.mov,.mp4,.avi,.webm"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) handleImportFile(f);
              e.target.value = "";
            }}
          />
        </div>
      ) : (
        <>
          {/* Video Preview + Match Metadata + Match Configuration */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            {/* Video Preview & Stream Metadata */}
            <div className="lg:col-span-7 rounded-xl bg-[#111622] border border-slate-800/80 p-4 space-y-3">
              <div className="aspect-video bg-black rounded-lg overflow-hidden border border-slate-800">
                <video
                  ref={videoRef}
                  src={`/api/matches/${match.id}/video`}
                  controls
                  preload="metadata"
                  onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
                  className="w-full h-full object-contain"
                />
              </div>

              <div className="grid grid-cols-2 sm:grid-cols-5 gap-2 text-xs">
                <InfoChip label="File" value={match.filename} />
                <InfoChip label="Size" value={formatBytes(match.file_size)} />
                <InfoChip label="Resolution" value={`${match.width}×${match.height}`} />
                <InfoChip label="FPS" value={`${match.fps} fps`} />
                <InfoChip label="Duration" value={formatDurationCompact(match.duration)} />
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-[11px] text-slate-400">
                <span>
                  Codec: <strong className="text-slate-200">{match.codec}</strong> • Audio:{" "}
                  <strong className="text-slate-200">
                    {match.has_audio ? match.audio_codec || "present" : "none"}
                  </strong>
                </span>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => handleCaptureRef("active")}
                    className="px-2.5 py-1 rounded bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-500/30 text-emerald-300 inline-flex items-center gap-1"
                    title="Save current video frame as Active POV reference screenshot"
                  >
                    <Camera className="w-3 h-3" /> Set Active Ref @ {formatTime(currentTime)}
                  </button>
                  <button
                    type="button"
                    onClick={() => handleCaptureRef("spectator")}
                    className="px-2.5 py-1 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 inline-flex items-center gap-1"
                    title="Save current video frame as Spectator POV reference screenshot"
                  >
                    <Camera className="w-3 h-3" /> Set Spec Ref @ {formatTime(currentTime)}
                  </button>
                </div>
              </div>
            </div>

            {/* STEP 2 — MATCH CONFIGURATION + STEP 3 CONTROLS */}
            <div className="lg:col-span-5 rounded-xl bg-[#111622] border border-slate-800/80 p-4 space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-white">Match Configuration</h2>
                {configSavedMsg && (
                  <span className="text-[11px] text-emerald-400">{configSavedMsg}</span>
                )}
              </div>

              <div className="space-y-3 text-xs">
                <div>
                  <label className="block text-slate-400 mb-1">Project Name</label>
                  <input
                    type="text"
                    value={projectName}
                    onChange={(e) => setProjectName(e.target.value)}
                    className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-slate-100"
                  />
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-slate-400 mb-1">
                      Agent Played <span className="text-slate-500">(cue only)</span>
                    </label>
                    <select
                      value={agent}
                      onChange={(e) => setAgent(e.target.value)}
                      className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-slate-100"
                    >
                      <option value="">Any / Unknown</option>
                      {VALORANT_AGENTS.filter(Boolean).map((ag) => (
                        <option key={ag} value={ag}>
                          {ag}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-slate-400 mb-1">
                      In-Game Username <span className="text-slate-500">(optional)</span>
                    </label>
                    <input
                      type="text"
                      value={username}
                      onChange={(e) => setUsername(e.target.value)}
                      placeholder="e.g. AcePlayer#VAL"
                      className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-slate-100"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-slate-400 mb-1">Analysis Sensitivity</label>
                  <div className="grid grid-cols-2 gap-2">
                    {(["normal", "high"] as const).map((mode) => (
                      <button
                        key={mode}
                        type="button"
                        onClick={() => setSensitivity(mode)}
                        className={`px-3 py-2 rounded-lg border font-medium capitalize ${
                          sensitivity === mode
                            ? "bg-rose-500/15 border-rose-500/40 text-rose-200"
                            : "bg-slate-900 border-slate-800 text-slate-300"
                        }`}
                      >
                        {mode} {mode === "high" ? "(2× dense)" : "(balanced)"}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Optional Reference Screenshots */}
                <div className="rounded-lg bg-slate-900/70 border border-slate-800 p-3 space-y-2">
                  <div className="text-[11px] font-medium text-slate-300">
                    Reference Screenshots (Optional)
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <button
                      type="button"
                      onClick={() => activeRefInput.current?.click()}
                      className="px-2.5 py-2 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 text-[11px] truncate"
                    >
                      {match.active_ref_path ? "✓ Active POV Ref Set" : "+ Upload Active POV"}
                    </button>
                    <button
                      type="button"
                      onClick={() => specRefInput.current?.click()}
                      className="px-2.5 py-2 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 text-[11px] truncate"
                    >
                      {match.spectator_ref_path ? "✓ Spectator Ref Set" : "+ Upload Spectator POV"}
                    </button>
                    <input
                      ref={activeRefInput}
                      type="file"
                      accept="image/*"
                      className="hidden"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f) handleUploadRefs(f, null);
                        e.target.value = "";
                      }}
                    />
                    <input
                      ref={specRefInput}
                      type="file"
                      accept="image/*"
                      className="hidden"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f) handleUploadRefs(null, f);
                        e.target.value = "";
                      }}
                    />
                  </div>
                  {(match.active_ref_path || match.spectator_ref_path) && (
                    <div className="grid grid-cols-2 gap-2 pt-1">
                      {match.active_ref_path && (
                        <img
                          src={`/api/matches/${match.id}/reference/active?t=${match.updated_at}`}
                          alt="Active POV reference"
                          className="h-14 w-full object-cover rounded border border-emerald-500/40"
                        />
                      )}
                      {match.spectator_ref_path && (
                        <img
                          src={`/api/matches/${match.id}/reference/spectator?t=${match.updated_at}`}
                          alt="Spectator POV reference"
                          className="h-14 w-full object-cover rounded border border-slate-600"
                        />
                      )}
                    </div>
                  )}
                </div>

                <div className="flex gap-2 pt-1">
                  <button
                    type="button"
                    onClick={handleSaveConfig}
                    className="px-3 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 font-medium"
                  >
                    Save Config
                  </button>
                  {!isAnalyzing ? (
                    <>
                      <button
                        type="button"
                        onClick={() => handleStartAnalysis(false)}
                        className="flex-1 px-4 py-2 rounded-lg bg-rose-600 hover:bg-rose-500 text-white font-semibold inline-flex items-center justify-center gap-2"
                      >
                        <Play className="w-3.5 h-3.5" />
                        {match.analysis_status === "completed" ? "Re-run POV Analysis" : "Start AI POV Analysis"}
                      </button>
                      {progress?.status === "cancelled" && (
                        <button
                          type="button"
                          onClick={() => handleStartAnalysis(true)}
                          className="px-3 py-2 rounded-lg bg-amber-600/20 hover:bg-amber-600/35 border border-amber-500/40 text-amber-300 font-medium"
                        >
                          Resume
                        </button>
                      )}
                    </>
                  ) : (
                    <button
                      type="button"
                      onClick={handleCancelAnalysis}
                      className="flex-1 px-4 py-2 rounded-lg bg-amber-600 hover:bg-amber-500 text-white font-semibold inline-flex items-center justify-center gap-2"
                    >
                      <Square className="w-3.5 h-3.5" /> Cancel Analysis
                    </button>
                  )}
                </div>
              </div>

              {/* Analysis Progress Box */}
              {progress && progress.status !== "idle" && (
                <div className="rounded-lg bg-slate-900/90 border border-slate-800 p-3 space-y-2 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-medium text-slate-200 inline-flex items-center gap-1.5">
                      {isAnalyzing ? (
                        <Loader2 className="w-3.5 h-3.5 animate-spin text-rose-400" />
                      ) : progress.status === "completed" ? (
                        <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                      ) : (
                        <Cpu className="w-3.5 h-3.5 text-amber-400" />
                      )}
                      Stage: {progress.stage}
                    </span>
                    <span className="font-mono text-slate-300">{progress.progress.toFixed(0)}%</span>
                  </div>
                  <div className="h-2 rounded-full bg-slate-800 overflow-hidden">
                    <div
                      className={`h-full transition-all ${
                        progress.status === "completed"
                          ? "bg-emerald-500"
                          : progress.status === "failed"
                          ? "bg-rose-500"
                          : "bg-rose-500"
                      }`}
                      style={{ width: `${Math.min(100, Math.max(2, progress.progress))}%` }}
                    />
                  </div>
                  <div className="text-[11px] text-slate-400">{progress.message}</div>
                </div>
              )}
            </div>
          </div>

          {/* STEP 4 — TIMELINE & MANUAL CORRECTIONS */}
          {timeline && (
            <div className="space-y-5">
              <TimelinePanel
                timeline={timeline}
                currentTime={currentTime}
                onSeekVideo={(t) => {
                  if (videoRef.current) {
                    videoRef.current.currentTime = t;
                    setCurrentTime(t);
                  }
                }}
                onUpdateSegment={handleUpdateSegment}
                onMergeSegments={handleMergeSegments}
                onSplitSegment={handleSplitSegment}
              />

              {/* STEP 5 — AUTOMATIC CLIP EXTRACTION */}
              <div className="rounded-xl bg-[#111622] border border-slate-800/80 p-5 space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h3 className="text-base font-semibold text-white flex items-center gap-2">
                      <Wand2 className="w-4 h-4 text-rose-400" />
                      Extract Active POV Clips
                    </h3>
                    <p className="text-xs text-slate-400 mt-0.5">
                      Preserves original resolution ({match.width}×{match.height}), FPS ({match.fps}), aspect ratio, and audio without touching the original file.
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      disabled={extracting || timeline.active_segment_count === 0}
                      onClick={handleExtractClips}
                      className="px-4 py-2.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-xs font-semibold text-white inline-flex items-center gap-2"
                    >
                      {extracting ? (
                        <Loader2 className="w-4 h-4 animate-spin" />
                      ) : (
                        <Film className="w-4 h-4" />
                      )}
                      {extracting ? "Extracting with FFmpeg..." : "Extract Active POV Clips"}
                    </button>
                    {extractMsg && (
                      <button
                        onClick={() => onGoToClips(match.id)}
                        className="px-4 py-2.5 rounded-lg bg-rose-600 hover:bg-rose-500 text-xs font-semibold text-white"
                      >
                        Open Clip Review Workspace →
                      </button>
                    )}
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-3 pb-1">
                  <label className="flex items-center gap-2 rounded-lg bg-rose-500/10 border border-rose-500/35 px-3.5 py-2 cursor-pointer text-xs">
                    <input
                      type="checkbox"
                      checked={killsOnly}
                      onChange={(e) => setKillsOnly(e.target.checked)}
                    />
                    <span className="text-rose-200 font-semibold">
                      Kills Only (Extract only Active POV kills — skips idle walking & teammates)
                    </span>
                  </label>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 text-xs">
                  {killsOnly ? (
                    <>
                      <div>
                        <label className="block text-slate-400 mb-1">Pre-Kill Padding (s)</label>
                        <input
                          type="number"
                          step="0.5"
                          min="0.5"
                          max="15"
                          value={killPrePadding}
                          onChange={(e) => setKillPrePadding(parseFloat(e.target.value) || 4.0)}
                          className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-1.5 text-slate-100"
                        />
                      </div>
                      <div>
                        <label className="block text-slate-400 mb-1">Post-Kill Padding (s)</label>
                        <input
                          type="number"
                          step="0.5"
                          min="0.5"
                          max="10"
                          value={killPostPadding}
                          onChange={(e) => setKillPostPadding(parseFloat(e.target.value) || 2.0)}
                          className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-1.5 text-slate-100"
                        />
                      </div>
                    </>
                  ) : (
                    <>
                      <div>
                        <label className="block text-slate-400 mb-1">Padding Before (s)</label>
                        <input
                          type="number"
                          step="0.2"
                          min="0"
                          max="10"
                          value={paddingBefore}
                          onChange={(e) => setPaddingBefore(parseFloat(e.target.value) || 0)}
                          className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-1.5 text-slate-100"
                        />
                      </div>
                      <div>
                        <label className="block text-slate-400 mb-1">Padding After (s)</label>
                        <input
                          type="number"
                          step="0.2"
                          min="0"
                          max="10"
                          value={paddingAfter}
                          onChange={(e) => setPaddingAfter(parseFloat(e.target.value) || 0)}
                          className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-1.5 text-slate-100"
                        />
                      </div>
                    </>
                  )}
                  <div>
                    <label className="block text-slate-400 mb-1">Gap Merge (s)</label>
                    <input
                      type="number"
                      step="0.2"
                      min="0"
                      max="10"
                      value={gapMerge}
                      onChange={(e) => setGapMerge(parseFloat(e.target.value) || 0)}
                      className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-1.5 text-slate-100"
                    />
                  </div>
                  <label className="flex items-center gap-2 rounded-lg bg-slate-900/70 border border-slate-800 px-3 py-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={includeUncertain}
                      onChange={(e) => setIncludeUncertain(e.target.checked)}
                    />
                    <span className="text-slate-300">Include Uncertain</span>
                  </label>
                  <label className="flex items-center gap-2 rounded-lg bg-slate-900/70 border border-slate-800 px-3 py-2 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={streamCopy}
                      onChange={(e) => setStreamCopy(e.target.checked)}
                    />
                    <span className="text-slate-300">Fast Stream Copy</span>
                  </label>
                </div>

                {extractMsg && (
                  <div className="rounded-lg bg-emerald-500/10 border border-emerald-500/30 px-3.5 py-2.5 text-xs text-emerald-300 flex items-center gap-2">
                    <CheckCircle2 className="w-4 h-4 shrink-0" />
                    {extractMsg}
                  </div>
                )}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
};

const InfoChip: React.FC<{ label: string; value: string }> = ({ label, value }) => (
  <div className="rounded-lg bg-slate-900/80 border border-slate-800 px-2.5 py-1.5 min-w-0">
    <div className="text-[10px] text-slate-500 uppercase">{label}</div>
    <div className="text-xs font-medium text-slate-200 truncate" title={value}>
      {value}
    </div>
  </div>
);
