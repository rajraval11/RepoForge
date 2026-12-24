from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Header, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from ...database.repositories import EventRepo, RunRepo
from ...database.session import session_scope
from ...services.event_manager import TERMINAL, to_event
from ...orchestration.graph import run_manager
from ..errors import ApiError

router = APIRouter(tags=["live events"])
FINISHED = {"completed", "partial", "failed", "cancelled"}


def _poll(run_id: str, cursor: int) -> tuple[list[tuple[int, dict]], str | None]:
    with session_scope() as db:
        run = RunRepo(db).get(run_id)
        if not run:
            return [], None
        rows = EventRepo(db).after(run_id, cursor)
        return [(r.seq, to_event(r).model_dump(mode="json")) for r in rows], run.status


def _seq(run_id: str, event_id: str | None) -> int:
    if not event_id:
        return 0
    with session_scope() as db:
        return EventRepo(db).seq_of(run_id, event_id) or 0


@router.get("/runs/{run_id}/events", summary="Server-Sent Events (reconnect with Last-Event-ID or ?after=<event id>)")
async def events(run_id: str, request: Request, after: str | None = Query(None),
                 last_event_id: str | None = Header(None, alias="Last-Event-ID")):
    exists = await run_in_threadpool(lambda: _poll(run_id, 10**12)[1])
    if exists is None:
        raise ApiError(404, "RUN_NOT_FOUND", f"Run {run_id} does not exist")
    cursor = await run_in_threadpool(_seq, run_id, last_event_id or after)

    async def stream():
        nonlocal cursor
        yield "retry: 2000\n\n"
        idle = 0.0
        while True:
            if await request.is_disconnected():
                return
            batch, status = await run_in_threadpool(_poll, run_id, cursor)
            for seq, ev in batch:
                cursor = seq
                yield f"id: {ev['id']}\ndata: {json.dumps(ev)}\n\n"
                idle = 0.0
            if batch and batch[-1][1]["type"] in TERMINAL and status in FINISHED:
                return
            if not batch and status in FINISHED and not run_manager.is_active(run_id):
                return  # finished run with everything already delivered
            if not batch:
                idle += 0.5
                if idle >= 15:
                    yield ": keep-alive\n\n"
                    idle = 0.0
            await asyncio.sleep(0.5)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"})
