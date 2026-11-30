from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

import cv2
import numpy as np

from backend.utils.confidence import clamp01
from backend.utils.file_utils import HUD_TEMPLATES_DIR

logger = logging.getLogger("valo_pov.hud")


class YOLODetectorAdapter:
    """
    Optional hook for future custom-trained YOLO HUD element detection.
    Explicitly reports unavailable unless custom weights exist in models/hud_templates/yolo_hud.pt.
    """

    def __init__(self, weights_path: Optional[Path] = None) -> None:
        self.weights_path = weights_path or (HUD_TEMPLATES_DIR / "yolo_hud.pt")
        self.available = False
        self.status = "Unavailable (no custom YOLO HUD weights configured)"
        self._model = None

        if self.weights_path.exists():
            try:
                from ultralytics import YOLO  # type: ignore

                self._model = YOLO(str(self.weights_path))
                self.available = True
                self.status = f"Loaded custom YOLO HUD model: {self.weights_path.name}"
            except Exception as exc:
                self.status = f"YOLO weights present but failed to load: {exc}"

    def detect(self, frame_bgr: np.ndarray) -> Dict[str, Any]:
        if not self.available or self._model is None:
            return {"available": False, "detections": []}
        try:
            preds = self._model.predict(frame_bgr, verbose=False)
            detections = []
            for p in preds:
                for box in getattr(p, "boxes", []):
                    detections.append(
                        {
                            "cls": int(box.cls[0]),
                            "conf": float(box.conf[0]),
                            "xyxyn": [float(v) for v in box.xyxyn[0]],
                        }
                    )
            return {"available": True, "detections": detections}
        except Exception as exc:
            return {"available": False, "error": str(exc), "detections": []}


class ReferenceMatcher:
    """
    Extracts normalized HUD region signatures from user-supplied Active POV and Spectator POV
    reference screenshots and compares candidate video frames against them.
    """

    def __init__(
        self,
        regions: Dict[str, List[float]],
        active_ref_path: Optional[Path] = None,
        spectator_ref_path: Optional[Path] = None,
    ) -> None:
        self.regions = regions
        self.active_sigs = self._extract_ref_signatures(active_ref_path)
        self.spectator_sigs = self._extract_ref_signatures(spectator_ref_path)

    def _extract_ref_signatures(self, img_path: Optional[Path]) -> Optional[Dict[str, Any]]:
        if not img_path or not img_path.exists():
            return None
        img = cv2.imread(str(img_path))
        if img is None:
            logger.warning("Could not read reference screenshot: %s", img_path)
            return None
        img = cv2.resize(img, (960, 540), interpolation=cv2.INTER_AREA)
        sigs: Dict[str, Any] = {}
        for key in (
            "bottom_center_hud",
            "bottom_right_weapon",
            "top_left_action_btn",
            "spectator_card",
            "spectator_pills",
            "top_score_timer",
        ):
            box = self.regions.get(key)
            if not box:
                continue
            crop = crop_normalized(img, box)
            if crop.size == 0:
                continue
            gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
            edges = cv2.Canny(gray, 60, 160)
            hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
            hist = cv2.calcHist([hsv], [0, 1], None, [18, 16], [0, 180, 0, 256])
            cv2.normalize(hist, hist)
            sigs[key] = {
                "gray": cv2.resize(gray, (96, 48)),
                "edges": cv2.resize(edges, (96, 48)),
                "hist": hist,
            }
        return sigs

    def compare(self, frame_bgr: np.ndarray) -> Dict[str, Optional[float]]:
        active_sim = self._score_against(frame_bgr, self.active_sigs) if self.active_sigs else None
        spec_sim = self._score_against(frame_bgr, self.spectator_sigs) if self.spectator_sigs else None
        return {
            "active_ref_similarity": active_sim,
            "spectator_ref_similarity": spec_sim,
        }

    def _score_against(self, frame_bgr: np.ndarray, sigs: Dict[str, Any]) -> float:
        scores: List[float] = []
        for key, ref in sigs.items():
            box = self.regions.get(key)
            if not box:
                continue
            crop = crop_normalized(frame_bgr, box)
            if crop.size == 0:
                continue
            gray = cv2.resize(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY), (96, 48))
            edges = cv2.resize(cv2.Canny(gray, 60, 160), (96, 48))
            hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
            hist = cv2.calcHist([hsv], [0, 1], None, [18, 16], [0, 180, 0, 256])
            cv2.normalize(hist, hist)

            hist_corr = max(0.0, float(cv2.compareHist(ref["hist"], hist, cv2.HISTCMP_CORREL)))
            res_gray = cv2.matchTemplate(gray, ref["gray"], cv2.TM_CCOEFF_NORMED)
            gray_corr = max(0.0, float(res_gray[0, 0]))
            res_edge = cv2.matchTemplate(edges, ref["edges"], cv2.TM_CCOEFF_NORMED)
            edge_corr = max(0.0, float(res_edge[0, 0]))

            scores.append(0.40 * hist_corr + 0.35 * gray_corr + 0.25 * edge_corr)
        return float(np.mean(scores)) if scores else 0.0


def load_hud_config() -> Dict[str, Any]:
    config_path = HUD_TEMPLATES_DIR / "default_regions.json"
    if config_path.exists():
        with config_path.open("r", encoding="utf-8") as f:
            return json.load(f)
    return {
        "regions": {
            "minimap": {"box": [0.04, 0.03, 0.20, 0.27]},
            "top_score_timer": {"box": [0.35, 0.005, 0.65, 0.075]},
            "killfeed": {"box": [0.72, 0.05, 0.99, 0.28]},
            "killfeed_mobile": {"box": [0.015, 0.31, 0.21, 0.50]},
            "kill_emblem": {"box": [0.455, 0.69, 0.545, 0.835]},
            "kill_streak_banner": {"box": [0.74, 0.035, 0.91, 0.115]},
            "bottom_center_hud": {"box": [0.35, 0.85, 0.65, 0.99]},
            "bottom_right_weapon": {"box": [0.66, 0.36, 0.96, 0.89]},
            "bottom_left_controls": {"box": [0.12, 0.50, 0.34, 0.88]},
            "top_left_action_btn": {"box": [0.004, 0.03, 0.075, 0.17]},
            "upper_left_crouch": {"box": [0.20, 0.10, 0.33, 0.29]},
            "spectator_banner": {"box": [0.05, 0.67, 0.24, 0.76]},
            "spectator_card": {"box": [0.05, 0.59, 0.24, 0.82]},
            "spectator_pills": {"box": [0.74, 0.89, 0.94, 0.945]},
            "spectator_top_banner": {"box": [0.28, 0.70, 0.72, 0.90]},
            "buy_cart_bar": {"box": [0.43, 0.70, 0.57, 0.80]},
            "round_transition_center": {"box": [0.36, 0.07, 0.64, 0.33]},
            "first_person_weapon_zone": {"box": [0.42, 0.42, 0.92, 0.95]},
        },
        "agent_accent_colors_hsv": {},
    }


def crop_normalized(frame: np.ndarray, box: List[float]) -> np.ndarray:
    h, w = frame.shape[:2]
    x1 = max(0, min(w - 1, int(round(box[0] * w))))
    y1 = max(0, min(h - 1, int(round(box[1] * h))))
    x2 = max(x1 + 1, min(w, int(round(box[2] * w))))
    y2 = max(y1 + 1, min(h, int(round(box[3] * h))))
    return frame[y1:y2, x1:x2]


class HUDDetector:
    """
    Extracts resolution-independent visual HUD features calibrated for Valorant Mobile
    (touch controls, bottom-left spectator card, bottom-right spectator pills, buy-phase cart,
    live score/minimap, death vignette, center kill confirmation emblem, and reference matching).
    """

    def __init__(
        self,
        active_ref_path: Optional[Path] = None,
        spectator_ref_path: Optional[Path] = None,
    ) -> None:
        cfg = load_hud_config()
        self.regions: Dict[str, List[float]] = {
            k: v["box"] for k, v in cfg.get("regions", {}).items() if "box" in v
        }
        self.agent_colors: Dict[str, Dict[str, Any]] = cfg.get("agent_accent_colors_hsv", {})
        self.ref_matcher = ReferenceMatcher(self.regions, active_ref_path, spectator_ref_path)
        self.yolo_adapter = YOLODetectorAdapter()
        self.custom_templates = self._load_custom_templates()
        self._content_box: Optional[tuple] = None  # Auto-detected (x1, y1, x2, y2) excluding black letterbox/pillarbox bars

    def _normalize_viewport(self, frame_bgr: np.ndarray) -> np.ndarray:
        """
        Automatically detect and remove static black letterbox/pillarbox bars (e.g. 20:9 mobile
        recorded inside a 16:9 1280x720 frame) so normalized HUD coordinates stay accurate
        across any device resolution or screen-recorder padding.
        """
        fh, fw = frame_bgr.shape[:2]
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        # Only update content bounds on reasonably lit frames so dark loading screens don't shrink bounds
        if float(np.mean(gray)) > 18.0:
            row_max = np.max(gray, axis=1)
            col_max = np.max(gray, axis=0)
            row_mean = np.mean(gray, axis=1)
            col_mean = np.mean(gray, axis=0)
            active_rows = np.where((row_mean > 8.0) & (row_max > 22))[0]
            active_cols = np.where((col_mean > 8.0) & (col_max > 22))[0]
            if active_rows.size > fh * 0.55 and active_cols.size > fw * 0.55:
                y1, y2 = int(active_rows[0]), int(active_rows[-1]) + 1
                x1, x2 = int(active_cols[0]), int(active_cols[-1]) + 1
                if self._content_box is None:
                    self._content_box = (x1, y1, x2, y2)
                else:
                    px1, py1, px2, py2 = self._content_box
                    # Union expands if any future frame illuminates the margin
                    self._content_box = (min(px1, x1), min(py1, y1), max(px2, x2), max(py2, y2))

        cropped = frame_bgr
        if self._content_box is not None:
            x1, y1, x2, y2 = self._content_box
            has_bars = (y1 > fh * 0.025) or ((fh - y2) > fh * 0.025) or (x1 > fw * 0.025) or ((fw - x2) > fw * 0.025)
            if has_bars and (x2 - x1) > fw * 0.5 and (y2 - y1) > fh * 0.5:
                cropped = frame_bgr[y1:y2, x1:x2]

        if cropped.shape[1] == 960 and cropped.shape[0] == 540:
            return cropped
        return cv2.resize(cropped, (960, 540), interpolation=cv2.INTER_AREA)

    def _load_custom_templates(self) -> Dict[str, List[np.ndarray]]:
        templates: Dict[str, List[np.ndarray]] = {"active": [], "spectator": [], "death": [], "transition": []}
        for label in templates:
            folder = HUD_TEMPLATES_DIR / label
            if not folder.exists():
                continue
            for img_file in folder.iterdir():
                if img_file.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
                    t = cv2.imread(str(img_file), cv2.IMREAD_GRAYSCALE)
                    if t is not None and t.size > 0:
                        templates[label].append(t)
        return templates

    def extract_crops(self, frame_bgr: np.ndarray) -> Dict[str, np.ndarray]:
        return {name: crop_normalized(frame_bgr, box) for name, box in self.regions.items()}

    def analyze_frame(
        self,
        frame_bgr: np.ndarray,
        prev_frame_bgr: Optional[np.ndarray] = None,
        selected_agent: str = "",
    ) -> Dict[str, Any]:
        std = self._normalize_viewport(frame_bgr)
        prev_std = self._normalize_viewport(prev_frame_bgr) if prev_frame_bgr is not None else None

        crops = self.extract_crops(std)
        hsv_full = cv2.cvtColor(std, cv2.COLOR_BGR2HSV)
        gray_full = cv2.cvtColor(std, cv2.COLOR_BGR2GRAY)

        # 1. Live match HUD presence (top score/timer + minimap)
        minimap_edge = _edge_density(crops["minimap"])
        top_bar_edge = _edge_density(crops["top_score_timer"])
        live_hud_presence = clamp01(
            0.55 * min(1.0, top_bar_edge / 0.16) + 0.45 * min(1.0, minimap_edge / 0.09)
        )

        # 2. Active POV touch controls & bottom HP/ammo HUD
        bc_edge = _edge_density(crops["bottom_center_hud"])
        br_edge = _edge_density(crops["bottom_right_weapon"])
        br_white = _white_icon_ratio(crops["bottom_right_weapon"])
        tl_btn_edge = _edge_density(crops.get("top_left_action_btn"))
        tl_btn_white = _white_icon_ratio(crops.get("top_left_action_btn"))
        crouch_edge = _edge_density(crops.get("upper_left_crouch"))

        left_touch_presence = clamp01(
            0.58 * min(1.0, tl_btn_edge / 0.035) + 0.42 * min(1.0, crouch_edge / 0.030)
        )
        right_touch_presence = clamp01(
            0.58 * min(1.0, br_edge / 0.032) + 0.42 * min(1.0, br_white / 0.015)
        )
        # Prevent bright white gun skins / death damage cards on the right from faking touch controls
        # when left-side touch controls are completely absent (as in Spectating mode).
        if left_touch_presence < 0.18:
            right_touch_presence *= 0.35

        touch_controls_presence = clamp01(0.52 * right_touch_presence + 0.48 * left_touch_presence)
        active_hud_score = clamp01(
            0.70 * touch_controls_presence
            + 0.18 * min(1.0, bc_edge / 0.065)
            + 0.12 * min(1.0, tl_btn_white / 0.015)
        )

        # 3. Spectator HUD cues (bottom-left teammate card + bottom-right pills + missing touch controls)
        spec_banner_crop = crops["spectator_banner"]
        spec_card_teal = _teal_bar_ratio(spec_banner_crop)
        spec_card_edge = _edge_density(crops.get("spectator_card"))
        spec_pills_crop = crops.get("spectator_pills")
        spec_pills_teal = _teal_bar_ratio(spec_pills_crop)
        spec_pills_edge = _edge_density(spec_pills_crop)
        missing_touch = clamp01(1.0 - touch_controls_presence)

        spectator_card_signal = clamp01(
            0.60 * min(1.0, spec_card_teal / 0.10)
            + 0.25 * min(1.0, spec_pills_teal / 0.08)
            + 0.15 * clamp01((spec_pills_edge - 0.085) / 0.05)
        )
        spectator_visual_score = clamp01(
            (0.72 * spectator_card_signal + 0.28 * (missing_touch * min(1.0, spec_card_edge / 0.05)))
            * (0.45 + 0.55 * missing_touch)
        )

        # 4. Death screen cues: strong red vignette OR deep dark desaturation
        red_border_ratio = _red_vignette_ratio(hsv_full)
        full_val = float(np.mean(hsv_full[:, :, 2])) / 255.0
        death_visual_score = clamp01(
            0.75 * clamp01((red_border_ratio - 0.11) / 0.18)
            + 0.25 * clamp01((0.24 - full_val) / 0.14)
        )

        # 5. Round transition / Buy Phase / Menu / Shop / Loading cues
        full_edge = _edge_density(std)
        std_luma = float(np.std(gray_full)) / 128.0
        flatness = clamp01(1.0 - min(1.0, std_luma / 0.28))
        low_world_detail = clamp01(1.0 - min(1.0, full_edge / 0.052))
        missing_live_hud = clamp01((0.72 - live_hud_presence) / 0.35)

        buy_cart_crop = crops.get("buy_cart_bar")
        buy_cart_edge = _edge_density(buy_cart_crop)
        buy_yellow_bar = _buy_price_bar_ratio(buy_cart_crop)
        # Only treat as Buy Phase cart when the pale-yellow/cream credit bar is actually present
        # (so glowing circular kill emblems in the same center-bottom area never trigger buy_cart_signal)
        buy_cart_signal = clamp01(
            min(1.0, buy_yellow_bar / 0.22) * clamp01((buy_cart_edge - 0.06) / 0.05)
        )

        transition_visual_score = clamp01(
            max(
                0.80 * missing_live_hud + 0.20 * flatness,
                0.55 * flatness + 0.45 * low_world_detail,
                0.75 * buy_cart_signal * live_hud_presence,
            )
        )

        # 6. Player Kill Confirmation Emblem [0.455, 0.69, 0.545, 0.835] + Streak Banner
        kill_score = self._compute_kill_score(
            emblem_crop=crops.get("kill_emblem"),
            streak_crop=crops.get("kill_streak_banner"),
            buy_cart_signal=buy_cart_signal,
        )

        # 7. Temporal motion & scene cut
        motion_score = 0.0
        scene_cut_score = 0.0
        if prev_std is not None:
            diff = cv2.absdiff(gray_full, cv2.cvtColor(prev_std, cv2.COLOR_BGR2GRAY))
            motion_score = clamp01(float(np.mean(diff)) / 32.0)
            h1 = cv2.calcHist([std], [0, 1], None, [16, 16], [0, 256, 0, 256])
            h2 = cv2.calcHist([prev_std], [0, 1], None, [16, 16], [0, 256, 0, 256])
            cv2.normalize(h1, h1)
            cv2.normalize(h2, h2)
            corr = float(cv2.compareHist(h1, h2, cv2.HISTCMP_CORREL))
            scene_cut_score = clamp01(1.0 - max(0.0, corr))

        # 8. Supporting agent accent color cue (weak cue only)
        agent_cue = 0.0
        if selected_agent and selected_agent in self.agent_colors:
            hue_lo, hue_hi = self.agent_colors[selected_agent]["hue_range"]
            bc_hsv = cv2.cvtColor(crops["bottom_center_hud"], cv2.COLOR_BGR2HSV)
            mask = cv2.inRange(bc_hsv, (hue_lo, 70, 70), (hue_hi, 255, 255))
            agent_cue = clamp01(float(np.mean(mask > 0)) / 0.10)

        ref_scores = self.ref_matcher.compare(std)
        custom_scores = self._match_custom_templates(gray_full)

        return {
            "std_frame": std,
            "crops": crops,
            "live_hud_presence": live_hud_presence,
            "active_hud_score": active_hud_score,
            "touch_controls_presence": touch_controls_presence,
            "spectator_visual_score": spectator_visual_score,
            "death_visual_score": death_visual_score,
            "transition_visual_score": transition_visual_score,
            "buy_cart_signal": buy_cart_signal,
            "kill_score": kill_score,
            "motion_score": motion_score,
            "scene_cut_score": scene_cut_score,
            "agent_cue": agent_cue,
            "active_ref_similarity": ref_scores["active_ref_similarity"],
            "spectator_ref_similarity": ref_scores["spectator_ref_similarity"],
            "custom_template_scores": custom_scores,
            "yolo_available": self.yolo_adapter.available,
        }

    def _compute_kill_score(
        self,
        emblem_crop: Optional[np.ndarray],
        streak_crop: Optional[np.ndarray],
        buy_cart_signal: float,
    ) -> float:
        """
        Detect the glowing circular kill confirmation badge centered above the weapon bar
        (crossed blades/skull with white core + colored ring) and optional top-right streak plate.
        Suppressed during Buy Phase where the shopping cart occupies the same bottom-center zone.
        """
        if emblem_crop is None or emblem_crop.size == 0 or buy_cart_signal >= 0.35:
            return 0.0

        hsv = cv2.cvtColor(emblem_crop, cv2.COLOR_BGR2HSV)
        gray = cv2.cvtColor(emblem_crop, cv2.COLOR_BGR2GRAY)
        ed = float(np.mean(cv2.Canny(gray, 90, 200) > 0))

        eh, ew = emblem_crop.shape[:2]
        core = hsv[int(0.25 * eh) : int(0.75 * eh), int(0.25 * ew) : int(0.75 * ew)]
        core_white = float(np.mean((core[:, :, 1] < 60) & (core[:, :, 2] > 205))) if core.size else 0.0

        # Kill emblem ring can be teal/cyan (default), blue, purple, gold, or crimson (weapon skin variants)
        ring_cyan = float(
            np.mean((hsv[:, :, 0] >= 65) & (hsv[:, :, 0] <= 125) & (hsv[:, :, 1] > 65) & (hsv[:, :, 2] > 95))
        )
        ring_purple = float(
            np.mean((hsv[:, :, 0] >= 125) & (hsv[:, :, 0] <= 165) & (hsv[:, :, 1] > 65) & (hsv[:, :, 2] > 95))
        )
        ring_gold = float(
            np.mean((hsv[:, :, 0] >= 15) & (hsv[:, :, 0] <= 38) & (hsv[:, :, 1] > 85) & (hsv[:, :, 2] > 115))
        )
        ring_red = float(
            np.mean(
                ((hsv[:, :, 0] <= 10) | (hsv[:, :, 0] >= 168))
                & (hsv[:, :, 1] > 100)
                & (hsv[:, :, 2] > 110)
            )
        )
        ring_color = max(ring_cyan, ring_purple, ring_gold, ring_red)
        dark_disc = float(np.mean(hsv[:, :, 2] < 100))

        emblem_score = 0.0
        # Colored finisher kill emblem OR default silver/white blades on dark circular medallion
        has_colored_ring = ed >= 0.14 and core_white >= 0.04 and ring_color >= 0.012
        has_silver_medallion = ed >= 0.145 and core_white >= 0.055 and dark_disc >= 0.42
        if has_colored_ring or has_silver_medallion:
            ring_or_disc = max(min(1.0, ring_color / 0.035), min(1.0, dark_disc / 0.65) * 0.85)
            emblem_score = clamp01(
                0.40 * min(1.0, ed / 0.20)
                + 0.35 * min(1.0, core_white / 0.095)
                + 0.25 * ring_or_disc
            )

        streak_bonus = 0.0
        if streak_crop is not None and streak_crop.size > 0:
            s_hsv = cv2.cvtColor(streak_crop, cv2.COLOR_BGR2HSV)
            gold_plate = float(
                np.mean((s_hsv[:, :, 0] >= 15) & (s_hsv[:, :, 0] <= 38) & (s_hsv[:, :, 1] > 65) & (s_hsv[:, :, 2] > 130))
            )
            if gold_plate >= 0.14:
                streak_bonus = 0.25

        return clamp01(emblem_score + streak_bonus)

    def _match_custom_templates(self, gray_960x540: np.ndarray) -> Dict[str, float]:
        out: Dict[str, float] = {}
        for label, tmpl_list in self.custom_templates.items():
            best = 0.0
            for tmpl in tmpl_list:
                th, tw = tmpl.shape[:2]
                if th >= gray_960x540.shape[0] or tw >= gray_960x540.shape[1]:
                    continue
                res = cv2.matchTemplate(gray_960x540, tmpl, cv2.TM_CCOEFF_NORMED)
                _, max_val, _, _ = cv2.minMaxLoc(res)
                best = max(best, float(max_val))
            out[label] = clamp01(best)
        return out


def _edge_density(bgr_crop: Optional[np.ndarray]) -> float:
    if bgr_crop is None or bgr_crop.size == 0:
        return 0.0
    gray = cv2.cvtColor(bgr_crop, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 80, 180)
    return float(np.mean(edges > 0))


def _white_icon_ratio(bgr_crop: Optional[np.ndarray]) -> float:
    if bgr_crop is None or bgr_crop.size == 0:
        return 0.0
    hsv = cv2.cvtColor(bgr_crop, cv2.COLOR_BGR2HSV)
    return float(np.mean((hsv[:, :, 1] < 45) & (hsv[:, :, 2] > 205)))


def _teal_bar_ratio(bgr_crop: Optional[np.ndarray]) -> float:
    if bgr_crop is None or bgr_crop.size == 0:
        return 0.0
    hsv = cv2.cvtColor(bgr_crop, cv2.COLOR_BGR2HSV)
    mask = (hsv[:, :, 0] >= 72) & (hsv[:, :, 0] <= 108) & (hsv[:, :, 1] > 38) & (hsv[:, :, 2] > 55)
    return float(np.mean(mask))


def _buy_price_bar_ratio(bgr_crop: Optional[np.ndarray]) -> float:
    if bgr_crop is None or bgr_crop.size == 0:
        return 0.0
    ch = bgr_crop.shape[0]
    # The pale-yellow credit strip sits in the lower half of buy_cart_bar
    strip = bgr_crop[int(ch * 0.45) :, :]
    hsv = cv2.cvtColor(strip, cv2.COLOR_BGR2HSV)
    mask = (hsv[:, :, 0] >= 20) & (hsv[:, :, 0] <= 42) & (hsv[:, :, 1] >= 40) & (hsv[:, :, 1] <= 165) & (hsv[:, :, 2] > 155)
    return float(np.mean(mask))


def _red_vignette_ratio(hsv_img: np.ndarray) -> float:
    h, w = hsv_img.shape[:2]
    top = hsv_img[: int(h * 0.14), :, :]
    bottom = hsv_img[int(h * 0.86) :, :, :]
    left = hsv_img[:, : int(w * 0.10), :]
    right = hsv_img[:, int(w * 0.90) :, :]

    red_ratios: List[float] = []
    for strip in (top, bottom, left, right):
        m1 = cv2.inRange(strip, (0, 110, 60), (10, 255, 255))
        m2 = cv2.inRange(strip, (170, 110, 60), (180, 255, 255))
        red_mask = cv2.bitwise_or(m1, m2)
        red_ratios.append(float(np.mean(red_mask > 0)))
    return float(np.mean(red_ratios))
