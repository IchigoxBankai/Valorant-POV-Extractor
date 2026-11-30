# Valorant POV Extractor — Test & Validation Plan

## 1. Objective
Validate **Valorant POV Extractor** on real Valorant Mobile match recordings across multiple device resolutions, aspect ratios, and frame rates, prioritizing **minimal missed active gameplay** while excluding spectating, death screens, and round transitions.

---

## 2. Test Matrix (Resolutions & Frame Rates)

| Test Case | Device / Aspect Ratio | Resolution | FPS | Audio | Notes |
|---|---|---|---|---|---|
| TC-01 | Android Flagship (16:9) | 1920×1080 | 60 fps | AAC 48kHz | Baseline standard recording |
| TC-02 | Android Wide (20:9) | 2400×1080 | 60 fps | AAC 48kHz | Wide mobile HUD margin test |
| TC-03 | Mid-range Phone | 1280×720 | 30 fps | AAC 44.1kHz | Lower resolution & 30 fps test |
| TC-04 | iOS / High-FPS (MKV/MOV) | 2532×1170 | 120 fps | AAC 48kHz | `.mov` / `.mkv` container & 120 fps preservation |
| TC-05 | Corrupted / Empty / Unsupported | N/A | N/A | N/A | Graceful error message, no server crash |

---

## 3. Core Metrics & Ground-Truth Comparison

For each real Valorant Mobile recording:
1. Manually label ground-truth intervals (`[start, end, state]`) in a reference JSON/CSV sheet (`ACTIVE_POV`, `SPECTATING`, `DEATH_STATE`, `ROUND_TRANSITION`).
2. Run POV analysis with:
   - Baseline (no reference screenshots, `normal` sensitivity)
   - High sensitivity + Reference screenshots captured from the match (`Set Active Ref` / `Set Spec Ref`)
   - With and without `in_game_username` configured.
3. Inspect `GET /api/matches/{match_id}/samples` and `GET /api/matches/{match_id}/segments` and compute:

- **Active POV Detection Accuracy (Frame/Second Recall & Precision)**:
  $$\text{Active Recall} = \frac{\text{Correctly Classified Active Seconds}}{\text{Total Ground-Truth Active Seconds}}$$
  Target: **>= 95%** (prioritize minimizing missed active gameplay).
- **Spectator Footage Incorrectly Included (False Positive Rate)**:
  $$\text{Spectator Leakage} = \frac{\text{Spectator Seconds Marked Active}}{\text{Total Ground-Truth Spectator Seconds}}$$
  Target: **<= 5%**.
- **Active Gameplay Incorrectly Excluded**:
  $$\text{Missed Active} = \frac{\text{Active Seconds Marked Spectator/Transition/Death}}{\text{Total Ground-Truth Active Seconds}}$$
  Target: **<= 3%** (ambiguous frames should map to `UNCERTAIN` for manual review instead of being silently discarded).
- **Segment Boundary Accuracy**:
  Mean absolute boundary offset (`|predicted_start - truth_start|` and `|predicted_end - truth_end|`) around state changes and pre-death gunfights.
  Target: **<= 0.5s** with adaptive dense sampling.
- **Extraction Timing Accuracy**:
  Verify extracted clip durations with `ffprobe` match `(match_end_time - match_start_time)` within **<= 0.15s**.
- **Audio, Resolution, and FPS Preservation**:
  Run `ffprobe` on every extracted & exported clip and assert:
  - `width`, `height`, and `sample_aspect_ratio` equal the original recording.
  - `r_frame_rate` / `avg_frame_rate` matches the original FPS.
  - Audio stream exists whenever `has_audio == true` on the original recording.
  - Original match file SHA-256 / modification timestamp remains completely unchanged.

---

## 4. Reference Screenshot Workflow Validation
1. Scrub the original match preview to a clear Active POV combat frame and click **Set Active Ref @ Playhead**.
2. Scrub to a Spectating teammate frame and click **Set Spec Ref @ Playhead** (or upload screenshots via the configuration panel).
3. Re-run analysis and compare segment confidence scores and `reasons` (`matches_active_reference`, `matches_spectator_reference`) against the baseline run.

---

## 5. Automated End-to-End Verification
Run the automated test suite (`backend/.venv/Scripts/python.exe -m pytest backend/tests -v`) to verify:
- Synthetic multi-state video generation (`1280x720 @ 30fps` with audio)
- Chunked import & FFprobe inspection
- Background POV analysis job + cancellation/resume + timeline building
- Segment edit, split, and merge operations
- FFmpeg clip extraction preserving exact resolution, FPS, and audio
- Clip trim, rename, approve, soft-delete, and restore
- Export packaging (`VALO_Match_01_Clip_001.mp4` + JSON metadata manifest for VALO Montage Studio)
