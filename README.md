# Valorant POV Extractor

A local, desktop-friendly web application for **Valorant Mobile** gameplay analysis. Import full match recordings, automatically detect your active first-person POV (while excluding spectating, death screens, and round transitions), manually refine the timeline, trim/organize clips, and export clean gameplay clips with JSON metadata ready for **VALO Montage Studio**.

> **Scope note:** This application prepares clean gameplay clips only. It intentionally does **not** include montage generation, music synchronization, or cinematic montage rendering.

---

## Directory Structure

```
valo clip extractor/
├── frontend/                  # React + Vite + TypeScript + Tailwind CSS UI
├── backend/                   # FastAPI + OpenCV + PaddleOCR + FFmpeg backend
│   ├── api/                   # REST & WebSocket routers
│   ├── services/              # Video inspection, adaptive sampling, HUD/OCR/POV pipeline, extraction, export
│   ├── models/                # Pydantic schemas
│   ├── database/              # SQLite persistence & settings
│   ├── utils/                 # FFmpeg/FFprobe wrappers, confidence math, file helpers
│   └── tests/                 # Automated end-to-end tests
├── data/                      # Generated runtime data (kept separate from source code)
│   ├── imports/
│   ├── projects/
│   ├── clips/
│   ├── exports/
│   ├── thumbnails/
│   └── temp/
├── models/
│   └── hud_templates/         # Resolution-independent HUD region configs & optional custom templates
└── docs/
    └── TEST_PLAN.md           # Validation plan using real Valorant Mobile recordings
```

---

## Windows Setup Instructions

### 1. Prerequisites
- **Python 3.11+** (tested on Python 3.13.5)
- **Node.js 20+** and `npm`
- **FFmpeg & FFprobe** on system `PATH`

#### Installing FFmpeg on Windows
Option A (Winget):
```powershell
winget install Gyan.FFmpeg
```
Option B (Manual):
1. Download a full build from https://www.gyan.dev/ffmpeg/builds/
2. Extract to `C:\ffmpeg` and add `C:\ffmpeg\bin` to your Windows **PATH** environment variable.
3. Verify in a new terminal:
```powershell
ffmpeg -version
ffprobe -version
```

### 2. Backend Setup
```powershell
python -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

### 3. Frontend Setup
```powershell
cd frontend
npm install
cd ..
```

---

## Running the Application Locally (Windows)

Open two terminals in the project root:

**Terminal 1 — Start FastAPI Backend (`http://127.0.0.1:8000`)**
```powershell
backend\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```
*(Or run `.\start_backend.ps1`)*

**Terminal 2 — Start React Vite Frontend (`http://localhost:5173`)**
```powershell
cd frontend
npm run dev
```
*(Or run `.\start_frontend.ps1`)*

Open **http://localhost:5173** in your browser.

---

## Running Automated Tests

```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests -v
```

---

## Export Format for VALO Montage Studio

Exported clips are written to `<output_folder>/<project_subfolder>/`:
- `VALO_Match_01_Clip_001.mp4`
- `VALO_Match_01_Clip_002.mp4`
- `VALO_Match_01_metadata.json`

Each entry in the JSON manifest includes:
- `original_match_filename`
- `clip_filename`
- `original_match_start_time`
- `original_match_end_time`
- `final_clip_duration`
- `original_video_resolution`
- `original_fps`
- `detection_confidence`
- `approval_status`
