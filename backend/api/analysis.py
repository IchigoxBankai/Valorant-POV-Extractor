from __future__ import annotations

import json
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect

from backend.database.db import get_conn
from backend.models.match import AnalyzeRequest
from backend.services.analysis_runner import analysis_manager

router = APIRouter(tags=["analysis"])


@router.post("/api/matches/{match_id}/analyze")
def start_match_analysis(match_id: str, payload: AnalyzeRequest):
    try:
        return analysis_manager.start_analysis(
            match_id=match_id,
            agent=payload.agent,
            in_game_username=payload.in_game_username,
            sensitivity=payload.sensitivity,
            resume=payload.resume,
        )
    except KeyError:
        raise HTTPException(status_code=404, detail="Match not found.")
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.get("/api/matches/{match_id}/status")
def get_analysis_status(match_id: str):
    try:
        return analysis_manager.get_status(match_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Match not found.")


@router.post("/api/matches/{match_id}/cancel")
def cancel_match_analysis(match_id: str):
    ok = analysis_manager.cancel_job(match_id)
    if not ok:
        # Check if match exists
        try:
            status = analysis_manager.get_status(match_id)
            return {"cancelled": False, "status": status["status"], "message": "No active analysis thread running."}
        except KeyError:
            raise HTTPException(status_code=404, detail="Match not found.")
    return {"cancelled": True, "match_id": match_id}


@router.get("/api/matches/{match_id}/samples")
def get_analysis_samples(match_id: str):
    with get_conn() as conn:
        match = conn.execute("SELECT id FROM matches WHERE id = ?", (match_id,)).fetchone()
        if not match:
            raise HTTPException(status_code=404, detail="Match not found.")
        rows = conn.execute(
            "SELECT timestamp, state, confidence, scores_json, reasons_json, ocr_text "
            "FROM analysis_samples WHERE match_id = ? ORDER BY timestamp ASC",
            (match_id,),
        ).fetchall()
    return {
        "match_id": match_id,
        "count": len(rows),
        "samples": [
            {
                "timestamp": float(r["timestamp"]),
                "state": r["state"],
                "confidence": float(r["confidence"]),
                "scores": json.loads(r["scores_json"]),
                "reasons": json.loads(r["reasons_json"]),
                "ocr_text": r["ocr_text"] or "",
            }
            for r in rows
        ],
    }


@router.websocket("/ws/analysis/{match_id}")
async def ws_analysis_progress(websocket: WebSocket, match_id: str):
    await websocket.accept()
    queue = analysis_manager.subscribe(match_id)
    try:
        try:
            initial = analysis_manager.get_status(match_id)
            await websocket.send_json(initial)
        except KeyError:
            await websocket.send_json({"error": "Match not found"})
            await websocket.close()
            return

        while True:
            payload = await queue.get()
            await websocket.send_json(payload)
            if payload.get("status") in ("completed", "failed", "cancelled"):
                break
    except WebSocketDisconnect:
        pass
    finally:
        analysis_manager.unsubscribe(match_id, queue)
