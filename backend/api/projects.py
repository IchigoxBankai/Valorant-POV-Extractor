from __future__ import annotations

import json
import shutil
from fastapi import APIRouter, HTTPException

from backend.database.db import get_conn
from backend.utils.file_utils import CLIPS_DIR, IMPORTS_DIR, THUMBNAILS_DIR

router = APIRouter(tags=["projects"])


@router.get("/api/projects")
def list_projects():
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT p.*,
                   m.id AS match_id, m.filename, m.duration, m.width, m.height, m.fps,
                   m.agent, m.analysis_status, m.analysis_progress,
                   (SELECT COUNT(*) FROM clips c WHERE c.project_id = p.id AND c.status != 'deleted') AS clip_count,
                   (SELECT COUNT(*) FROM clips c WHERE c.project_id = p.id AND c.status = 'approved') AS approved_count
            FROM projects p
            LEFT JOIN matches m ON m.project_id = p.id
            ORDER BY p.updated_at DESC
            """
        ).fetchall()
    return {"projects": [dict(r) for r in rows]}


@router.get("/api/projects/{project_id}")
def get_project(project_id: str):
    with get_conn() as conn:
        proj = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not proj:
            raise HTTPException(status_code=404, detail="Project not found.")
        match = conn.execute("SELECT * FROM matches WHERE project_id = ?", (project_id,)).fetchone()
        clips = conn.execute(
            "SELECT * FROM clips WHERE project_id = ? AND status != 'deleted' ORDER BY sort_order ASC",
            (project_id,),
        ).fetchall()
        exports = conn.execute(
            "SELECT * FROM exports WHERE project_id = ? ORDER BY created_at DESC",
            (project_id,),
        ).fetchall()
    return {
        "project": dict(proj),
        "match": dict(match) if match else None,
        "clips": [dict(c) for c in clips],
        "exports": [dict(e) for e in exports],
    }


@router.delete("/api/projects/{project_id}")
def delete_project(project_id: str):
    with get_conn() as conn:
        proj = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        if not proj:
            raise HTTPException(status_code=404, detail="Project not found.")
        matches = conn.execute("SELECT id FROM matches WHERE project_id = ?", (project_id,)).fetchall()
        match_ids = [m["id"] for m in matches]
        conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
        conn.commit()

    for mid in match_ids:
        shutil.rmtree(IMPORTS_DIR / mid, ignore_errors=True)
        shutil.rmtree(CLIPS_DIR / mid, ignore_errors=True)
        shutil.rmtree(THUMBNAILS_DIR / mid, ignore_errors=True)

    return {"deleted": True, "project_id": project_id}


@router.get("/api/dashboard/stats")
def get_dashboard_stats():
    with get_conn() as conn:
        total_projects = conn.execute("SELECT COUNT(*) AS cnt FROM projects").fetchone()["cnt"]
        total_analyzed = conn.execute(
            "SELECT COUNT(*) AS cnt FROM matches WHERE analysis_status = 'completed'"
        ).fetchone()["cnt"]
        total_clips = conn.execute(
            "SELECT COUNT(*) AS cnt FROM clips WHERE status != 'deleted'"
        ).fetchone()["cnt"]
        total_approved = conn.execute(
            "SELECT COUNT(*) AS cnt FROM clips WHERE status = 'approved'"
        ).fetchone()["cnt"]

        recent_projects = [
            dict(r)
            for r in conn.execute(
                """
                SELECT p.*, m.id AS match_id, m.filename, m.duration, m.width, m.height, m.fps,
                       m.agent, m.analysis_status, m.analysis_progress,
                       (SELECT COUNT(*) FROM clips c WHERE c.project_id = p.id AND c.status != 'deleted') AS clip_count
                FROM projects p
                LEFT JOIN matches m ON m.project_id = p.id
                ORDER BY p.updated_at DESC
                LIMIT 6
                """
            ).fetchall()
        ]

        export_rows = conn.execute("SELECT * FROM exports ORDER BY created_at DESC LIMIT 5").fetchall()
        recent_exports = []
        for er in export_rows:
            clips_list = json.loads(er["clips_json"])
            recent_exports.append(
                {
                    "id": er["id"],
                    "project_id": er["project_id"],
                    "match_id": er["match_id"],
                    "output_dir": er["output_dir"],
                    "manifest_path": er["manifest_path"],
                    "clip_count": int(er["clip_count"]),
                    "created_at": er["created_at"],
                    "clips": clips_list[:4],
                }
            )

    return {
        "total_projects": total_projects,
        "total_matches_analyzed": total_analyzed,
        "total_clips_extracted": total_clips,
        "total_clips_approved": total_approved,
        "recent_projects": recent_projects,
        "recent_exports": recent_exports,
    }
