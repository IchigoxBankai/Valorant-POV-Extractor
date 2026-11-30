import React, { useEffect, useState } from "react";
import {
  CheckCircle2,
  Clock,
  Film,
  FolderOpen,
  FolderKanban,
  PlusCircle,
  ArrowRight,
  AlertCircle,
  Crosshair,
  Sparkles,
} from "lucide-react";
import { api } from "../api/client";
import type { DashboardStats } from "../types";
import { formatDurationCompact } from "../utils/format";
import { BrandLogo } from "./BrandLogo";
import { useFeedback } from "./FeedbackUI";

interface DashboardViewProps {
  onNewAnalysis: () => void;
  onOpenMatchAnalysis: (matchId: string) => void;
  onOpenMatchClips: (matchId: string) => void;
}

export const DashboardView: React.FC<DashboardViewProps> = ({
  onNewAnalysis,
  onOpenMatchAnalysis,
  onOpenMatchClips,
}) => {
  const { notify } = useFeedback();
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;
    api
      .getDashboardStats()
      .then((data) => {
        if (mounted) setStats(data);
      })
      .catch((err) => {
        if (mounted) setError(err instanceof Error ? err.message : "Failed to load dashboard.");
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, []);

  const handleOpenFolder = async (folderPath: string) => {
    try {
      await api.openFolder(folderPath);
    } catch (err) {
      notify(err instanceof Error ? err.message : "Could not open folder.", "error");
    }
  };

  return (
    <div className="space-y-6">
      {/* Valorant Tactical Hero Banner */}
      <div className="relative rounded-2xl overflow-hidden border border-slate-800/90 bg-[#0d121d] shadow-2xl">
        {/* Background Artwork */}
        <div
          className="absolute inset-0 bg-cover bg-center opacity-55"
          style={{ backgroundImage: "url('/hero-bg.jpg')" }}
        />
        {/* Readability Scrim + Crimson Tactical Gradient */}
        <div className="absolute inset-0 bg-gradient-to-r from-[#090c13]/95 via-[#0c111d]/85 to-[#1a0d16]/60" />
        {/* Subtle Tactical Grid Overlay */}
        <div
          className="absolute inset-0 opacity-15 pointer-events-none"
          style={{
            backgroundImage:
              "linear-gradient(to right, rgba(255,255,255,0.08) 1px, transparent 1px), linear-gradient(to bottom, rgba(255,255,255,0.08) 1px, transparent 1px)",
            backgroundSize: "36px 36px",
          }}
        />
        {/* Tactical Corner Brackets */}
        <div className="absolute top-3 left-3 w-4 h-4 border-t-2 border-l-2 border-[#ff4655]/70 pointer-events-none" />
        <div className="absolute top-3 right-3 w-4 h-4 border-t-2 border-r-2 border-[#ff4655]/70 pointer-events-none" />
        <div className="absolute bottom-3 left-3 w-4 h-4 border-b-2 border-l-2 border-sky-400/50 pointer-events-none" />
        <div className="absolute bottom-3 right-3 w-4 h-4 border-b-2 border-r-2 border-sky-400/50 pointer-events-none" />

        <div className="relative z-10 p-7 md:p-8 flex flex-col md:flex-row md:items-center md:justify-between gap-6">
          <div className="space-y-3 max-w-2xl">
            <div className="flex flex-wrap items-center gap-2.5">
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded bg-[#ff4655]/20 border border-[#ff4655]/45 text-[#ff8b95] text-[11px] font-semibold uppercase tracking-wider">
                <Crosshair className="w-3 h-3" />
                Valorant Mobile POV AI
              </span>
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded bg-sky-500/10 border border-sky-400/30 text-sky-300 text-[11px] font-medium">
                <Sparkles className="w-3 h-3" />
                Kill-Event & Spectator Filter
              </span>
            </div>

            <div className="flex items-center gap-3.5">
              <BrandLogo size={52} className="shrink-0 drop-shadow-[0_0_18px_rgba(255,70,85,0.45)]" />
              <div>
                <h1 className="text-2xl md:text-3xl font-extrabold text-white tracking-tight uppercase">
                  Valorant <span className="text-[#ff4655]">POV</span> Extractor
                </h1>
                <p className="text-xs md:text-sm text-slate-300/90 mt-1 leading-relaxed">
                  Import full match recordings, isolate your active first-person kills, cut out spectating & transitions, trim cleanly, and export for{" "}
                  <span className="text-white font-semibold">VALO Montage Studio</span>.
                </p>
              </div>
            </div>
          </div>

          <div className="flex flex-col sm:flex-row md:flex-col items-stretch sm:items-center md:items-end gap-2.5 shrink-0">
            <button
              onClick={onNewAnalysis}
              className="group relative inline-flex items-center justify-center gap-2.5 px-6 py-3.5 rounded-lg bg-[#ff4655] hover:bg-[#ff5a67] text-white text-sm font-bold uppercase tracking-wider shadow-[0_0_24px_rgba(255,70,85,0.45)] transition-all hover:scale-[1.02]"
            >
              <PlusCircle className="w-4 h-4" />
              New Analysis
            </button>
            <div className="text-[11px] text-slate-400 font-mono text-center md:text-right">
              MP4 • MOV • MKV • HEVC • H.264
            </div>
          </div>
        </div>
      </div>

      {error && (
        <div className="rounded-lg bg-rose-500/10 border border-rose-500/30 px-4 py-3 text-sm text-rose-300 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          {error}
        </div>
      )}

      {/* Key Metrics */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          label="Matches Analyzed"
          sub="Full recordings processed"
          value={loading ? "—" : String(stats?.total_matches_analyzed ?? 0)}
          accentBorder="border-l-sky-400"
          icon={<Clock className="w-5 h-5 text-sky-400" />}
        />
        <StatCard
          label="Clips Extracted"
          sub="Clean POV highlights"
          value={loading ? "—" : String(stats?.total_clips_extracted ?? 0)}
          accentBorder="border-l-emerald-400"
          icon={<Film className="w-5 h-5 text-emerald-400" />}
        />
        <StatCard
          label="Approved Clips"
          sub="Ready for Montage Studio"
          value={loading ? "—" : String(stats?.total_clips_approved ?? 0)}
          accentBorder="border-l-[#ff4655]"
          icon={<CheckCircle2 className="w-5 h-5 text-[#ff4655]" />}
        />
        <StatCard
          label="Saved Projects"
          sub="Resumable match sessions"
          value={loading ? "—" : String(stats?.total_projects ?? 0)}
          accentBorder="border-l-amber-400"
          icon={<FolderKanban className="w-5 h-5 text-amber-400" />}
        />
      </div>

      {/* Recent Projects & Recently Exported */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-xl bg-[#111622]/95 border border-slate-800/80 p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-bold uppercase tracking-wider text-slate-200">
              Recent Projects
            </h2>
            <button
              onClick={onNewAnalysis}
              className="text-xs text-[#ff6b77] hover:text-[#ff8b95] font-semibold"
            >
              + Import Match
            </button>
          </div>
          {loading ? (
            <div className="text-sm text-slate-500 py-8 text-center">Loading projects...</div>
          ) : !stats?.recent_projects.length ? (
            <div className="text-sm text-slate-500 py-8 text-center border border-dashed border-slate-800 rounded-lg">
              No projects yet. Click <span className="text-slate-300">New Analysis</span> to import your first Valorant Mobile match.
            </div>
          ) : (
            <div className="space-y-2.5">
              {stats.recent_projects.map((p) => (
                <div
                  key={p.id}
                  className="rounded-lg bg-slate-900/75 hover:bg-slate-900 border border-slate-800/80 hover:border-slate-700 px-4 py-3 flex items-center justify-between gap-3 transition-colors"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-semibold text-slate-100 truncate">
                        {p.name}
                      </span>
                      {p.agent && (
                        <span className="px-1.5 py-0.5 rounded bg-indigo-500/15 border border-indigo-500/30 text-[10px] text-indigo-300 font-medium">
                          {p.agent}
                        </span>
                      )}
                    </div>
                    <div className="text-xs text-slate-400 flex flex-wrap items-center gap-2 mt-1">
                      <span>{p.width && p.height ? `${p.width}×${p.height}` : "—"}</span>
                      <span>•</span>
                      <span>{formatDurationCompact(p.duration)}</span>
                      <span>•</span>
                      <span>{p.clip_count} clips</span>
                      <StatusPill status={p.status} />
                    </div>
                  </div>
                  {p.match_id && (
                    <div className="flex items-center gap-2 shrink-0">
                      <button
                        onClick={() => onOpenMatchAnalysis(p.match_id!)}
                        className="px-2.5 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 font-medium"
                      >
                        Timeline
                      </button>
                      {p.clip_count > 0 && (
                        <button
                          onClick={() => onOpenMatchClips(p.match_id!)}
                          className="px-2.5 py-1.5 rounded bg-[#ff4655]/15 hover:bg-[#ff4655]/25 border border-[#ff4655]/35 text-xs text-rose-200 font-medium inline-flex items-center gap-1"
                        >
                          Clips <ArrowRight className="w-3 h-3" />
                        </button>
                      )}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-xl bg-[#111622]/95 border border-slate-800/80 p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-sm font-bold uppercase tracking-wider text-slate-200">
              Recently Exported Clips
            </h2>
          </div>
          {loading ? (
            <div className="text-sm text-slate-500 py-8 text-center">Loading exports...</div>
          ) : !stats?.recent_exports.length ? (
            <div className="text-sm text-slate-500 py-8 text-center border border-dashed border-slate-800 rounded-lg">
              No exported clips yet. Approve clips in Clip Library and export them for VALO Montage Studio.
            </div>
          ) : (
            <div className="space-y-3">
              {stats.recent_exports.map((exp) => (
                <div
                  key={exp.id}
                  className="rounded-lg bg-slate-900/75 border border-slate-800/80 p-3.5 space-y-2"
                >
                  <div className="flex items-center justify-between gap-3">
                    <div className="min-w-0">
                      <div className="text-sm font-semibold text-slate-100">
                        {exp.clip_count} clips exported
                      </div>
                      <div className="text-xs text-slate-400 truncate" title={exp.output_dir}>
                        {exp.output_dir}
                      </div>
                    </div>
                    <button
                      onClick={() => handleOpenFolder(exp.output_dir)}
                      className="px-2.5 py-1.5 rounded bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 inline-flex items-center gap-1.5 shrink-0"
                    >
                      <FolderOpen className="w-3.5 h-3.5" /> Open
                    </button>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {exp.clips.map((c) => (
                      <span
                        key={c.clip_id}
                        className="text-[11px] px-2 py-0.5 rounded bg-slate-800/90 text-slate-300 border border-slate-700/70 font-mono"
                      >
                        {c.clip_filename}
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

const StatCard: React.FC<{
  label: string;
  sub: string;
  value: string;
  accentBorder: string;
  icon: React.ReactNode;
}> = ({ label, sub, value, accentBorder, icon }) => (
  <div
    className={`rounded-xl bg-[#111622]/95 border border-slate-800/80 border-l-4 ${accentBorder} p-4 flex items-center justify-between hover:border-slate-700 transition-colors`}
  >
    <div>
      <div className="text-xs font-semibold uppercase tracking-wide text-slate-400">{label}</div>
      <div className="text-2xl font-extrabold text-white mt-1">{value}</div>
      <div className="text-[11px] text-slate-500 mt-0.5">{sub}</div>
    </div>
    <div className="w-11 h-11 rounded-xl bg-slate-900/90 border border-slate-800 flex items-center justify-center">
      {icon}
    </div>
  </div>
);

const StatusPill: React.FC<{ status: string }> = ({ status }) => {
  const s = status.toLowerCase();
  const cls =
    s === "exported"
      ? "bg-emerald-500/15 text-emerald-300 border-emerald-500/30"
      : s === "extracted"
      ? "bg-sky-500/15 text-sky-300 border-sky-500/30"
      : s === "analyzed"
      ? "bg-amber-500/15 text-amber-300 border-amber-500/30"
      : "bg-slate-800 text-slate-300 border-slate-700";
  return (
    <span className={`px-1.5 py-0.5 rounded border text-[10px] uppercase font-semibold ${cls}`}>
      {status}
    </span>
  );
};
