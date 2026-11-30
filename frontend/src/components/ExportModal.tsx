import React, { useEffect, useState } from "react";
import { CheckCircle2, Download, FolderOpen, Loader2, X } from "lucide-react";
import { api } from "../api/client";
import type { ExportResult } from "../types";

interface ExportModalProps {
  matchId: string;
  selectedClipIds: string[];
  approvedCount: number;
  defaultProjectName?: string;
  onClose: () => void;
}

export const ExportModal: React.FC<ExportModalProps> = ({
  matchId,
  selectedClipIds,
  approvedCount,
  defaultProjectName,
  onClose,
}) => {
  const [scope, setScope] = useState<"approved" | "selected">(
    selectedClipIds.length > 0 ? "selected" : "approved"
  );
  const [outputFolder, setOutputFolder] = useState("");
  const [subfolder, setSubfolder] = useState(defaultProjectName || "Match_01");
  const [matchLabel, setMatchLabel] = useState("VALO_Match_01");
  const [reencode, setReencode] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ExportResult | null>(null);

  useEffect(() => {
    api.getSettings().then((s) => {
      setOutputFolder(s.default_export_folder);
    });
  }, []);

  const handleExport = async () => {
    setExporting(true);
    setError(null);
    try {
      const res = await api.exportClips({
        match_id: matchId,
        clip_ids: scope === "selected" ? selectedClipIds : undefined,
        approved_only: scope === "approved",
        output_folder: outputFolder || undefined,
        project_subfolder: subfolder || undefined,
        reencode_compatible: reencode,
        match_label: matchLabel || undefined,
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Export failed.");
    } finally {
      setExporting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="w-full max-w-xl rounded-xl bg-[#111622] border border-slate-700/80 shadow-2xl overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-800 flex items-center justify-between">
          <div>
            <h3 className="text-base font-semibold text-white">Export Clips for VALO Montage Studio</h3>
            <p className="text-xs text-slate-400">
              Exports clean gameplay clips and a JSON metadata manifest.
            </p>
          </div>
          <button onClick={onClose} className="text-slate-400 hover:text-white p-1">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-5 space-y-4 text-sm">
          {!result ? (
            <>
              <div>
                <label className="block text-xs font-medium text-slate-400 mb-1.5">Export Scope</label>
                <div className="grid grid-cols-2 gap-2">
                  <button
                    type="button"
                    onClick={() => setScope("approved")}
                    className={`px-3 py-2 rounded-lg border text-xs font-medium text-left ${
                      scope === "approved"
                        ? "bg-rose-500/15 border-rose-500/40 text-rose-200"
                        : "bg-slate-900 border-slate-800 text-slate-300"
                    }`}
                  >
                    All Approved Clips ({approvedCount})
                  </button>
                  <button
                    type="button"
                    disabled={selectedClipIds.length === 0}
                    onClick={() => setScope("selected")}
                    className={`px-3 py-2 rounded-lg border text-xs font-medium text-left disabled:opacity-40 ${
                      scope === "selected"
                        ? "bg-rose-500/15 border-rose-500/40 text-rose-200"
                        : "bg-slate-900 border-slate-800 text-slate-300"
                    }`}
                  >
                    Selected Clips ({selectedClipIds.length})
                  </button>
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-slate-400 mb-1">Output Folder</label>
                <input
                  type="text"
                  value={outputFolder}
                  onChange={(e) => setOutputFolder(e.target.value)}
                  className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-slate-100"
                  placeholder="Default export folder"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-slate-400 mb-1">Project Subfolder</label>
                  <input
                    type="text"
                    value={subfolder}
                    onChange={(e) => setSubfolder(e.target.value)}
                    className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-slate-100"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-slate-400 mb-1">Filename Prefix</label>
                  <input
                    type="text"
                    value={matchLabel}
                    onChange={(e) => setMatchLabel(e.target.value)}
                    className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-slate-100"
                  />
                  <div className="text-[10px] text-slate-500 mt-1">
                    e.g. {matchLabel || "VALO_Match_01"}_Clip_001.mp4
                  </div>
                </div>
              </div>

              <label className="flex items-start gap-2.5 rounded-lg bg-slate-900/70 border border-slate-800 p-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={reencode}
                  onChange={(e) => setReencode(e.target.checked)}
                  className="mt-0.5 rounded border-slate-600"
                />
                <div className="text-xs">
                  <div className="text-slate-200 font-medium">Compatible Re-encode Mode (H.264 + AAC)</div>
                  <div className="text-slate-400 mt-0.5">
                    Unchecked uses original quality copy for untrimmed clips. Enable if you need standardized AAC audio & H.264 keyframes.
                  </div>
                </div>
              </label>

              {error && (
                <div className="rounded-lg bg-rose-500/15 border border-rose-500/35 px-3 py-2 text-xs text-rose-300">
                  {error}
                </div>
              )}

              <div className="flex justify-end gap-2 pt-2">
                <button
                  onClick={onClose}
                  className="px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-200"
                >
                  Cancel
                </button>
                <button
                  disabled={exporting}
                  onClick={handleExport}
                  className="px-4 py-2 rounded-lg bg-rose-600 hover:bg-rose-500 text-xs font-semibold text-white inline-flex items-center gap-2 disabled:opacity-50"
                >
                  {exporting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Download className="w-4 h-4" />}
                  {exporting ? "Exporting..." : "Export Clips & Metadata"}
                </button>
              </div>
            </>
          ) : (
            <div className="space-y-4">
              <div className="rounded-lg bg-emerald-500/10 border border-emerald-500/30 p-3.5 flex items-start gap-3">
                <CheckCircle2 className="w-5 h-5 text-emerald-400 shrink-0 mt-0.5" />
                <div className="text-xs space-y-1">
                  <div className="text-emerald-200 font-semibold text-sm">
                    Exported {result.clip_count} clips successfully
                  </div>
                  <div className="text-slate-300 break-all">Folder: {result.output_dir}</div>
                  <div className="text-slate-400 break-all">Manifest: {result.manifest_path}</div>
                </div>
              </div>

              <div className="max-h-40 overflow-y-auto space-y-1.5">
                {result.clips.map((c) => (
                  <div
                    key={c.clip_id}
                    className="text-xs rounded bg-slate-900 border border-slate-800 px-3 py-1.5 flex items-center justify-between"
                  >
                    <span className="text-slate-200 font-mono">{c.clip_filename}</span>
                    <span className="text-slate-400">{c.final_clip_duration.toFixed(1)}s</span>
                  </div>
                ))}
              </div>

              <div className="flex justify-end gap-2">
                <button
                  onClick={() => api.openFolder(result.output_dir)}
                  className="px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-medium text-slate-100 inline-flex items-center gap-1.5"
                >
                  <FolderOpen className="w-4 h-4" /> Open Export Folder
                </button>
                <button
                  onClick={onClose}
                  className="px-4 py-2 rounded-lg bg-rose-600 hover:bg-rose-500 text-xs font-semibold text-white"
                >
                  Done
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
