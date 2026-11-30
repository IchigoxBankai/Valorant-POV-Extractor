from __future__ import annotations

import json
from typing import Any, Dict, List

from backend.utils.confidence import POV_STATES, clamp01, confidence_band


def build_timeline_segments(
    samples: List[Dict[str, Any]],
    match_duration: float,
    min_active_duration: float = 1.5,
    gap_merge_threshold: float = 1.2,
) -> List[Dict[str, Any]]:
    """
    Convert timestamped frame samples into temporally smoothed, hysteresis-filtered timeline segments.
    - Never relies on isolated single-frame spikes.
    - Preserves last moments before death state carefully.
    - Merges brief interruptions between Active POV blocks, while NEVER merging genuine
      SPECTATING, DEATH_STATE, or ROUND_TRANSITION segments into active gameplay.
    - Preserves UNCERTAIN segments for manual user review.
    - Attaches detected player kill timestamps to enclosing ACTIVE_POV segments.
    """
    if not samples or match_duration <= 0:
        return []

    ordered = sorted(samples, key=lambda s: float(s["timestamp"]))
    smoothed = _temporal_smooth(ordered)

    raw_spans: List[Dict[str, Any]] = []
    n = len(smoothed)
    for i, item in enumerate(smoothed):
        t_cur = float(item["timestamp"])
        if i == 0:
            start_t = 0.0
        else:
            prev_t = float(smoothed[i - 1]["timestamp"])
            start_t = 0.5 * (prev_t + t_cur)

        if i == n - 1:
            end_t = match_duration
        else:
            next_t = float(smoothed[i + 1]["timestamp"])
            end_t = 0.5 * (t_cur + next_t)

        start_t = max(0.0, min(match_duration, start_t))
        end_t = max(start_t, min(match_duration, end_t))
        if end_t - start_t <= 0.01:
            continue

        state = item["state"]
        conf = float(item["confidence"])
        reasons = item.get("reasons", [])

        if raw_spans and raw_spans[-1]["state"] == state:
            prev = raw_spans[-1]
            prev["end_time"] = end_t
            prev["confidences"].append(conf)
            prev["reasons"].update(reasons)
        else:
            raw_spans.append(
                {
                    "state": state,
                    "start_time": start_t,
                    "end_time": end_t,
                    "confidences": [conf],
                    "reasons": set(reasons),
                }
            )

    # Preserve brief moments before DEATH_STATE
    for idx in range(len(raw_spans) - 1):
        cur = raw_spans[idx]
        nxt = raw_spans[idx + 1]
        if cur["state"] == "ACTIVE_POV" and nxt["state"] == "DEATH_STATE":
            nxt_dur = nxt["end_time"] - nxt["start_time"]
            if nxt_dur > 0.8:
                shift = min(0.35, nxt_dur * 0.25)
                cur["end_time"] += shift
                nxt["start_time"] += shift

    merged_spans = _merge_micro_interruptions(raw_spans, gap_merge_threshold, min_active_duration)

    # Cluster kill timestamps (kill emblems stay visible ~1.5-2.5s, so group detections <= 2.2s apart)
    raw_kill_ts = [
        float(s["timestamp"])
        for s in ordered
        if ("kill_event" in (s.get("reasons") or []) or s.get("has_kill"))
    ]
    clustered_kills: List[float] = []
    for kt in raw_kill_ts:
        if not clustered_kills or kt - clustered_kills[-1] > 2.2:
            clustered_kills.append(round(kt, 3))

    segments: List[Dict[str, Any]] = []
    for order, sp in enumerate(merged_spans):
        dur = sp["end_time"] - sp["start_time"]
        if dur <= 0.05:
            continue
        avg_conf = sum(sp["confidences"]) / max(1, len(sp["confidences"]))
        seg_kills = (
            [kt for kt in clustered_kills if sp["start_time"] - 0.3 <= kt <= sp["end_time"] + 0.3]
            if sp["state"] == "ACTIVE_POV"
            else []
        )
        segments.append(
            {
                "start_time": round(sp["start_time"], 3),
                "end_time": round(sp["end_time"], 3),
                "state": sp["state"],
                "confidence": round(clamp01(avg_conf), 4),
                "original_state": sp["state"],
                "is_manual": False,
                "notes": "",
                "signals": {
                    "reasons": sorted(sp["reasons"]),
                    "sample_count": len(sp["confidences"]),
                    "kill_timestamps": seg_kills,
                    "kill_count": len(seg_kills),
                },
                "sort_order": order,
            }
        )
    return segments


def _temporal_smooth(samples: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    n = len(samples)
    smoothed: List[Dict[str, Any]] = []
    for i in range(n):
        t_i = float(samples[i]["timestamp"])
        agg = {s: 0.0 for s in POV_STATES}
        weight_sum = 0.0
        for j in range(max(0, i - 3), min(n, i + 4)):
            t_j = float(samples[j]["timestamp"])
            dt = abs(t_j - t_i)
            if dt > 1.6 and j != i:
                continue
            w = 1.0 if j == i else max(0.25, 1.0 - dt / 1.8)
            scores = samples[j].get("scores") or {}
            for s in POV_STATES:
                agg[s] += w * float(scores.get(s, 0.0))
            weight_sum += w

        if weight_sum > 0:
            agg = {s: v / weight_sum for s, v in agg.items()}

        best_state = max(agg, key=lambda s: agg[s])
        best_prob = agg[best_state]
        second_prob = max((v for k, v in agg.items() if k != best_state), default=0.0)
        conf = clamp01(0.6 * best_prob + 0.4 * min(1.0, (best_prob - second_prob) * 1.6))
        if conf < 0.40 and best_state != "UNCERTAIN":
            best_state = "UNCERTAIN"

        smoothed.append(
            {
                "timestamp": t_i,
                "state": best_state,
                "confidence": conf,
                "reasons": samples[i].get("reasons", []),
            }
        )
    return smoothed


def _merge_micro_interruptions(
    spans: List[Dict[str, Any]],
    gap_merge_threshold: float,
    min_active_duration: float,
) -> List[Dict[str, Any]]:
    if not spans:
        return []

    working = [dict(s, confidences=list(s["confidences"]), reasons=set(s["reasons"])) for s in spans]

    changed = True
    while changed and len(working) >= 3:
        changed = False
        new_list: List[Dict[str, Any]] = []
        i = 0
        while i < len(working):
            if (
                i + 2 < len(working)
                and working[i]["state"] == "ACTIVE_POV"
                and working[i + 1]["state"] == "UNCERTAIN"
                and working[i + 2]["state"] == "ACTIVE_POV"
            ):
                gap_dur = working[i + 1]["end_time"] - working[i + 1]["start_time"]
                if gap_dur <= gap_merge_threshold:
                    merged = {
                        "state": "ACTIVE_POV",
                        "start_time": working[i]["start_time"],
                        "end_time": working[i + 2]["end_time"],
                        "confidences": working[i]["confidences"] + working[i + 2]["confidences"],
                        "reasons": working[i]["reasons"] | working[i + 2]["reasons"] | {"gap_merged_uncertain_dip"},
                    }
                    new_list.append(merged)
                    i += 3
                    changed = True
                    continue
            new_list.append(working[i])
            i += 1
        working = new_list

    collapsed: List[Dict[str, Any]] = []
    for sp in working:
        if collapsed and collapsed[-1]["state"] == sp["state"]:
            collapsed[-1]["end_time"] = sp["end_time"]
            collapsed[-1]["confidences"].extend(sp["confidences"])
            collapsed[-1]["reasons"].update(sp["reasons"])
        else:
            collapsed.append(sp)

    # In Valorant, a player cannot respawn mid-round while spectating.
    # Suppress brief ACTIVE_POV/UNCERTAIN blips (<= 6.0s) whose nearest non-UNCERTAIN neighbors
    # on BOTH sides are SPECTATING (i.e. no ROUND_TRANSITION / Buy Phase occurred in between).
    for i in range(1, len(collapsed) - 1):
        cur_sp = collapsed[i]
        dur = cur_sp["end_time"] - cur_sp["start_time"]
        if cur_sp["state"] not in ("ACTIVE_POV", "UNCERTAIN") or dur > 6.0:
            continue
        left_idx = i - 1
        while left_idx >= 0 and collapsed[left_idx]["state"] == "UNCERTAIN":
            left_idx -= 1
        right_idx = i + 1
        while right_idx < len(collapsed) and collapsed[right_idx]["state"] == "UNCERTAIN":
            right_idx += 1
        if (
            left_idx >= 0
            and right_idx < len(collapsed)
            and collapsed[left_idx]["state"] == "SPECTATING"
            and collapsed[right_idx]["state"] == "SPECTATING"
        ):
            cur_sp["state"] = "SPECTATING"
            cur_sp["reasons"].add("mid_spectate_sandwiched_suppressed")

    for sp in collapsed:
        dur = sp["end_time"] - sp["start_time"]
        if sp["state"] == "ACTIVE_POV" and dur < min_active_duration:
            sp["state"] = "UNCERTAIN"
            sp["reasons"].add("short_active_flagged_for_review")

    final_list: List[Dict[str, Any]] = []
    for sp in collapsed:
        if final_list and final_list[-1]["state"] == sp["state"]:
            final_list[-1]["end_time"] = sp["end_time"]
            final_list[-1]["confidences"].extend(sp["confidences"])
            final_list[-1]["reasons"].update(sp["reasons"])
        else:
            final_list.append(sp)

    return final_list


def compute_timeline_summary(match_id: str, match_duration: float, rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    active_dur = 0.0
    spectating_dur = 0.0
    death_trans_dur = 0.0
    uncertain_dur = 0.0
    active_count = 0
    uncertain_count = 0
    total_kills = 0

    formatted = []
    for r in rows:
        dur = max(0.0, float(r["end_time"]) - float(r["start_time"]))
        state = r["state"]
        if state == "ACTIVE_POV":
            active_dur += dur
            active_count += 1
        elif state == "SPECTATING":
            spectating_dur += dur
        elif state in ("DEATH_STATE", "ROUND_TRANSITION"):
            death_trans_dur += dur
        elif state == "UNCERTAIN":
            uncertain_dur += dur
            uncertain_count += 1

        signals = r.get("signals_json")
        if isinstance(signals, str):
            try:
                signals = json.loads(signals)
            except json.JSONDecodeError:
                signals = {}
        elif not isinstance(signals, dict):
            signals = {}

        if state == "ACTIVE_POV":
            total_kills += int(signals.get("kill_count") or 0)

        formatted.append(
            {
                "id": r["id"],
                "match_id": r["match_id"],
                "start_time": round(float(r["start_time"]), 3),
                "end_time": round(float(r["end_time"]), 3),
                "duration": round(dur, 3),
                "state": state,
                "confidence": round(float(r["confidence"]), 4),
                "confidence_band": confidence_band(float(r["confidence"])),
                "original_state": r["original_state"],
                "is_manual": bool(r["is_manual"]),
                "notes": r.get("notes") or "",
                "signals": signals,
                "sort_order": int(r["sort_order"]),
            }
        )

    excluded_dur = spectating_dur + death_trans_dur
    return {
        "match_id": match_id,
        "match_duration": round(match_duration, 3),
        "active_duration": round(active_dur, 3),
        "spectating_duration": round(spectating_dur, 3),
        "death_transition_duration": round(death_trans_dur, 3),
        "excluded_duration": round(excluded_dur, 3),
        "uncertain_duration": round(uncertain_dur, 3),
        "active_segment_count": active_count,
        "uncertain_segment_count": uncertain_count,
        "total_segment_count": len(formatted),
        "detected_kills_count": total_kills,
        "segments": formatted,
    }
