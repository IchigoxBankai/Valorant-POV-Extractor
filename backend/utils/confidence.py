from __future__ import annotations

from typing import Dict


POV_STATES = (
    "ACTIVE_POV",
    "SPECTATING",
    "DEATH_STATE",
    "ROUND_TRANSITION",
    "UNCERTAIN",
)


def clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def normalize_probabilities(raw_scores: Dict[str, float]) -> Dict[str, float]:
    positive = {k: max(0.0, float(v)) for k, v in raw_scores.items()}
    total = sum(positive.values())
    if total <= 1e-9:
        return {state: (1.0 if state == "UNCERTAIN" else 0.0) for state in POV_STATES}
    return {state: positive.get(state, 0.0) / total for state in POV_STATES}


def compute_margin_confidence(probs: Dict[str, float], chosen_state: str) -> float:
    chosen_prob = probs.get(chosen_state, 0.0)
    others = [v for k, v in probs.items() if k != chosen_state]
    second_best = max(others) if others else 0.0
    margin = max(0.0, chosen_prob - second_best)
    # Blend absolute probability with separation margin
    return clamp01(0.6 * chosen_prob + 0.4 * min(1.0, margin * 1.6))


def confidence_band(confidence: float) -> str:
    if confidence >= 0.80:
        return "high"
    if confidence >= 0.58:
        return "medium"
    return "low"
