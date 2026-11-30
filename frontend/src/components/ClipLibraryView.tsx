import React, { useEffect, useRef, useState } from "react";
import {
  ArrowDown,
  ArrowUp,
  Check,
  CheckCircle2,
  Download,
  Film,
  Keyboard,
  Pause,
  Play,
  RotateCcw,
  Save,
  Scissors,
  Search,
  Trash2,
} from "lucide-react";
import { api } from "../api/client";
import type { ClipItem, ProjectSummary } from "../types";
import { formatTime } from "../utils/format";
import { ExportModal } from "./ExportModal";
import { useFeedback } from "./FeedbackUI";

interface ClipLibraryViewProps {
  initialMatchId: string | null;
}

export const ClipLibraryView: React.FC<ClipLibraryViewProps> = ({ initialMatchId }) => {
  const { notify } = useFeedback();
  const [clips, setClips] = useState<ClipItem[]>([]);
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [matchFilter, setMatchFilter] = useState<string>(initialMatchId || "");
  const [statusFilter, setStatusFilter] = useState<string>("active");
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState("order");
  const [loading, setLoading] = useState(true);

  const [selectedClipId, setSelectedClipId] = useState<string | null>(null);
  const [checkedIds, setCheckedIds] = useState<string[]>([]);
  const [showExport, setShowExport] = useState(false);

  // Active editor fields
  const [editName, setEditName] = useState("");
  const [trimStart, setTrimStart] = useState(0);
  const [trimEnd, setTrimEnd] = useState(0);
  const [clipPlayhead, setClipPlayhead] = useState(0);
  const [previewingTrim, setPreviewingTrim] = useState(false);
  const [isPlaying, setIsPlaying] = useState(false);
  const [saving, setSaving] = useState(false);
  const [draggingHandle, setDraggingHandle] = useState<"in" | "out" | null>(null);

  const videoRef = useRef<HTMLVideoElement>(null);
  const trimTrackRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (initialMatchId) setMatchFilter(initialMatchId);
  }, [initialMatchId]);

  const loadData = async () => {
    setLoading(true);
    try {
      const [projRes, clipRes] = await Promise.all([
        api.listProjects(),
        api.listClips({
          match_id: matchFilter || undefined,
          status: statusFilter === "active" ? undefined : statusFilter,
          search: search || undefined,
          sort,
        }),
      ]);
      setProjects(projRes.projects);
      setClips(clipRes.clips);
      if (clipRes.clips.length > 0) {
        const stillExists = clipRes.clips.find((c) => c.id === selectedClipId);
        if (!stillExists) {
          selectClip(clipRes.clips[0]);
        }
      } else {
        setSelectedClipId(null);
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [matchFilter, statusFilter, sort]);

  const selectClip = (clip: ClipItem) => {
    setSelectedClipId(clip.id);
    setEditName(clip.name);
    setTrimStart(clip.trim_start);
    setTrimEnd(clip.trim_end);
    setPreviewingTrim(false);
    setIsPlaying(false);
    setClipPlayhead(clip.trim_start);
  };

  const activeClip = clips.find((c) => c.id === selectedClipId) || null;

  const hasUnsavedChanges = Boolean(
    activeClip &&
      (editName.trim() !== activeClip.name ||
        Math.abs(trimStart - activeClip.trim_start) > 0.01 ||
        Math.abs(trimEnd - activeClip.trim_end) > 0.01)
  );

  const handleSaveClipEdit = async () => {
    if (!activeClip) return;
    setSaving(true);
    try {
      const updated = await api.updateClip(activeClip.id, {
        name: editName.trim() || activeClip.name,
        trim_start: trimStart,
        trim_end: trimEnd,
      });
      setClips((prev) => prev.map((c) => (c.id === updated.id ? updated : c)));
      notify(
        `Saved "${updated.name}" (${updated.trim_start.toFixed(2)}s → ${updated.trim_end.toFixed(
          2
        )}s, kept ${updated.trimmed_duration.toFixed(1)}s).`,
        "success"
      );
    } catch (err) {
      notify(err instanceof Error ? err.message : "Failed to save clip edits.", "error");
    } finally {
      setSaving(false);
    }
  };

  const handleStatusChange = async (
    clipId: string,
    status: "unreviewed" | "approved" | "deleted"
  ) => {
    try {
      if (status === "deleted") {
        await api.deleteClip(clipId, false);
        notify("Clip moved to Deleted (recoverable).", "info");
      } else {
        const isActive = activeClip && activeClip.id === clipId;
        await api.updateClip(
          clipId,
          isActive
            ? {
                name: editName.trim() || activeClip.name,
                trim_start: trimStart,
                trim_end: trimEnd,
                status,
              }
            : { status }
        );
        notify(
          status === "approved" ? "Clip saved & marked Approved." : "Clip marked Unreviewed.",
          "success"
        );
      }
      await loadData();
    } catch (err) {
      notify(err instanceof Error ? err.message : "Could not update clip status.", "error");
    }
  };

  const handleRestore = async (clipId: string) => {
    await api.restoreClip(clipId);
    notify("Clip restored to active library.", "success");
    await loadData();
  };

  const handleBulkApprove = async () => {
    for (const id of checkedIds) {
      await api.updateClip(id, { status: "approved" });
    }
    notify(`Approved ${checkedIds.length} selected clips.`, "success");
    setCheckedIds([]);
    await loadData();
  };

  const handleBulkDelete = async () => {
    for (const id of checkedIds) {
      await api.deleteClip(id, false);
    }
    notify(`Deleted ${checkedIds.length} selected clips.`, "info");
    setCheckedIds([]);
    await loadData();
  };

  const handleMoveClip = async (idx: number, dir: -1 | 1) => {
    const target = idx + dir;
    if (target < 0 || target >= clips.length) return;
    const reordered = [...clips];
    const [moved] = reordered.splice(idx, 1);
    reordered.splice(target, 0, moved);
    setClips(reordered);
    await api.reorderClips(reordered.map((c) => c.id));
  };

  const togglePlayPause = () => {
    const vid = videoRef.current;
    if (!vid) return;
    if (vid.paused) {
      vid.play();
      setIsPlaying(true);
    } else {
      vid.pause();
      setIsPlaying(false);
      setPreviewingTrim(false);
    }
  };

  const handlePreviewTrimmed = () => {
    const vid = videoRef.current;
    if (!vid || !activeClip) return;
    setPreviewingTrim(true);
    vid.currentTime = trimStart;
    vid.play();
    setIsPlaying(true);
  };

  const seekBy = (delta: number) => {
    const vid = videoRef.current;
    if (!vid || !activeClip) return;
    const next = Math.max(0, Math.min(activeClip.duration, vid.currentTime + delta));
    vid.currentTime = next;
    setClipPlayhead(next);
  };

  // Drag handler for unified dual-handle visual trim track
  useEffect(() => {
    if (!draggingHandle || !activeClip) return;
    const onMove = (ev: MouseEvent) => {
      if (!trimTrackRef.current) return;
      const rect = trimTrackRef.current.getBoundingClientRect();
      const ratio = Math.min(1, Math.max(0, (ev.clientX - rect.left) / rect.width));
      const t = Number((ratio * activeClip.duration).toFixed(2));
      if (draggingHandle === "in") {
        setTrimStart(Math.min(t, Math.max(0, trimEnd - 0.25)));
      } else {
        setTrimEnd(Math.max(t, Math.min(activeClip.duration, trimStart + 0.25)));
      }
    };
    const onUp = () => setDraggingHandle(null);
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
    return () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
  }, [draggingHandle, activeClip, trimStart, trimEnd]);

  // Keyboard editing shortcuts when focus is not inside an input/select/textarea
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (!activeClip || showExport) return;
      const tag = (e.target as HTMLElement | null)?.tagName?.toLowerCase();
      if (tag === "input" || tag === "textarea" || tag === "select") return;

      const key = e.key.toLowerCase();
      if (e.code === "Space") {
        e.preventDefault();
        togglePlayPause();
      } else if (key === "i") {
        e.preventDefault();
        setTrimStart(Math.min(clipPlayhead, Math.max(0, trimEnd - 0.25)));
      } else if (key === "o") {
        e.preventDefault();
        setTrimEnd(Math.max(clipPlayhead, Math.min(activeClip.duration, trimStart + 0.25)));
      } else if (key === "p") {
        e.preventDefault();
        handlePreviewTrimmed();
      } else if (key === "s") {
        e.preventDefault();
        handleSaveClipEdit();
      } else if (key === "a" && activeClip.status !== "deleted") {
        e.preventDefault();
        handleStatusChange(
          activeClip.id,
          activeClip.status === "approved" ? "unreviewed" : "approved"
        );
      } else if (e.key === "ArrowLeft") {
        e.preventDefault();
        seekBy(-1);
      } else if (e.key === "ArrowRight") {
        e.preventDefault();
        seekBy(1);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [activeClip, showExport, clipPlayhead, trimStart, trimEnd, editName]);

  const activeMatchIdForExport =
    matchFilter || activeClip?.match_id || clips[0]?.match_id || "";
  const approvedCount = clips.filter((c) => c.status === "approved").length;

  const trimInPct = activeClip && activeClip.duration > 0 ? (trimStart / activeClip.duration) * 100 : 0;
  const trimOutPct = activeClip && activeClip.duration > 0 ? (trimEnd / activeClip.duration) * 100 : 100;
  const playheadPct =
    activeClip && activeClip.duration > 0
      ? Math.min(100, Math.max(0, (clipPlayhead / activeClip.duration) * 100))
      : 0;

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-white">Clip Review Workspace</h1>
          <p className="text-xs text-slate-400 mt-0.5">
            Preview, trim, rename, reorder, approve, and export clean gameplay clips. Original recordings stay untouched.
          </p>
        </div>

        <div className="flex items-center gap-2">
          {checkedIds.length > 0 && (
            <>
              <button
                onClick={handleBulkApprove}
                className="px-3 py-2 rounded-lg bg-emerald-600/20 hover:bg-emerald-600/35 border border-emerald-500/40 text-xs font-medium text-emerald-300 inline-flex items-center gap-1.5"
              >
                <Check className="w-3.5 h-3.5" /> Approve ({checkedIds.length})
              </button>
              <button
                onClick={handleBulkDelete}
                className="px-3 py-2 rounded-lg bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/35 text-xs font-medium text-rose-300 inline-flex items-center gap-1.5"
              >
                <Trash2 className="w-3.5 h-3.5" /> Delete ({checkedIds.length})
              </button>
            </>
          )}
          <button
            disabled={!activeMatchIdForExport || clips.length === 0}
            onClick={() => setShowExport(true)}
            className="px-4 py-2 rounded-lg bg-rose-600 hover:bg-rose-500 disabled:opacity-40 text-xs font-semibold text-white inline-flex items-center gap-2 shadow-lg shadow-rose-950/40"
          >
            <Download className="w-4 h-4" /> Export Clips
          </button>
        </div>
      </div>

      {/* Filters Bar */}
      <div className="rounded-xl bg-[#111622] border border-slate-800/80 p-3 flex flex-wrap items-center gap-3 text-xs">
        <div className="relative flex-1 min-w-[180px]">
          <Search className="w-3.5 h-3.5 text-slate-500 absolute left-3 top-2.5" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && loadData()}
            placeholder="Search clip name..."
            className="w-full rounded-lg bg-slate-900 border border-slate-700 pl-8 pr-3 py-1.5 text-slate-100"
          />
        </div>

        <select
          value={matchFilter}
          onChange={(e) => setMatchFilter(e.target.value)}
          className="rounded-lg bg-slate-900 border border-slate-700 px-3 py-1.5 text-slate-100"
        >
          <option value="">All Match Projects</option>
          {projects
            .filter((p) => p.match_id)
            .map((p) => (
              <option key={p.id} value={p.match_id!}>
                {p.name} ({p.clip_count} clips)
              </option>
            ))}
        </select>

        <div className="flex rounded-lg bg-slate-900 border border-slate-700 p-0.5">
          {[
            { id: "active", label: "All Active" },
            { id: "approved", label: "Approved" },
            { id: "unreviewed", label: "Unreviewed" },
            { id: "deleted", label: "Deleted" },
          ].map((tab) => (
            <button
              key={tab.id}
              onClick={() => setStatusFilter(tab.id)}
              className={`px-2.5 py-1 rounded-md font-medium ${
                statusFilter === tab.id
                  ? "bg-rose-600 text-white"
                  : "text-slate-400 hover:text-slate-200"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <select
          value={sort}
          onChange={(e) => setSort(e.target.value)}
          className="rounded-lg bg-slate-900 border border-slate-700 px-3 py-1.5 text-slate-100"
        >
          <option value="order">Sort: Custom Order</option>
          <option value="timestamp">Sort: Match Timestamp</option>
          <option value="confidence_desc">Sort: Highest Confidence</option>
          <option value="duration_desc">Sort: Longest Duration</option>
          <option value="newest">Sort: Newest</option>
        </select>
      </div>

      {/* Main Split: Gallery (left) + Active Clip Trimmer & Player (right) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Clip Gallery */}
        <div className="lg:col-span-6 space-y-2.5 max-h-[720px] overflow-y-auto pr-1">
          {loading ? (
            <div className="rounded-xl bg-[#111622] border border-slate-800 p-10 text-center text-xs text-slate-400">
              Loading clips...
            </div>
          ) : clips.length === 0 ? (
            <div className="rounded-xl bg-[#111622] border border-dashed border-slate-800 p-10 text-center text-xs text-slate-500">
              <Film className="w-8 h-8 mx-auto mb-2 text-slate-600" />
              No clips match the current filter. Run POV analysis & extraction first.
            </div>
          ) : (
            clips.map((clip, idx) => {
              const isSelected = clip.id === selectedClipId;
              const isChecked = checkedIds.includes(clip.id);
              return (
                <div
                  key={clip.id}
                  onClick={() => selectClip(clip)}
                  className={`cursor-pointer rounded-xl border p-3 flex items-center gap-3 transition-colors ${
                    isSelected
                      ? "bg-[#172033] border-rose-500/50 shadow-md"
                      : "bg-[#111622] border-slate-800/80 hover:border-slate-700"
                  }`}
                >
                  <input
                    type="checkbox"
                    checked={isChecked}
                    onClick={(e) => e.stopPropagation()}
                    onChange={(e) => {
                      setCheckedIds((prev) =>
                        e.target.checked
                          ? [...prev, clip.id]
                          : prev.filter((id) => id !== clip.id)
                      );
                    }}
                    className="rounded border-slate-600 shrink-0"
                  />

                  <div className="w-28 h-16 rounded-lg bg-slate-950 border border-slate-800 overflow-hidden shrink-0 relative">
                    <img
                      src={`/api/clips/${clip.id}/thumbnail`}
                      alt={clip.name}
                      className="w-full h-full object-cover"
                      onError={(e) => {
                        e.currentTarget.style.display = "none";
                      }}
                    />
                    <span className="absolute bottom-1 right-1 px-1 py-0.5 rounded bg-black/80 text-[10px] font-mono text-white">
                      {clip.trimmed_duration.toFixed(1)}s
                    </span>
                  </div>

                  <div className="flex-1 min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-[11px] font-mono text-slate-500">
                        #{clip.clip_index}
                      </span>
                      <span className="text-sm font-semibold text-white truncate">
                        {clip.name}
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-400 mt-0.5 flex flex-wrap items-center gap-2">
                      <span>Match @ {formatTime(clip.match_start_time)}</span>
                      <span>•</span>
                      <span>{(clip.confidence * 100).toFixed(0)}% conf</span>
                      <span>•</span>
                      <span
                        className={`px-1.5 py-0.5 rounded text-[10px] uppercase font-medium ${
                          clip.status === "approved"
                            ? "bg-emerald-500/15 text-emerald-300"
                            : clip.status === "deleted"
                            ? "bg-rose-500/15 text-rose-300"
                            : "bg-slate-800 text-slate-300"
                        }`}
                      >
                        {clip.status}
                      </span>
                    </div>
                  </div>

                  <div
                    className="flex flex-col gap-1 shrink-0"
                    onClick={(e) => e.stopPropagation()}
                  >
                    {clip.status === "deleted" ? (
                      <button
                        onClick={() => handleRestore(clip.id)}
                        title="Restore clip"
                        className="p-1.5 rounded bg-emerald-500/15 hover:bg-emerald-500/30 text-emerald-300"
                      >
                        <RotateCcw className="w-3.5 h-3.5" />
                      </button>
                    ) : (
                      <>
                        <button
                          onClick={() => handleMoveClip(idx, -1)}
                          disabled={idx === 0}
                          className="p-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 disabled:opacity-30"
                          title="Move up"
                        >
                          <ArrowUp className="w-3 h-3" />
                        </button>
                        <button
                          onClick={() => handleMoveClip(idx, 1)}
                          disabled={idx === clips.length - 1}
                          className="p-1 rounded bg-slate-800 hover:bg-slate-700 text-slate-300 disabled:opacity-30"
                          title="Move down"
                        >
                          <ArrowDown className="w-3 h-3" />
                        </button>
                      </>
                    )}
                  </div>
                </div>
              );
            })
          )}
        </div>

        {/* Clip Player & Unified Visual Trim Scrubber */}
        <div className="lg:col-span-6 rounded-xl bg-[#111622] border border-slate-800/80 p-4 space-y-4 h-fit sticky top-4">
          {!activeClip ? (
            <div className="py-24 text-center text-xs text-slate-500">
              Select a clip from the gallery to preview, trim, rename, or approve.
            </div>
          ) : (
            <>
              <div className="aspect-video bg-black rounded-lg overflow-hidden border border-slate-800">
                <video
                  ref={videoRef}
                  key={activeClip.id}
                  src={`/api/clips/${activeClip.id}/media`}
                  controls
                  onPlay={() => setIsPlaying(true)}
                  onPause={() => setIsPlaying(false)}
                  onTimeUpdate={(e) => {
                    const t = e.currentTarget.currentTime;
                    setClipPlayhead(t);
                    if (previewingTrim && t >= trimEnd) {
                      e.currentTarget.pause();
                      setPreviewingTrim(false);
                      setIsPlaying(false);
                    }
                  }}
                  className="w-full h-full object-contain"
                />
              </div>

              {/* Playback & Preview Trimmed Controls */}
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <div className="flex items-center gap-2">
                  <button
                    onClick={togglePlayPause}
                    className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-100 inline-flex items-center gap-1.5 font-medium"
                  >
                    {isPlaying ? <Pause className="w-3.5 h-3.5" /> : <Play className="w-3.5 h-3.5" />}
                    {isPlaying ? "Pause" : "Play"}
                  </button>
                  <button
                    onClick={handlePreviewTrimmed}
                    className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white inline-flex items-center gap-1.5 font-medium"
                  >
                    <Scissors className="w-3.5 h-3.5" /> Preview Trimmed ({(trimEnd - trimStart).toFixed(1)}s)
                  </button>
                </div>
                <span className="font-mono text-slate-400">
                  Playhead: {formatTime(clipPlayhead)} / {formatTime(activeClip.duration)}
                </span>
              </div>

              {/* Unified Dual-Handle Visual Trim Track */}
              <div className="space-y-2 pt-2 border-t border-slate-800 text-xs">
                <div className="flex items-center justify-between text-[11px]">
                  <span className="text-slate-300 font-medium">
                    Trim Range:{" "}
                    <span className="font-mono text-emerald-400">{trimStart.toFixed(2)}s</span> →{" "}
                    <span className="font-mono text-rose-400">{trimEnd.toFixed(2)}s</span>{" "}
                    <span className="text-slate-400">
                      (kept {(trimEnd - trimStart).toFixed(2)}s of {activeClip.duration.toFixed(2)}s)
                    </span>
                  </span>
                  <div className="flex items-center gap-2.5">
                    <button
                      type="button"
                      onClick={() =>
                        setTrimStart(Math.min(clipPlayhead, Math.max(0, trimEnd - 0.25)))
                      }
                      className="text-emerald-400 hover:text-emerald-300 font-medium"
                    >
                      Set In (I)
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        setTrimEnd(
                          Math.max(clipPlayhead, Math.min(activeClip.duration, trimStart + 0.25))
                        )
                      }
                      className="text-rose-400 hover:text-rose-300 font-medium"
                    >
                      Set Out (O)
                    </button>
                  </div>
                </div>

                {/* Interactive Range Bar */}
                <div
                  ref={trimTrackRef}
                  onClick={(e) => {
                    if (!trimTrackRef.current || !videoRef.current || activeClip.duration <= 0) return;
                    const rect = trimTrackRef.current.getBoundingClientRect();
                    const ratio = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width));
                    const target = ratio * activeClip.duration;
                    videoRef.current.currentTime = target;
                    setClipPlayhead(target);
                  }}
                  className="relative h-9 rounded-lg bg-slate-950 border border-slate-800 cursor-pointer select-none overflow-hidden"
                >
                  {/* Dimmed left trimmed-out zone */}
                  <div
                    className="absolute inset-y-0 left-0 bg-slate-900/85"
                    style={{ width: `${trimInPct}%` }}
                  />
                  {/* Active kept region */}
                  <div
                    className="absolute inset-y-0 bg-gradient-to-r from-emerald-500/25 via-indigo-500/20 to-rose-500/25 border-y-2 border-emerald-400/70"
                    style={{
                      left: `${trimInPct}%`,
                      width: `${Math.max(1, trimOutPct - trimInPct)}%`,
                    }}
                  />
                  {/* Dimmed right trimmed-out zone */}
                  <div
                    className="absolute inset-y-0 right-0 bg-slate-900/85"
                    style={{ width: `${Math.max(0, 100 - trimOutPct)}%` }}
                  />

                  {/* Playhead needle */}
                  <div
                    className="absolute inset-y-0 w-0.5 bg-white shadow-[0_0_6px_#fff] pointer-events-none z-10"
                    style={{ left: `${playheadPct}%` }}
                  />

                  {/* Draggable In handle */}
                  <button
                    type="button"
                    aria-label="Drag Trim Start"
                    onMouseDown={(e) => {
                      e.stopPropagation();
                      setDraggingHandle("in");
                    }}
                    style={{ left: `${trimInPct}%` }}
                    className="absolute top-0 bottom-0 -translate-x-1/2 w-3 bg-emerald-500 hover:bg-emerald-400 border border-white/80 rounded-sm cursor-ew-resize z-20"
                  />

                  {/* Draggable Out handle */}
                  <button
                    type="button"
                    aria-label="Drag Trim End"
                    onMouseDown={(e) => {
                      e.stopPropagation();
                      setDraggingHandle("out");
                    }}
                    style={{ left: `${trimOutPct}%` }}
                    className="absolute top-0 bottom-0 -translate-x-1/2 w-3 bg-rose-500 hover:bg-rose-400 border border-white/80 rounded-sm cursor-ew-resize z-20"
                  />
                </div>

                {/* Rename + Action Buttons */}
                <div>
                  <label className="block text-slate-400 mb-1">Clip Name</label>
                  <input
                    type="text"
                    value={editName}
                    onChange={(e) => setEditName(e.target.value)}
                    className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-1.5 text-slate-100"
                  />
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                  <button
                    disabled={saving}
                    onClick={handleSaveClipEdit}
                    className={`px-3.5 py-2 rounded-lg font-medium inline-flex items-center gap-1.5 transition-colors ${
                      hasUnsavedChanges
                        ? "bg-indigo-600 hover:bg-indigo-500 text-white"
                        : "bg-slate-800 hover:bg-slate-700 text-slate-100"
                    }`}
                  >
                    <Save className="w-3.5 h-3.5" />
                    {saving
                      ? "Saving..."
                      : hasUnsavedChanges
                      ? "Save Name & Trim *"
                      : "Save Name & Trim"}
                  </button>

                  <div className="flex items-center gap-2">
                    {activeClip.status === "deleted" ? (
                      <button
                        onClick={() => handleRestore(activeClip.id)}
                        className="px-3.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white font-semibold inline-flex items-center gap-1.5"
                      >
                        <RotateCcw className="w-3.5 h-3.5" /> Restore Clip
                      </button>
                    ) : (
                      <>
                        <button
                          onClick={() => handleStatusChange(activeClip.id, "deleted")}
                          className="px-3 py-2 rounded-lg bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/35 text-rose-300 font-medium inline-flex items-center gap-1.5"
                        >
                          <Trash2 className="w-3.5 h-3.5" /> Delete
                        </button>
                        <button
                          onClick={() =>
                            handleStatusChange(
                              activeClip.id,
                              activeClip.status === "approved" ? "unreviewed" : "approved"
                            )
                          }
                          className={`px-4 py-2 rounded-lg font-semibold inline-flex items-center gap-1.5 ${
                            activeClip.status === "approved"
                              ? "bg-emerald-500/20 border border-emerald-500/40 text-emerald-300"
                              : "bg-emerald-600 hover:bg-emerald-500 text-white"
                          }`}
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" />
                          {activeClip.status === "approved" ? "Approved ✓" : "Mark Approved"}
                        </button>
                      </>
                    )}
                  </div>
                </div>

                {/* Editing Shortcuts Hint */}
                <div className="pt-2 border-t border-slate-800/80 flex flex-wrap items-center gap-2 text-[10px] text-slate-500">
                  <Keyboard className="w-3 h-3 text-slate-400" />
                  <span><kbd className="px-1 py-0.5 rounded bg-slate-900 border border-slate-700 text-slate-300">Space</kbd> Play/Pause</span>
                  <span><kbd className="px-1 py-0.5 rounded bg-slate-900 border border-slate-700 text-slate-300">I</kbd>/<kbd className="px-1 py-0.5 rounded bg-slate-900 border border-slate-700 text-slate-300">O</kbd> Set In/Out</span>
                  <span><kbd className="px-1 py-0.5 rounded bg-slate-900 border border-slate-700 text-slate-300">P</kbd> Preview Trim</span>
                  <span><kbd className="px-1 py-0.5 rounded bg-slate-900 border border-slate-700 text-slate-300">S</kbd> Save</span>
                  <span><kbd className="px-1 py-0.5 rounded bg-slate-900 border border-slate-700 text-slate-300">A</kbd> Approve</span>
                  <span><kbd className="px-1 py-0.5 rounded bg-slate-900 border border-slate-700 text-slate-300">←/→</kbd> ±1s</span>
                </div>
              </div>
            </>
          )}
        </div>
      </div>

      {showExport && activeMatchIdForExport && (
        <ExportModal
          matchId={activeMatchIdForExport}
          selectedClipIds={checkedIds}
          approvedCount={approvedCount}
          onClose={() => setShowExport(false)}
        />
      )}
    </div>
  );
};
