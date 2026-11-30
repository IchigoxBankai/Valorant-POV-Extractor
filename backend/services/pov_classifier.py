from __future__ import annotations

from typing import Any, Dict, List

from backend.services.hud_detector import HUDDetector
from backend.services.ocr_service import ocr_service
from backend.utils.confidence import clamp01, compute_margin_confidence, normalize_probabilities


class POVClassifier:
    """
    Combines multi-region HUD cues, reference screenshot similarity, temporal motion/scene-cut cues,
    kill confirmation emblem signals, selective PaddleOCR text signals (EN/CH), and optional
    supporting agent cues into a frame-level classification.
    """

    def __init__(
        self,
        hud_detector: HUDDetector,
        selected_agent: str = "",
        username: str = "",
        sensitivity: str = "normal",
    ) -> None:
        self.hud_detector = hud_detector
        self.selected_agent = selected_agent.strip()
        self.username = username.strip()
        self.sensitivity = sensitivity

    def classify_frame(
        self,
        frame_bgr: Any,
        prev_frame_bgr: Any = None,
        run_ocr: bool = False,
        allow_ocr: bool = True,
    ) -> Dict[str, Any]:
        feats = self.hud_detector.analyze_frame(
            frame_bgr=frame_bgr,
            prev_frame_bgr=prev_frame_bgr,
            selected_agent=self.selected_agent,
        )

        # Trigger OCR selectively when allowed and CV signals indicate spectator/transition/death/ambiguity
        should_ocr = allow_ocr and (
            run_ocr
            or (0.25 <= feats["spectator_visual_score"] <= 0.72)
            or feats["death_visual_score"] >= 0.40
            or feats["buy_cart_signal"] >= 0.35
            or feats["live_hud_presence"] < 0.60
            or feats["scene_cut_score"] >= 0.42
        )
        ocr_info: Dict[str, Any] = {
            "ocr_available": ocr_service.is_available,
            "raw_text": "",
            "spectator_keyword": False,
            "death_keyword": False,
            "transition_keyword": False,
            "username_in_spectator_banner": False,
            "other_player_in_spectator_banner": False,
        }
        if should_ocr:
            ocr_info = ocr_service.inspect_hud_texts(feats["crops"], self.username)

        reasons: List[str] = []

        # Base raw evidence scores
        active_score = (
            0.58 * feats["active_hud_score"]
            + 0.28 * feats["live_hud_presence"]
            + 0.12 * min(1.0, feats["motion_score"] * 1.2)
            + 0.05 * feats["agent_cue"]  # Supporting only, small weight
        )
        if feats["spectator_visual_score"] >= 0.32:
            active_score *= 0.25
        if feats["live_hud_presence"] < 0.65:
            active_score *= 0.25

        if feats["active_hud_score"] >= 0.52 and feats["live_hud_presence"] >= 0.65:
            reasons.append("active_touch_hud_elements")
        if feats["agent_cue"] >= 0.35:
            reasons.append("agent_ability_bar_cue")

        # Center kill confirmation emblem only fires for the active player's own kills
        # (including round-ending clutch kills where ROUND WON banner appears right after).
        kill_score = float(feats.get("kill_score", 0.0))
        if kill_score >= 0.58 and feats["active_hud_score"] >= 0.45 and feats["spectator_visual_score"] < 0.45:
            active_score += 0.65 * kill_score
            reasons.append("kill_emblem_active_cue")

        spectator_score = 0.95 * feats["spectator_visual_score"]
        if feats["live_hud_presence"] >= 0.65 and feats["spectator_visual_score"] >= 0.32:
            spectator_score += 0.25 * feats["live_hud_presence"]
            reasons.append("spectator_card_or_pills")

        death_score = 0.85 * feats["death_visual_score"]
        if feats["death_visual_score"] >= 0.42:
            reasons.append("death_vignette_overlay")

        transition_score = 0.88 * feats["transition_visual_score"]
        if feats["buy_cart_signal"] >= 0.35:
            transition_score += 0.28
            reasons.append("buy_phase_cart_ui")
        if feats["live_hud_presence"] < 0.65:
            transition_score += 0.45
            reasons.append("no_live_match_hud")
        elif feats["transition_visual_score"] >= 0.50:
            reasons.append("flat_or_transition_screen")

        # Reference screenshot similarity (optional user input)
        act_ref = feats.get("active_ref_similarity")
        spec_ref = feats.get("spectator_ref_similarity")
        if act_ref is not None:
            active_score += 0.42 * act_ref
            if act_ref >= 0.62:
                reasons.append("matches_active_reference")
        if spec_ref is not None:
            spectator_score += 0.45 * spec_ref
            if spec_ref >= 0.62:
                reasons.append("matches_spectator_reference")

        # Custom template matches
        custom = feats.get("custom_template_scores", {})
        active_score += 0.25 * custom.get("active", 0.0)
        spectator_score += 0.28 * custom.get("spectator", 0.0)
        death_score += 0.28 * custom.get("death", 0.0)
        transition_score += 0.28 * custom.get("transition", 0.0)

        # Selective OCR signals
        if ocr_info["spectator_keyword"]:
            spectator_score += 0.90
            active_score *= 0.20
            reasons.append("ocr_spectator_keyword")
        if ocr_info["other_player_in_spectator_banner"]:
            spectator_score += 0.60
            active_score *= 0.40
            reasons.append("ocr_other_player_banner")
        if ocr_info["username_in_spectator_banner"] and not ocr_info["spectator_keyword"]:
            active_score += 0.25
            reasons.append("ocr_player_username_match")
        if ocr_info["death_keyword"]:
            death_score += 0.80
            active_score *= 0.40
            reasons.append("ocr_death_keyword")
        if ocr_info["transition_keyword"]:
            transition_score += 0.85
            active_score *= 0.35
            reasons.append("ocr_transition_keyword")

        strongest_signal = max(active_score, spectator_score, death_score, transition_score)
        uncertain_score = 0.24 if strongest_signal < 0.42 else 0.04

        probs = normalize_probabilities(
            {
                "ACTIVE_POV": active_score,
                "SPECTATING": spectator_score,
                "DEATH_STATE": death_score,
                "ROUND_TRANSITION": transition_score,
                "UNCERTAIN": uncertain_score,
            }
        )

        best_state = max(probs, key=lambda k: probs[k])
        conf = compute_margin_confidence(probs, best_state)

        uncertain_floor = 0.36 if self.sensitivity == "high" else 0.40
        if best_state != "UNCERTAIN" and conf < uncertain_floor:
            best_state = "UNCERTAIN"
            reasons.append("low_margin_preserved_for_review")

        # Kill event valid when frame is ACTIVE_POV (or clear active kill emblem before round-end banner)
        has_kill = (
            (best_state == "ACTIVE_POV" and kill_score >= 0.48)
            or (kill_score >= 0.65 and feats["active_hud_score"] >= 0.45 and feats["spectator_visual_score"] < 0.45)
        )
        if has_kill:
            if best_state != "ACTIVE_POV":
                best_state = "ACTIVE_POV"
            reasons.append("kill_event")

        return {
            "state": best_state,
            "confidence": round(clamp01(conf), 4),
            "scores": {k: round(v, 4) for k, v in probs.items()},
            "reasons": reasons,
            "kill_score": round(kill_score, 4),
            "has_kill": has_kill,
            "scene_cut_score": round(feats["scene_cut_score"], 4),
            "ocr_text": ocr_info.get("raw_text", ""),
            "ocr_ran": should_ocr,
            "ocr_available": ocr_info.get("ocr_available", False),
        }
