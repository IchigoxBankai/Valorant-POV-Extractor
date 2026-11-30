from __future__ import annotations

import logging
import os
from typing import Any, Dict, List, Optional

import cv2
import numpy as np

logger = logging.getLogger("valo_pov.ocr")

SPECTATOR_KEYWORDS = (
    "SPECTATING",
    "SPECTATE",
    "FOLLOWING",
    "OBSERVING",
    "SWITCH PLAYER",
    "NEXT PLAYER",
    "FREE CAM",
    "观战",
    "回放标记",
    "技能说明",
    "切换视角",
)
DEATH_KEYWORDS = (
    "ELIMINATED",
    "KILLED BY",
    "YOU DIED",
    "WAITING FOR RESPAWN",
    "DAMAGE TAKEN",
    "阵亡",
    "伤害统计",
    "等待复活",
)
TRANSITION_KEYWORDS = (
    "BUY PHASE",
    "SHOP",
    "ROUND WON",
    "ROUND LOST",
    "FLAWLESS",
    "CLUTCH",
    "THRIFTY",
    "VICTORY",
    "DEFEAT",
    "MATCH FOUND",
    "MATCH POINT",
    "OVERTIME",
    "SWAP SIDES",
    "LOADING",
    "AGENT SELECT",
    "LOCK IN",
    "选购阶段",
    "购买阶段",
    "防守区域点",
    "进攻",
    "获胜",
    "失败",
    "平局",
    "换边",
    "推荐套餐",
    "准星设置",
)


class OCRService:
    """
    Wrapper around PaddleOCR for targeted HUD region text extraction (English + Chinese).
    Disables oneDNN/MKLDNN on Windows to avoid PaddlePaddle PIR oneDNN runtime errors.
    """

    def __init__(self) -> None:
        self._ocr: Any = None
        self._init_attempted = False
        self._available = False
        self._error: Optional[str] = None

    def ensure_initialized(self) -> bool:
        if self._init_attempted:
            return self._available
        self._init_attempted = True
        os.environ.setdefault("DISABLE_MODEL_SOURCE_CHECK", "True")
        os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")
        os.environ.setdefault("FLAGS_use_mkldnn", "0")
        try:
            from paddleocr import PaddleOCR  # type: ignore

            try:
                self._ocr = PaddleOCR(
                    use_doc_orientation_classify=False,
                    use_doc_unwarping=False,
                    use_textline_orientation=False,
                    lang="ch",
                    enable_mkldnn=False,
                )
            except TypeError:
                try:
                    self._ocr = PaddleOCR(lang="ch", enable_mkldnn=False)
                except TypeError:
                    self._ocr = PaddleOCR(lang="en")
            self._available = True
            logger.info("PaddleOCR initialized successfully (lang=ch/en, mkldnn=False).")
        except Exception as exc:
            self._available = False
            self._error = str(exc)
            logger.warning("PaddleOCR unavailable (%s); continuing with CV/template signals.", exc)
        return self._available

    @property
    def is_available(self) -> bool:
        return self._available

    @property
    def status_message(self) -> str:
        if self._available:
            return "PaddleOCR ready (EN/CH)"
        if not self._init_attempted:
            return "PaddleOCR not yet initialized"
        return f"PaddleOCR unavailable: {self._error or 'initialization failed'}"

    def read_region(self, crop_bgr: np.ndarray) -> List[str]:
        if crop_bgr is None or crop_bgr.size == 0:
            return []
        if not self.ensure_initialized() or self._ocr is None:
            return []

        try:
            h, w = crop_bgr.shape[:2]
            if h < 48 or w < 160:
                scale = max(2.0, 64.0 / max(1, h))
                crop_bgr = cv2.resize(
                    crop_bgr,
                    (int(w * scale), int(h * scale)),
                    interpolation=cv2.INTER_CUBIC,
                )

            texts: List[str] = []
            if hasattr(self._ocr, "predict"):
                results = self._ocr.predict(crop_bgr)
                for res in results or []:
                    if isinstance(res, dict):
                        rec_texts = res.get("rec_texts") or []
                        rec_scores = res.get("rec_scores") or []
                        for idx, txt in enumerate(rec_texts):
                            score = rec_scores[idx] if idx < len(rec_scores) else 1.0
                            if txt and float(score) >= 0.45:
                                texts.append(str(txt).strip())
            else:
                results = self._ocr.ocr(crop_bgr, cls=False)
                for line_group in results or []:
                    for item in line_group or []:
                        if len(item) >= 2 and isinstance(item[1], (list, tuple)):
                            txt, score = item[1][0], item[1][1]
                            if txt and float(score) >= 0.45:
                                texts.append(str(txt).strip())
            return texts
        except Exception as exc:
            logger.debug("OCR read failed on crop: %s", exc)
            return []

    def inspect_hud_texts(
        self,
        crops: Dict[str, np.ndarray],
        username: str = "",
    ) -> Dict[str, Any]:
        """
        Run OCR on targeted HUD crops in a single batched vertical strip so PaddleOCR
        executes one inference pass per inspected frame instead of 4 separate passes.
        """
        if not self.ensure_initialized() or self._ocr is None:
            return {
                "ocr_available": False,
                "texts": {},
                "raw_text": "",
                "spectator_keyword": False,
                "death_keyword": False,
                "transition_keyword": False,
                "username_in_spectator_banner": False,
                "other_player_in_spectator_banner": False,
            }

        ordered_keys = (
            "spectator_banner",
            "spectator_pills",
            "spectator_top_banner",
            "round_transition_center",
        )
        valid_crops = [(k, crops[k]) for k in ordered_keys if crops.get(k) is not None and crops[k].size > 0]
        if not valid_crops:
            return {
                "ocr_available": self._available,
                "texts": {},
                "raw_text": "",
                "spectator_keyword": False,
                "death_keyword": False,
                "transition_keyword": False,
                "username_in_spectator_banner": False,
                "other_player_in_spectator_banner": False,
            }

        target_w = max(320, max(c.shape[1] for _, c in valid_crops))
        padded_strips: List[np.ndarray] = []
        y_ranges: List[tuple] = []
        y_cursor = 0
        for key, crop in valid_crops:
            ch, cw = crop.shape[:2]
            if ch < 40:
                scale = 48.0 / max(1, ch)
                crop = cv2.resize(crop, (int(cw * scale), int(ch * scale)), interpolation=cv2.INTER_CUBIC)
                ch, cw = crop.shape[:2]
            canvas = np.zeros((ch, target_w, 3), dtype=np.uint8)
            canvas[:, : min(cw, target_w)] = crop[:, : min(cw, target_w)]
            padded_strips.append(canvas)
            y_ranges.append((key, y_cursor, y_cursor + ch))
            y_cursor += ch + 14
            padded_strips.append(np.zeros((14, target_w, 3), dtype=np.uint8))

        composite = np.vstack(padded_strips)
        region_texts: Dict[str, List[str]] = {k: [] for k, _ in valid_crops}
        all_lines: List[str] = []

        try:
            if hasattr(self._ocr, "predict"):
                results = self._ocr.predict(composite)
                for res in results or []:
                    if not isinstance(res, dict):
                        continue
                    rec_texts = res.get("rec_texts") or []
                    rec_scores = res.get("rec_scores") or []
                    rec_polys = res.get("rec_polys") or res.get("dt_polys") or []
                    for idx, txt in enumerate(rec_texts):
                        score = rec_scores[idx] if idx < len(rec_scores) else 1.0
                        if not txt or float(score) < 0.45:
                            continue
                        cleaned = str(txt).strip()
                        all_lines.append(cleaned)
                        # Map box center-y back to original HUD region
                        mapped_key = None
                        if idx < len(rec_polys) and len(rec_polys[idx]) > 0:
                            cy = float(np.mean([pt[1] for pt in rec_polys[idx]]))
                            for rk, y0, y1 in y_ranges:
                                if y0 <= cy <= y1:
                                    mapped_key = rk
                                    break
                        if mapped_key:
                            region_texts[mapped_key].append(cleaned)
            else:
                for key, crop in valid_crops:
                    lines = self.read_region(crop)
                    region_texts[key] = lines
                    all_lines.extend(lines)
        except Exception as exc:
            logger.debug("Composite OCR failed: %s", exc)

        joined = " | ".join(all_lines).upper()
        spec_texts = " ".join(
            region_texts.get("spectator_banner", [])
            + region_texts.get("spectator_pills", [])
            + region_texts.get("spectator_top_banner", [])
        ).upper()
        center_texts = " ".join(region_texts.get("round_transition_center", [])).upper()

        spectator_hit = any(kw.upper() in joined or kw.upper() in spec_texts for kw in SPECTATOR_KEYWORDS)
        death_hit = any(kw.upper() in joined for kw in DEATH_KEYWORDS)
        transition_hit = any(kw.upper() in center_texts or kw.upper() in joined for kw in TRANSITION_KEYWORDS)

        username_clean = username.strip().upper()
        username_in_spectator_banner = False
        other_player_in_spectator_banner = False
        banner_only = " ".join(
            region_texts.get("spectator_banner", []) + region_texts.get("spectator_top_banner", [])
        ).upper()
        if banner_only and username_clean:
            if username_clean in banner_only:
                username_in_spectator_banner = True
            elif len(banner_only.strip()) >= 2:
                other_player_in_spectator_banner = True

        return {
            "ocr_available": self._available,
            "texts": region_texts,
            "raw_text": " | ".join(all_lines),
            "spectator_keyword": spectator_hit,
            "death_keyword": death_hit,
            "transition_keyword": transition_hit,
            "username_in_spectator_banner": username_in_spectator_banner,
            "other_player_in_spectator_banner": other_player_in_spectator_banner,
        }


ocr_service = OCRService()
