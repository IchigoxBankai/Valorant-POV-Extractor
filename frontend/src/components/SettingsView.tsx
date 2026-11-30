import React, { useEffect, useState } from "react";
import { CheckCircle2, Cpu, HardDrive, Save, Trash2 } from "lucide-react";
import { api } from "../api/client";
import type { AppSettings, SystemCapabilities } from "../types";
import { formatBytes } from "../utils/format";

export const SettingsView: React.FC = () => {
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [caps, setCaps] = useState<SystemCapabilities | null>(null);
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);
  const [tempMsg, setTempMsg] = useState<string | null>(null);

  const loadAll = async () => {
    const [s, c] = await Promise.all([api.getSettings(), api.getCapabilities()]);
    setSettings(s);
    setCaps(c);
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleSave = async () => {
    if (!settings) return;
    setSaving(true);
    try {
      const updated = await api.updateSettings({
        default_export_folder: settings.default_export_folder,
        default_padding_before: parseFloat(settings.default_padding_before) || 1.0,
        default_padding_after: parseFloat(settings.default_padding_after) || 1.0,
        analysis_sensitivity: settings.analysis_sensitivity,
        hw_acceleration: settings.hw_acceleration,
        min_active_duration: parseFloat(settings.min_active_duration) || 1.5,
        gap_merge_threshold: parseFloat(settings.gap_merge_threshold) || 1.2,
      });
      setSettings(updated);
      setSavedMsg("Settings saved.");
      window.setTimeout(() => setSavedMsg(null), 2500);
    } finally {
      setSaving(false);
    }
  };

  const handleClearTemp = async () => {
    const res = await api.cleanupTemp();
    setTempMsg(`Cleared ${res.removed_entries} temp entries (${formatBytes(res.freed_bytes)} freed).`);
    const c = await api.getCapabilities();
    setCaps(c);
  };

  if (!settings) {
    return <div className="text-xs text-slate-400 py-8">Loading settings...</div>;
  }

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-xl font-bold text-white">Settings & Diagnostics</h1>
        <p className="text-xs text-slate-400 mt-0.5">
          Configure default export paths, boundary padding, sensitivity, hardware acceleration, and temporary storage.
        </p>
      </div>

      <div className="rounded-xl bg-[#111622] border border-slate-800/80 p-5 space-y-4 text-xs">
        <h2 className="text-sm font-semibold text-white">Pipeline & Export Preferences</h2>

        <div>
          <label className="block text-slate-400 mb-1">Default Export Folder</label>
          <input
            type="text"
            value={settings.default_export_folder}
            onChange={(e) => setSettings({ ...settings, default_export_folder: e.target.value })}
            className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-slate-100"
          />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <div>
            <label className="block text-slate-400 mb-1">Default Padding Before (s)</label>
            <input
              type="number"
              step="0.1"
              value={settings.default_padding_before}
              onChange={(e) => setSettings({ ...settings, default_padding_before: e.target.value })}
              className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-slate-100"
            />
          </div>
          <div>
            <label className="block text-slate-400 mb-1">Default Padding After (s)</label>
            <input
              type="number"
              step="0.1"
              value={settings.default_padding_after}
              onChange={(e) => setSettings({ ...settings, default_padding_after: e.target.value })}
              className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-slate-100"
            />
          </div>
          <div>
            <label className="block text-slate-400 mb-1">Min Active Duration (s)</label>
            <input
              type="number"
              step="0.1"
              value={settings.min_active_duration}
              onChange={(e) => setSettings({ ...settings, min_active_duration: e.target.value })}
              className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-slate-100"
            />
          </div>
          <div>
            <label className="block text-slate-400 mb-1">Gap Merge Threshold (s)</label>
            <input
              type="number"
              step="0.1"
              value={settings.gap_merge_threshold}
              onChange={(e) => setSettings({ ...settings, gap_merge_threshold: e.target.value })}
              className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-slate-100"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="block text-slate-400 mb-1">Default Analysis Sensitivity</label>
            <select
              value={settings.analysis_sensitivity}
              onChange={(e) =>
                setSettings({
                  ...settings,
                  analysis_sensitivity: e.target.value as "normal" | "high",
                })
              }
              className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-slate-100"
            >
              <option value="normal">Normal (balanced sampling)</option>
              <option value="high">High (2× dense sampling)</option>
            </select>
          </div>
          <div>
            <label className="block text-slate-400 mb-1">Hardware Acceleration Preference</label>
            <select
              value={settings.hw_acceleration}
              onChange={(e) =>
                setSettings({
                  ...settings,
                  hw_acceleration: e.target.value as AppSettings["hw_acceleration"],
                })
              }
              className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-slate-100"
            >
              <option value="auto">Auto-detect (NVENC / AMF / QSV → CPU fallback)</option>
              <option value="nvenc">NVIDIA NVENC (h264_nvenc)</option>
              <option value="amf">AMD AMF (h264_amf)</option>
              <option value="qsv">Intel Quick Sync (h264_qsv)</option>
              <option value="cpu">CPU Only (libx264)</option>
            </select>
          </div>
        </div>

        <div className="flex items-center gap-3 pt-1">
          <button
            disabled={saving}
            onClick={handleSave}
            className="px-4 py-2 rounded-lg bg-rose-600 hover:bg-rose-500 text-white font-semibold inline-flex items-center gap-1.5"
          >
            <Save className="w-3.5 h-3.5" /> {saving ? "Saving..." : "Save Settings"}
          </button>
          {savedMsg && (
            <span className="text-emerald-400 inline-flex items-center gap-1">
              <CheckCircle2 className="w-3.5 h-3.5" /> {savedMsg}
            </span>
          )}
        </div>
      </div>

      {/* System Capabilities & Storage */}
      {caps && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
          <div className="rounded-xl bg-[#111622] border border-slate-800/80 p-5 space-y-2.5">
            <h3 className="text-sm font-semibold text-white flex items-center gap-2">
              <Cpu className="w-4 h-4 text-sky-400" /> Detection & Encoder Capabilities
            </h3>
            <div className="flex justify-between py-1 border-b border-slate-800/70">
              <span className="text-slate-400">FFmpeg Available</span>
              <span className={caps.ffmpeg_available ? "text-emerald-400 font-medium" : "text-rose-400"}>
                {caps.ffmpeg_available ? "Yes" : "Missing"}
              </span>
            </div>
            <div className="flex justify-between py-1 border-b border-slate-800/70">
              <span className="text-slate-400">Verified H.264 Encoder</span>
              <span className="text-slate-200 font-mono">{caps.detected_hw_encoder}</span>
            </div>
            <div className="flex justify-between py-1 border-b border-slate-800/70">
              <span className="text-slate-400">PaddleOCR Engine</span>
              <span className="text-slate-200">{caps.paddle_ocr_status}</span>
            </div>
            <div className="flex justify-between py-1 border-b border-slate-800/70">
              <span className="text-slate-400">Configured HUD Regions</span>
              <span className="text-slate-200">{caps.hud_regions_count} regions</span>
            </div>
            <div className="flex justify-between py-1">
              <span className="text-slate-400">Custom YOLO HUD Model</span>
              <span className={caps.yolo_detector.available ? "text-emerald-400" : "text-amber-300"}>
                {caps.yolo_detector.status}
              </span>
            </div>
          </div>

          <div className="rounded-xl bg-[#111622] border border-slate-800/80 p-5 space-y-3">
            <h3 className="text-sm font-semibold text-white flex items-center gap-2">
              <HardDrive className="w-4 h-4 text-amber-400" /> Temporary & Media Storage
            </h3>
            <div className="space-y-1.5">
              <div className="flex justify-between">
                <span className="text-slate-400">Imported Recordings</span>
                <span className="text-slate-200">{formatBytes(caps.storage.imports_bytes)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Extracted Clips</span>
                <span className="text-slate-200">{formatBytes(caps.storage.clips_bytes)}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-400">Temp Files</span>
                <span className="text-slate-200">{formatBytes(caps.storage.temp_bytes)}</span>
              </div>
            </div>

            <button
              onClick={handleClearTemp}
              className="px-3.5 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 font-medium inline-flex items-center gap-1.5"
            >
              <Trash2 className="w-3.5 h-3.5" /> Clean Temporary Files
            </button>
            {tempMsg && <div className="text-emerald-400">{tempMsg}</div>}
          </div>
        </div>
      )}
    </div>
  );
};
