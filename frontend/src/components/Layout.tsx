import React from "react";
import {
  Film,
  FolderKanban,
  LayoutDashboard,
  PlusCircle,
  Settings,
} from "lucide-react";
import type { NavSection } from "../types";
import { BrandLogo } from "./BrandLogo";

interface LayoutProps {
  activeNav: NavSection;
  onNavigate: (nav: NavSection) => void;
  activeMatchLabel?: string | null;
  children: React.ReactNode;
}

const NAV_ITEMS: Array<{ id: NavSection; label: string; icon: React.FC<{ className?: string }> }> = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "analysis", label: "New Analysis", icon: PlusCircle },
  { id: "clips", label: "Clip Library", icon: Film },
  { id: "projects", label: "Projects", icon: FolderKanban },
  { id: "settings", label: "Settings", icon: Settings },
];

export const Layout: React.FC<LayoutProps> = ({
  activeNav,
  onNavigate,
  activeMatchLabel,
  children,
}) => {
  return (
    <div className="min-h-screen flex bg-[#0a0d14] text-slate-100">
      {/* Sidebar */}
      <aside className="w-64 shrink-0 border-r border-slate-800/80 bg-[#0c101a] flex flex-col">
        <div className="px-5 py-5 border-b border-slate-800/80 flex items-center gap-3">
          <BrandLogo size={38} className="shrink-0 drop-shadow-[0_0_12px_rgba(255,70,85,0.35)]" />
          <div>
            <div className="text-sm font-extrabold tracking-wider text-white uppercase">
              Valorant <span className="text-[#ff4655]">POV</span>
            </div>
            <div className="text-[11px] text-slate-400 font-medium tracking-wide">
              Clip Extractor Studio
            </div>
          </div>
        </div>

        <nav className="flex-1 p-3 space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const isActive = activeNav === item.id;
            return (
              <button
                key={item.id}
                onClick={() => onNavigate(item.id)}
                className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-lg text-sm font-medium transition-all ${
                  isActive
                    ? "bg-gradient-to-r from-[#ff4655]/20 to-rose-500/5 text-rose-200 border border-[#ff4655]/40 shadow-sm"
                    : "text-slate-400 hover:text-slate-100 hover:bg-slate-800/60 border border-transparent"
                }`}
              >
                <Icon className={`w-4 h-4 shrink-0 ${isActive ? "text-[#ff4655]" : ""}`} />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="p-4 border-t border-slate-800/80 space-y-2.5">
          {activeMatchLabel && (
            <div className="rounded-lg bg-slate-900/90 border border-slate-800 p-2.5">
              <div className="text-[10px] uppercase tracking-wider text-[#ff4655] font-semibold">
                Active Match Session
              </div>
              <div className="text-xs text-slate-200 font-medium truncate mt-0.5" title={activeMatchLabel}>
                {activeMatchLabel}
              </div>
            </div>
          )}
          <div className="text-[11px] text-slate-500 leading-relaxed">
            Prepares clean gameplay clips for{" "}
            <span className="text-slate-300 font-medium">VALO Montage Studio</span>.
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 min-w-0 overflow-y-auto bg-[radial-gradient(ellipse_at_top_right,_rgba(255,70,85,0.06),transparent_45%)]">
        <div className="max-w-7xl mx-auto px-6 py-6">{children}</div>
      </main>
    </div>
  );
};
