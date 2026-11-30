from __future__ import annotations
from fastapi import APIRouter, HTTPException
from app.db import db
from app.services.common import now_iso, row_to_dict
from app.services.tickets import TRACK_STEP, ensure_executable, ticket_view

router = APIRouter(tags=["拨表轨"])


@router.get("/拨表")
def list_steps():
    with db() as conn:
        return [row_to_dict(r) for r in conn.execute("SELECT * FROM step_runs ORDER BY id DESC").fetchall()]


@router.post("/拨表/{ticket_id}")
def run_step(ticket_id: int):
    with db() as conn:
        t = conn.execute("SELECT * FROM sync_tickets WHERE id=?", (ticket_id,)).fetchone()
        if not t:
            raise HTTPException(404, "校时单不存在")
        if t["status"] != "在途":
            raise HTTPException(409, "校时单不在途")
        # 硬拒：落库 mode 与口径快照必须一致，且本轨必须是其唯一可走轨。
        ensure_executable(t, TRACK_STEP)
        d = conn.execute("SELECT * FROM devices WHERE id=?", (t["device_id"],)).fetchone()
        before = d["local_ms"]
        after = t["target_ms"]
        conn.execute("UPDATE devices SET local_ms=?, drift_ppm=? WHERE id=?", (after, 0, d["id"]))
        cur = conn.execute(
            "INSERT INTO step_runs(ticket_id, before_ms, after_ms, at, result) VALUES (?,?,?,?,?)",
            (ticket_id, before, after, now_iso(), "步进完成"),
        )
        return row_to_dict(conn.execute("SELECT * FROM step_runs WHERE id=?", (cur.lastrowid,)).fetchone())
