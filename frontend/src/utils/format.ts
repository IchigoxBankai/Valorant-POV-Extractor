import type { POVState } from "../types";

export const VALORANT_AGENTS = [
  "",
  "Waylay",
  "Jett",
  "Reyna",
  "Raze",
  "Phoenix",
  "Yoru",
  "Neon",
  "Iso",
  "Sage",
  "Skye",
  "Sova",
  "Fade",
  "Gekko",
  "Breach",
  "KAY/O",
  "Omen",
  "Brimstone",
  "Viper",
  "Astra",
  "Clove",
  "Cypher",
  "Killjoy",
  "Chamber",
];

export const STATE_META: Record<
  POVState,
  { label: string; short: string; color: string; badgeClass: string; barClass: string }
> = {
  ACTIVE_POV: {
    label: "Active POV",
    short: "Active",
    color: "#10b981",
    badgeClass: "bg-emerald-500/15 text-emerald-300 border-emerald-500/35",
    barClass: "bg-emerald-500 hover:bg-emerald-400",
  },
  SPECTATING: {
    label: "Spectating",
    short: "Spectate",
    color: "#64748b",
    badgeClass: "bg-slate-500/20 text-slate-300 border-slate-500/35",
    barClass: "bg-slate-500 hover:bg-slate-400",
  },
  DEATH_STATE: {
    label: "Death State",
    short: "Death",
    color: "#f97316",
    badgeClass: "bg-orange-500/15 text-orange-300 border-orange-500/35",
    barClass: "bg-orange-500 hover:bg-orange-400",
  },
  ROUND_TRANSITION: {
    label: "Round Transition",
    short: "Transition",
    color: "#f97316",
    badgeClass: "bg-orange-500/15 text-orange-300 border-orange-500/35",
    barClass: "bg-orange-500/85 hover:bg-orange-400",
  },
  UNCERTAIN: {
    label: "Uncertain (Review)",
    short: "Uncertain",
    color: "#eab308",
    badgeClass: "bg-yellow-500/15 text-yellow-300 border-yellow-500/40",
    barClass: "bg-yellow-500 hover:bg-yellow-400",
  },
};

export function formatTime(seconds: number | undefined | null): string {
  if (seconds === undefined || seconds === null || Number.isNaN(seconds)) return "00:00.0";
  const s = Math.max(0, seconds);
  const mins = Math.floor(s / 60);
  const secs = Math.floor(s % 60);
  const tenths = Math.floor((s - Math.floor(s)) * 10);
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}.${tenths}`;
}

export function formatDurationCompact(seconds: number | undefined | null): string {
  if (!seconds || seconds <= 0) return "0.0s";
  if (seconds < 60) return `${seconds.toFixed(1)}s`;
  const m = Math.floor(seconds / 60);
  const rem = seconds % 60;
  return `${m}m ${rem.toFixed(0)}s`;
}

export function formatBytes(bytes: number | undefined | null): string {
  if (!bytes || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let idx = 0;
  let val = bytes;
  while (val >= 1024 && idx < units.length - 1) {
    val /= 1024;
    idx++;
  }
  return `${val.toFixed(idx === 0 ? 0 : 1)} ${units[idx]}`;
}
