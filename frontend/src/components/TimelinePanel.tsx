import React, { useRef, useState } from "react";
import {
  Check,
  Crosshair,
  GitMerge,
  Scissors,
  ShieldCheck,
  EyeOff,
  AlertTriangle,
  Clock,
} from "lucide-react";
import type { POVState, TimelineSegment, TimelineSummary } from "../types";
import { STATE_META, formatDurationCompact, formatTime } from "../utils/format";
import { useFeedback } from "./FeedbackUI";

interface TimelinePanelProps {
  timeline: TimelineSummary;
  currentTime: number;
  onSeekVideo: (time: number) => void;
  onUpdateSegment: (
    segmentId: string,
    payload: { state?: POVState; start_time?: number; end_time?: number; notes?: string }
  ) => Promise<void>;
  onMergeSegments: (segmentIds: string[]) => Promise<void>;
  onSplitSegment: (segmentId: string, splitTime: number) => Promise<void>;
}

export const TimelinePanel: React.FC<TimelinePanelProps> = ({
  timeline,
  currentTime,
  onSeekVideo,
  onUpdateSegment,
  onMergeSegments,
  onSplitSegment,
}) => {
  const { notify } = useFeedback();
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [editStart, setEditStart] = useState<string>("");
  const [editEnd, setEditEnd] = useState<string>("");
  const rulerRef = useRef<HTMLDivElement>(null);

  const primarySeg: TimelineSegment | undefined = timeline.segments.find(
    (s) => s.id === selectedIds[0]
  );

  const killMarkers = timeline.segments.flatMap((seg) =>
    (seg.signals?.kill_timestamps || []).map((kt) => ({
      time: kt,
      segId: seg.id,
    }))
  );

  const selectSegment = (seg: TimelineSegment, multi: boolean) => {
    if (multi) {
      setSelectedIds((prev) =>
        prev.includes(seg.id) ? prev.filter((id) => id !== seg.id) : [...prev, seg.id]
      );
    } else {
      setSelectedIds([seg.id]);
      setEditStart(seg.start_time.toFixed(2));
      setEditEnd(seg.end_time.toFixed(2));
      onSeekVideo(seg.start_time);
    }
  };

  const runAction = async (fn: () => Promise<void>, successText?: string) => {
    setBusy(true);
    try {
      await fn();
      if (successText) notify(successText, "success");
    } catch (err) {
      notify(err instanceof Error ? err.message : "Timeline operation failed.", "error");
    } finally {
      setBusy(false);
    }
  };

  const handleRulerClick = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!rulerRef.current || timeline.match_duration <= 0) return;
    const rect = rulerRef.current.getBoundingClientRect();
    const ratio = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width));
    onSeekVideo(ratio * timeline.match_duration);
  };

  const playheadPct =
    timeline.match_duration > 0
      ? Math.min(100, Math.max(0, (currentTime / timeline.match_duration) * 100))
      : 0;

  return (
    <div className="space-y-5">
      {/* Match Statistics */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-7 gap-3">
        <MetricTile label="Match Duration" value={formatDurationCompact(timeline.match_duration)} />
        <MetricTile
          label="Active POV"
          value={formatDurationCompact(timeline.active_duration)}
          accent="text-emerald-400"
        />
        <MetricTile
          label="Detected Kills"
          value={String(timeline.detected_kills_count ?? killMarkers.length)}
          accent="text-rose-400"
        />
        <MetricTile
          label="Spectating"
          value={formatDurationCompact(timeline.spectating_duration)}
          accent="text-slate-300"
        />
        <MetricTile
          label="Excluded Total"
          value={formatDurationCompact(timeline.excluded_duration)}
          accent="text-orange-400"
        />
        <MetricTile
          label="Active Segments"
          value={String(timeline.active_segment_count)}
          accent="text-emerald-400"
        />
        <MetricTile
          label="Uncertain Review"
          value={String(timeline.uncertain_segment_count)}
          accent="text-yellow-400"
        />
      </div>

      {/* Color-Coded Timeline Bar + Kill Pin Markers + Click Scrub Ruler */}
      <div className="rounded-xl bg-[#111622] border border-slate-800/80 p-4 space-y-2.5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold text-white">Gameplay Timeline</h3>
            <p className="text-xs text-slate-400">
              Click segments to preview & inspect, click red kill pins to jump to kills, or click the scrubber ruler to seek.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-3 text-xs">
            <LegendDot color="bg-emerald-500" label="Active POV" />
            <LegendDot color="bg-orange-500" label="Death / Transition" />
            <LegendDot color="bg-slate-500" label="Spectating" />
            <LegendDot color="bg-yellow-500" label="Uncertain" />
            <span className="inline-flex items-center gap-1.5 text-rose-300">
              <Crosshair className="w-3 h-3 text-rose-400" /> Kill Pin
            </span>
          </div>
        </div>

        {/* Interactive Scrub Ruler + Kill Markers */}
        <div
          ref={rulerRef}
          onClick={handleRulerClick}
          title="Click anywhere to scrub video playhead"
          className="relative h-6 rounded-md bg-slate-900/90 border border-slate-800/80 cursor-pointer select-none"
        >
          {killMarkers.map((km, idx) => {
            const pct =
              timeline.match_duration > 0
                ? Math.min(99.2, Math.max(0.8, (km.time / timeline.match_duration) * 100))
                : 0;
            return (
              <button
                key={`${km.segId}_${km.time}_${idx}`}
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  onSeekVideo(Math.max(0, km.time - 3.0));
                  notify(`Jumped to kill @ ${formatTime(km.time)}`, "info");
                }}
                style={{ left: `${pct}%` }}
                title={`Kill detected @ ${formatTime(km.time)} (click to preview)`}
                className="absolute -translate-x-1/2 top-0.5 w-5 h-5 rounded-full bg-rose-600/90 hover:bg-rose-500 border border-rose-200/70 flex items-center justify-center shadow-md z-10 transition-transform hover:scale-110"
              >
                <Crosshair className="w-3 h-3 text-white" />
              </button>
            );
          })}
          <div
            className="absolute top-0 bottom-0 w-0.5 bg-white/90 pointer-events-none z-20"
            style={{ left: `${playheadPct}%` }}
          />
        </div>

        <div className="relative h-12 rounded-lg bg-slate-950 border border-slate-800 overflow-hidden flex">
          {timeline.segments.map((seg) => {
            const widthPct =
              timeline.match_duration > 0
                ? (seg.duration / timeline.match_duration) * 100
                : 0;
            const meta = STATE_META[seg.state];
            const isSelected = selectedIds.includes(seg.id);
            return (
              <button
                key={seg.id}
                type="button"
                onClick={(e) => selectSegment(seg, e.ctrlKey || e.shiftKey || e.metaKey)}
                style={{ width: `${Math.max(widthPct, 0.35)}%` }}
                title={`${meta.label} (${formatTime(seg.start_time)} → ${formatTime(
                  seg.end_time
                )}) • Conf ${(seg.confidence * 100).toFixed(0)}%`}
                className={`h-full relative border-r border-slate-950/60 transition-opacity ${
                  meta.barClass
                } ${isSelected ? "ring-2 ring-white ring-inset z-10" : "opacity-90 hover:opacity-100"}`}
              />
            );
          })}
          {/* Playhead line */}
          <div
            className="absolute top-0 bottom-0 w-0.5 bg-white shadow-[0_0_8px_#fff] pointer-events-none z-20"
            style={{ left: `${playheadPct}%` }}
          />
        </div>

        <div className="flex items-center justify-between text-[11px] text-slate-500">
          <span>00:00.0</span>
          <span className="font-mono text-slate-300">Playhead: {formatTime(currentTime)}</span>
          <span>{formatTime(timeline.match_duration)}</span>
        </div>
      </div>

      {/* Selected Segment Editor + Segment List */}
      <div className="grid grid-cols-1 lg:grid-cols-5 gap-4">
        <div className="lg:col-span-3 rounded-xl bg-[#111622] border border-slate-800/80 p-4 space-y-3 max-h-[380px] overflow-y-auto">
          <div className="flex items-center justify-between">
            <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Detected Segments ({timeline.segments.length})
            </h4>
            {selectedIds.length >= 2 && (
              <button
                disabled={busy}
                onClick={() =>
                  runAction(
                    () => onMergeSegments(selectedIds).then(() => setSelectedIds([])),
                    "Merged selected segments."
                  )
                }
                className="px-2.5 py-1 rounded bg-sky-600 hover:bg-sky-500 text-xs font-medium text-white inline-flex items-center gap-1"
              >
                <GitMerge className="w-3.5 h-3.5" />
                Merge {selectedIds.length} Selected
              </button>
            )}
          </div>

          <div className="space-y-1.5">
            {timeline.segments.map((seg, i) => {
              const meta = STATE_META[seg.state];
              const isSel = selectedIds.includes(seg.id);
              const killCnt = seg.signals?.kill_count ?? 0;
              return (
                <div
                  key={seg.id}
                  onClick={(e) => selectSegment(seg, e.ctrlKey || e.shiftKey || e.metaKey)}
                  className={`cursor-pointer rounded-lg px-3 py-2 border flex items-center justify-between gap-2 text-xs transition-colors ${
                    isSel
                      ? "bg-slate-800/90 border-rose-500/50"
                      : "bg-slate-900/60 border-slate-800/70 hover:bg-slate-800/50"
                  }`}
                >
                  <div className="flex items-center gap-2.5 min-w-0">
                    <span className="text-slate-500 w-6">#{i + 1}</span>
                    <span className={`px-2 py-0.5 rounded border text-[11px] font-medium ${meta.badgeClass}`}>
                      {meta.short}
                    </span>
                    <span className="text-slate-200 font-mono">
                      {formatTime(seg.start_time)} – {formatTime(seg.end_time)}
                    </span>
                    <span className="text-slate-400">({seg.duration.toFixed(1)}s)</span>
                    {killCnt > 0 && (
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-rose-500/20 border border-rose-500/35 text-rose-300 font-semibold">
                        {killCnt} {killCnt === 1 ? "Kill" : "Kills"}
                      </span>
                    )}
                    {seg.is_manual && (
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-indigo-500/20 text-indigo-300">
                        Edited
                      </span>
                    )}
                  </div>
                  <div className="text-[11px] text-slate-400 shrink-0">
                    {(seg.confidence * 100).toFixed(0)}% conf
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Manual Correction Panel */}
        <div className="lg:col-span-2 rounded-xl bg-[#111622] border border-slate-800/80 p-4 space-y-4">
          <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Manual Timeline Correction
          </h4>
          {!primarySeg ? (
            <div className="text-xs text-slate-500 py-10 text-center border border-dashed border-slate-800 rounded-lg">
              Select a segment from the timeline or list to inspect signals, reclassify, adjust bounds, or split.
            </div>
          ) : (
            <div className="space-y-3.5 text-xs">
              <div className="flex items-center justify-between">
                <span className={`px-2.5 py-1 rounded border font-medium ${STATE_META[primarySeg.state].badgeClass}`}>
                  {STATE_META[primarySeg.state].label}
                </span>
                <span className="text-slate-400">
                  Confidence: <strong className="text-slate-200">{(primarySeg.confidence * 100).toFixed(0)}%</strong> ({primarySeg.confidence_band})
                </span>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <button
                  disabled={busy}
                  onClick={() =>
                    runAction(() => onUpdateSegment(primarySeg.id, { state: "ACTIVE_POV" }), "Marked as Active POV.")
                  }
                  className="px-2.5 py-2 rounded bg-emerald-600/20 hover:bg-emerald-600/35 border border-emerald-500/40 text-emerald-300 font-medium inline-flex items-center justify-center gap-1.5"
                >
                  <ShieldCheck className="w-3.5 h-3.5" /> Mark Active POV
                </button>
                <button
                  disabled={busy}
                  onClick={() =>
                    runAction(() => onUpdateSegment(primarySeg.id, { state: "SPECTATING" }), "Marked as Spectating.")
                  }
                  className="px-2.5 py-2 rounded bg-slate-700/40 hover:bg-slate-700/70 border border-slate-600/50 text-slate-200 font-medium inline-flex items-center justify-center gap-1.5"
                >
                  <EyeOff className="w-3.5 h-3.5" /> Mark Spectating
                </button>
              </div>

              <div>
                <label className="block text-[11px] text-slate-400 mb-1">Classification State</label>
                <select
                  disabled={busy}
                  value={primarySeg.state}
                  onChange={(e) =>
                    runAction(() => onUpdateSegment(primarySeg.id, { state: e.target.value as POVState }), "Updated segment state.")
                  }
                  className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-1.5 text-slate-100"
                >
                  <option value="ACTIVE_POV">Active POV</option>
                  <option value="SPECTATING">Spectating</option>
                  <option value="DEATH_STATE">Death State</option>
                  <option value="ROUND_TRANSITION">Round Transition</option>
                  <option value="UNCERTAIN">Uncertain (Manual Review)</option>
                </select>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-[11px] text-slate-400 mb-1">Start (sec)</label>
                  <div className="flex gap-1">
                    <input
                      type="number"
                      step="0.1"
                      value={editStart}
                      onChange={(e) => setEditStart(e.target.value)}
                      className="w-full rounded bg-slate-900 border border-slate-700 px-2 py-1 text-slate-100"
                    />
                    <button
                      type="button"
                      title="Set to video playhead"
                      onClick={() => setEditStart(currentTime.toFixed(2))}
                      className="px-2 rounded bg-slate-800 hover:bg-slate-700 text-slate-300"
                    >
                      <Clock className="w-3 h-3" />
                    </button>
                  </div>
                </div>
                <div>
                  <label className="block text-[11px] text-slate-400 mb-1">End (sec)</label>
                  <div className="flex gap-1">
                    <input
                      type="number"
                      step="0.1"
                      value={editEnd}
                      onChange={(e) => setEditEnd(e.target.value)}
                      className="w-full rounded bg-slate-900 border border-slate-700 px-2 py-1 text-slate-100"
                    />
                    <button
                      type="button"
                      title="Set to video playhead"
                      onClick={() => setEditEnd(currentTime.toFixed(2))}
                      className="px-2 rounded bg-slate-800 hover:bg-slate-700 text-slate-300"
                    >
                      <Clock className="w-3 h-3" />
                    </button>
                  </div>
                </div>
              </div>

              <div className="flex gap-2">
                <button
                  disabled={busy}
                  onClick={() =>
                    runAction(
                      () =>
                        onUpdateSegment(primarySeg.id, {
                          start_time: parseFloat(editStart),
                          end_time: parseFloat(editEnd),
                        }),
                      "Updated segment bounds."
                    )
                  }
                  className="flex-1 px-3 py-1.5 rounded bg-indigo-600 hover:bg-indigo-500 text-white font-medium inline-flex items-center justify-center gap-1"
                >
                  <Check className="w-3.5 h-3.5" /> Apply Bounds
                </button>
                <button
                  disabled={busy}
                  onClick={() => {
                    const splitAt =
                      currentTime > primarySeg.start_time + 0.25 &&
                      currentTime < primarySeg.end_time - 0.25
                        ? currentTime
                        : 0.5 * (primarySeg.start_time + primarySeg.end_time);
                    runAction(() => onSplitSegment(primarySeg.id, splitAt), `Split segment at ${formatTime(splitAt)}.`);
                  }}
                  className="px-3 py-1.5 rounded bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 font-medium inline-flex items-center gap-1"
                  title="Split segment at playhead (or midpoint if playhead is outside)"
                >
                  <Scissors className="w-3.5 h-3.5" /> Split
                </button>
              </div>

              {primarySeg.signals?.reasons && primarySeg.signals.reasons.length > 0 && (
                <div className="pt-2 border-t border-slate-800">
                  <div className="text-[11px] text-slate-400 mb-1.5">Detection Signals</div>
                  <div className="flex flex-wrap gap-1">
                    {primarySeg.signals.reasons.map((r) => (
                      <span
                        key={r}
                        className="px-1.5 py-0.5 rounded bg-slate-900 border border-slate-800 text-[10px] text-slate-300"
                      >
                        {r}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {primarySeg.state === "UNCERTAIN" && (
                <div className="rounded bg-yellow-500/10 border border-yellow-500/30 p-2 text-[11px] text-yellow-200 flex items-start gap-1.5">
                  <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                  Preserved for manual review. Preview this range and mark Active POV or Spectating.
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

const MetricTile: React.FC<{ label: string; value: string; accent?: string }> = ({
  label,
  value,
  accent = "text-white",
}) => (
  <div className="rounded-lg bg-[#111622] border border-slate-800/80 px-3.5 py-2.5">
    <div className="text-[11px] text-slate-400">{label}</div>
    <div className={`text-lg font-bold mt-0.5 ${accent}`}>{value}</div>
  </div>
);

const LegendDot: React.FC<{ color: string; label: string }> = ({ color, label }) => (
  <span className="inline-flex items-center gap-1.5 text-slate-300">
    <span className={`w-2.5 h-2.5 rounded-sm ${color}`} />
    {label}
  </span>
);
