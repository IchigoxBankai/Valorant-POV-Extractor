from __future__ import annotations

from backend.services.clip_extractor import compute_kill_extraction_ranges, compute_padded_extraction_ranges
from backend.services.timeline_builder import build_timeline_segments


def _make_sample(ts: float, state: str, conf: float = 0.85):
    scores = {
        "ACTIVE_POV": 0.05,
        "SPECTATING": 0.05,
        "DEATH_STATE": 0.02,
        "ROUND_TRANSITION": 0.02,
        "UNCERTAIN": 0.02,
    }
    scores[state] = conf
    total = sum(scores.values())
    norm = {k: v / total for k, v in scores.items()}
    return {
        "timestamp": ts,
        "state": state,
        "confidence": conf,
        "scores": norm,
        "reasons": [f"test_{state.lower()}"],
    }


def test_single_frame_glitch_is_smoothed():
    samples = [
        _make_sample(0.0, "ACTIVE_POV"),
        _make_sample(1.0, "ACTIVE_POV"),
        _make_sample(2.0, "SPECTATING", 0.55),  # isolated noisy frame
        _make_sample(3.0, "ACTIVE_POV"),
        _make_sample(4.0, "ACTIVE_POV"),
    ]
    segs = build_timeline_segments(samples, match_duration=5.0, min_active_duration=1.0, gap_merge_threshold=1.2)
    assert len(segs) == 1
    assert segs[0]["state"] == "ACTIVE_POV"


def test_genuine_spectating_is_not_merged_with_active():
    samples = [
        _make_sample(0.0, "ACTIVE_POV"),
        _make_sample(1.0, "ACTIVE_POV"),
        _make_sample(2.0, "ACTIVE_POV"),
        _make_sample(3.0, "SPECTATING", 0.92),
        _make_sample(4.0, "SPECTATING", 0.92),
        _make_sample(5.0, "SPECTATING", 0.92),
        _make_sample(6.0, "ACTIVE_POV"),
        _make_sample(7.0, "ACTIVE_POV"),
        _make_sample(8.0, "ACTIVE_POV"),
    ]
    segs = build_timeline_segments(samples, match_duration=9.0, min_active_duration=1.0, gap_merge_threshold=1.5)
    states = [s["state"] for s in segs]
    assert "SPECTATING" in states
    assert states.count("ACTIVE_POV") == 2


def test_padding_does_not_bleed_into_spectating():
    segs = [
        {"id": "s1", "start_time": 0.0, "end_time": 4.0, "state": "ACTIVE_POV", "confidence": 0.9},
        {"id": "s2", "start_time": 4.0, "end_time": 8.0, "state": "SPECTATING", "confidence": 0.9},
        {"id": "s3", "start_time": 8.0, "end_time": 10.0, "state": "UNCERTAIN", "confidence": 0.45},
    ]
    ranges_no_unc = compute_padded_extraction_ranges(
        segs, match_duration=10.0, padding_before=1.5, padding_after=1.5, gap_merge_seconds=1.0, include_uncertain=False
    )
    assert len(ranges_no_unc) == 1
    # Must clamp padding_after to 0.0 when next segment is SPECTATING
    assert ranges_no_unc[0]["end_time"] == 4.0

    ranges_with_unc = compute_padded_extraction_ranges(
        segs, match_duration=10.0, padding_before=1.0, padding_after=1.0, gap_merge_seconds=1.0, include_uncertain=True
    )
    assert len(ranges_with_unc) == 2


def test_kill_extraction_merges_multikill_and_excludes_spectating():
    segs = [
        {"id": "s1", "start_time": 10.0, "end_time": 35.0, "state": "ACTIVE_POV", "confidence": 0.92, "is_manual": 0, "signals_json": "{}"},
        {"id": "s2", "start_time": 35.0, "end_time": 60.0, "state": "SPECTATING", "confidence": 0.95, "is_manual": 0, "signals_json": "{}"},
    ]
    # Two rapid kills at 20.0 and 23.0 (should merge), plus a bogus kill spike inside spectating at 45.0 (must be ignored!)
    ranges = compute_kill_extraction_ranges(
        segments=segs,
        kill_timestamps=[20.0, 23.0, 45.0],
        match_duration=60.0,
        kill_pre_padding=4.0,
        kill_post_padding=2.0,
        gap_merge_seconds=2.0,
    )
    assert len(ranges) == 1
    assert ranges[0]["start_time"] == 16.0
    assert ranges[0]["end_time"] == 25.0
    assert ranges[0]["kill_count"] == 2
