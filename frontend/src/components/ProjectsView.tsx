import React, { useEffect, useState } from "react";
import { ArrowRight, Film, FolderKanban, Trash2, Activity } from "lucide-react";
import { api } from "../api/client";
import type { ProjectSummary } from "../types";
import { formatDurationCompact } from "../utils/format";
import { useFeedback } from "./FeedbackUI";

interface ProjectsViewProps {
  onOpenMatchAnalysis: (matchId: string) => void;
  onOpenMatchClips: (matchId: string) => void;
}

export const ProjectsView: React.FC<ProjectsViewProps> = ({
  onOpenMatchAnalysis,
  onOpenMatchClips,
}) => {
  const { notify, confirmAction } = useFeedback();
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [loading, setLoading] = useState(true);

  const loadProjects = async () => {
    setLoading(true);
    try {
      const res = await api.listProjects();
      setProjects(res.projects);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadProjects();
  }, []);

  const handleDelete = async (proj: ProjectSummary) => {
    const ok = await confirmAction({
      title: `Delete "${proj.name}"?`,
      message:
        "This permanently removes the imported match copy, timeline segments, and extracted clips for this project.",
      confirmLabel: "Delete Project",
      danger: true,
    });
    if (!ok) return;
    await api.deleteProject(proj.id);
    notify(`Deleted project "${proj.name}".`, "success");
    await loadProjects();
  };

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-bold text-white">Saved Match Projects</h1>
        <p className="text-xs text-slate-400 mt-0.5">
          Resume previous analyses, inspect timelines, reopen clip-review sessions, or delete old projects.
        </p>
      </div>

      {loading ? (
        <div className="rounded-xl bg-[#111622] border border-slate-800 p-10 text-center text-xs text-slate-400">
          Loading projects...
        </div>
      ) : projects.length === 0 ? (
        <div className="rounded-xl bg-[#111622] border border-dashed border-slate-800 p-12 text-center text-xs text-slate-500">
          <FolderKanban className="w-8 h-8 mx-auto mb-2 text-slate-600" />
          No saved match projects found. Start a new analysis to create one.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {projects.map((p) => (
            <div
              key={p.id}
              className="rounded-xl bg-[#111622] border border-slate-800/80 p-4 flex flex-col justify-between gap-4"
            >
              <div className="space-y-2">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="text-base font-semibold text-white">{p.name}</h3>
                    <div className="text-xs text-slate-400 truncate">{p.filename || "No video"}</div>
                  </div>
                  <span className="px-2 py-0.5 rounded bg-slate-800 border border-slate-700 text-[10px] uppercase font-medium text-slate-200">
                    {p.status}
                  </span>
                </div>

                <div className="grid grid-cols-4 gap-2 text-xs pt-1">
                  <div className="rounded bg-slate-900/80 px-2.5 py-1.5">
                    <div className="text-[10px] text-slate-500">Resolution</div>
                    <div className="text-slate-200 font-medium">
                      {p.width && p.height ? `${p.width}×${p.height}` : "—"}
                    </div>
                  </div>
                  <div className="rounded bg-slate-900/80 px-2.5 py-1.5">
                    <div className="text-[10px] text-slate-500">Duration</div>
                    <div className="text-slate-200 font-medium">
                      {formatDurationCompact(p.duration)}
                    </div>
                  </div>
                  <div className="rounded bg-slate-900/80 px-2.5 py-1.5">
                    <div className="text-[10px] text-slate-500">Clips</div>
                    <div className="text-slate-200 font-medium">{p.clip_count}</div>
                  </div>
                  <div className="rounded bg-slate-900/80 px-2.5 py-1.5">
                    <div className="text-[10px] text-slate-500">Approved</div>
                    <div className="text-emerald-400 font-medium">{p.approved_count ?? 0}</div>
                  </div>
                </div>
              </div>

              <div className="flex items-center justify-between gap-2 pt-2 border-t border-slate-800/80 text-xs">
                <button
                  onClick={() => handleDelete(p)}
                  className="px-2.5 py-1.5 rounded-lg bg-rose-500/10 hover:bg-rose-500/20 text-rose-300 inline-flex items-center gap-1"
                >
                  <Trash2 className="w-3.5 h-3.5" /> Delete
                </button>
                {p.match_id && (
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => onOpenMatchAnalysis(p.match_id!)}
                      className="px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 font-medium inline-flex items-center gap-1.5"
                    >
                      <Activity className="w-3.5 h-3.5" /> Open Analysis
                    </button>
                    <button
                      onClick={() => onOpenMatchClips(p.match_id!)}
                      className="px-3 py-1.5 rounded-lg bg-rose-600 hover:bg-rose-500 text-white font-medium inline-flex items-center gap-1.5"
                    >
                      <Film className="w-3.5 h-3.5" /> Review Clips <ArrowRight className="w-3 h-3" />
                    </button>
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
