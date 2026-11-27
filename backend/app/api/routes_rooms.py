"""REST API routes and WebSocket endpoint for Reaction Royale rooms."""

from __future__ import annotations

import hmac
import logging
from typing import Optional

from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.database import session as db_session
from app.database.session import get_db
from app.models.game import Match, MatchPlayer
from app.redis.client import redis_manager
from app.schemas.game import (
    CreateRoomRequest,
    CreateRoomResponse,
    JoinRoomRequest,
    JoinRoomResponse,
    LeaderboardResponse,
    MatchResultsResponse,
    ReconnectRequest,
    RoomDetailResponse,
    SubmitAnswerRequest,
)
from app.security.rate_limit import rate_limiter
from app.services import match_service
from app.services.qr import generate_qr_png
from app.utils.time import utc_now
from app.websocket.manager import ClientConnection, build_ws_event, ws_manager

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Rooms & Gameplay"])


def _extract_bearer(authorization: Optional[str], fallback_header: Optional[str]) -> str:
    if fallback_header:
        return fallback_header.strip()
    if authorization and authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1].strip()
    return ""


@router.post("/api/rooms", response_model=CreateRoomResponse, status_code=status.HTTP_201_CREATED)
async def create_room_endpoint(
    payload: CreateRoomRequest,
    request: Request,
    x_host_creation_key: Optional[str] = Header(default=None, alias="X-Host-Creation-Key"),
    db: AsyncSession = Depends(get_db),
):
    client_ip = request.client.host if request.client else "unknown"
    settings = get_settings()
    await rate_limiter.check(
        f"create_room:{client_ip}",
        limit=settings.rate_limit_requests_per_minute,
        window_seconds=60,
        redis_client=redis_manager.client,
    )
    if not settings.host_creation_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Room creation is unavailable until the server host creation key is configured.",
        )
    if not x_host_creation_key or not hmac.compare_digest(
        x_host_creation_key.encode("utf-8"),
        settings.host_creation_key.encode("utf-8"),
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="A valid host creation key is required.",
        )
    return await match_service.create_room(db, duration_minutes=payload.duration_minutes)


@router.get("/api/rooms/{room_id}", response_model=RoomDetailResponse)
async def get_room_endpoint(
    room_id: str,
    x_host_token: Optional[str] = Header(default=None, alias="X-Host-Token"),
    db: AsyncSession = Depends(get_db),
):
    if x_host_token:
        match = await match_service._get_match_by_room(db, room_id)
        await match_service.verify_host_for_match(db, match, x_host_token)
        return await match_service.get_room_details(db, room_id, include_full_leaderboard=True)
    return await match_service.get_room_details(db, room_id)


@router.post("/api/rooms/{room_id}/join", response_model=JoinRoomResponse, status_code=status.HTTP_201_CREATED)
async def join_room_endpoint(
    room_id: str,
    payload: JoinRoomRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    client_ip = request.client.host if request.client else "unknown"
    settings = get_settings()
    await rate_limiter.check(
        f"join_room:{client_ip}",
        limit=settings.rate_limit_requests_per_minute,
        window_seconds=60,
        redis_client=redis_manager.client,
    )
    return await match_service.join_room(db, room_id, payload.username)


@router.post("/api/rooms/{room_id}/start")
async def start_match_endpoint(
    room_id: str,
    authorization: Optional[str] = Header(default=None),
    x_host_token: Optional[str] = Header(default=None, alias="X-Host-Token"),
    db: AsyncSession = Depends(get_db),
):
    token = _extract_bearer(authorization, x_host_token)
    logger.info(
        "HOST_START_MATCH_ENDPOINT_RECEIVED room_id=%s timestamp=%s",
        room_id,
        utc_now().isoformat(),
    )
    result = await match_service.start_match(db, room_id, token)
    logger.info(
        "HOST_START_MATCH_ENDPOINT_COMPLETED room_id=%s timestamp=%s",
        room_id,
        utc_now().isoformat(),
    )
    return result


@router.post("/api/rooms/{room_id}/rounds", status_code=status.HTTP_201_CREATED)
async def start_round_endpoint(
    room_id: str,
    authorization: Optional[str] = Header(default=None),
    x_host_token: Optional[str] = Header(default=None, alias="X-Host-Token"),
    db: AsyncSession = Depends(get_db),
):
    token = _extract_bearer(authorization, x_host_token)
    match = await match_service._get_match_by_room(db, room_id)
    await match_service.verify_host_for_match(db, match, token)
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="Rounds start automatically after the host starts the match.",
    )


@router.post("/api/rooms/{room_id}/rounds/submit")
async def submit_answer_rest_endpoint(
    room_id: str,
    payload: SubmitAnswerRequest,
    authorization: Optional[str] = Header(default=None),
    x_player_token: Optional[str] = Header(default=None, alias="X-Player-Token"),
    db: AsyncSession = Depends(get_db),
):
    token = _extract_bearer(authorization, x_player_token)
    return await match_service.submit_answer(
        db=db,
        raw_room_id=room_id,
        player_token=token,
        round_id=payload.round_id,
        button_id=payload.button_id,
        client_reaction_ms=payload.client_reaction_ms,
        client_event_timestamp=payload.client_event_timestamp,
        clock_offset_ms=payload.clock_offset_ms,
    )


@router.post("/api/rooms/{room_id}/end")
async def end_match_endpoint(
    room_id: str,
    authorization: Optional[str] = Header(default=None),
    x_host_token: Optional[str] = Header(default=None, alias="X-Host-Token"),
    db: AsyncSession = Depends(get_db),
):
    token = _extract_bearer(authorization, x_host_token)
    return await match_service.end_match(db, room_id, token)


@router.get("/api/rooms/{room_id}/leaderboard", response_model=LeaderboardResponse)
async def get_leaderboard_endpoint(
    room_id: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    search: str = Query(default=""),
    x_host_token: Optional[str] = Header(default=None, alias="X-Host-Token"),
    db: AsyncSession = Depends(get_db),
):
    if x_host_token:
        match = await match_service._get_match_by_room(db, room_id)
        await match_service.verify_host_for_match(db, match, x_host_token)
        details = await match_service.get_room_details(db, room_id, include_full_leaderboard=True)
    else:
        details = await match_service.get_room_details(db, room_id)
    entries = details["leaderboard"]
    if search.strip():
        q = search.strip().lower()
        entries = [e for e in entries if q in e["username"].lower()]
    total = len(entries)
    start = (page - 1) * page_size
    paged = entries[start : start + page_size]
    return {
        "room_id": details["room_id"],
        "match_status": details["status"],
        "current_round": details["current_round"],
        "total_players": total,
        "page": page,
        "page_size": page_size,
        "entries": paged,
    }


@router.get("/api/rooms/{room_id}/results", response_model=MatchResultsResponse)
async def get_results_endpoint(room_id: str, db: AsyncSession = Depends(get_db)):
    return await match_service.get_match_results(db, room_id)


@router.get("/api/rooms/{room_id}/qr")
async def get_qr_endpoint(room_id: str, db: AsyncSession = Depends(get_db)):
    details = await match_service.get_room_details(db, room_id)
    png_bytes = generate_qr_png(details["joining_url"])
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={
            "Content-Disposition": f'inline; filename="reaction-royale-{details["room_id"]}.png"',
            "Cache-Control": "public, max-age=300",
        },
    )


@router.post("/api/rooms/{room_id}/reconnect")
async def reconnect_endpoint(
    room_id: str,
    payload: ReconnectRequest,
    db: AsyncSession = Depends(get_db),
):
    logger.info(
        "ROOM_RECONNECT_REQUEST_RECEIVED room_id=%s role=%s timestamp=%s",
        room_id,
        payload.role,
        utc_now().isoformat(),
    )
    return await match_service.reconnect_actor(db, room_id, payload.role, payload.token)


@router.websocket("/ws/rooms/{room_id}")
async def room_websocket(
    websocket: WebSocket,
    room_id: str,
    role: str = Query(default="arena", pattern="^(host|player|arena)$"),
    token: str = Query(default=""),
):
    settings = get_settings()
    async with db_session.AsyncSessionLocal() as db:
        try:
            match = await match_service._get_match_by_room(db, room_id)
            actor_id = "arena"
            if role == "host":
                hs = await match_service.verify_host_for_match(db, match, token)
                actor_id = hs.id
            elif role == "player":
                mp = await match_service.authenticate_player_for_match(db, match, token)
                actor_id = mp.id
        except HTTPException as exc:
            await websocket.close(code=4401, reason=str(exc.detail))
            return

    conn = ClientConnection(
        websocket=websocket,
        room_id=match.room_id,
        role=role,
        actor_id=actor_id,
        match_id=match.id,
    )
    await ws_manager.connect(conn)

    if role == "player":
        try:
            async with db_session.AsyncSessionLocal() as db:
                mp_res = await db.execute(select(MatchPlayer).where(MatchPlayer.id == actor_id))
                mp = mp_res.scalar_one_or_none()
                if mp:
                    mp.connection_status = "CONNECTED"
                    mp.last_seen_at = utc_now()
                    await db.commit()
        except Exception:
            await ws_manager.disconnect(conn)
            raise

    # Notify room if a player reconnected / connected
    if role == "player":
        async with db_session.AsyncSessionLocal() as db:
            m_res = await db.execute(select(Match).where(Match.id == match.id))
            m_obj = m_res.scalar_one_or_none()
            if m_obj:
                lb = await match_service.compute_leaderboard(db, m_obj)
                await ws_manager.broadcast_room(
                    match.room_id,
                    build_ws_event(
                        "lobby_updated",
                        match.room_id,
                        match.id,
                        data={
                            "total_participants": len(lb),
                            "connected_participants": sum(1 for p in lb if p["connection_status"] == "CONNECTED"),
                            "match_status": m_obj.status,
                        },
                    ),
                )

    try:
        while True:
            msg = await websocket.receive_json()
            if not isinstance(msg, dict):
                await ws_manager.send_personal(
                    conn,
                    build_ws_event("error", match.room_id, match.id, data={"detail": "Invalid message format."}),
                )
                continue

            if not conn.allow_event(settings.ws_rate_limit_events_per_second):
                await ws_manager.send_personal(
                    conn,
                    build_ws_event("error", match.room_id, match.id, data={"detail": "Rate limit exceeded."}),
                )
                continue

            event_type = str(msg.get("type", "")).strip()
            data = msg.get("data") or {}

            if event_type == "ping":
                if role == "player":
                    await ws_manager.refresh_presence(conn)
                await ws_manager.send_personal(
                    conn,
                    build_ws_event(
                        "pong",
                        match.room_id,
                        match.id,
                        player_id=actor_id if role == "player" else None,
                        data={"client_sent_ms": data.get("client_sent_ms")},
                    ),
                )
                continue

            async with db_session.AsyncSessionLocal() as db:
                try:
                    if event_type in ("join_room", "reconnect"):
                        state = await match_service.reconnect_actor(
                            db, match.room_id, role if role != "arena" else "player", token
                        ) if role != "arena" else {"room": await match_service.get_room_details(db, match.room_id)}
                        await ws_manager.send_personal(
                            conn,
                            build_ws_event(
                                "lobby_updated",
                                match.room_id,
                                match.id,
                                player_id=actor_id if role == "player" else None,
                                data=state,
                            ),
                        )
                    elif event_type == "player_ready" and role == "player":
                        mp_res = await db.execute(select(MatchPlayer).where(MatchPlayer.id == actor_id))
                        mp_obj = mp_res.scalar_one_or_none()
                        if mp_obj:
                            mp_obj.last_seen_at = utc_now()
                            await db.commit()
                    elif event_type == "start_match":
                        if role != "host":
                            raise HTTPException(status_code=403, detail="Only the host can start the match.")
                        await match_service.start_match(db, match.room_id, token)
                    elif event_type == "start_round":
                        raise HTTPException(
                            status_code=status.HTTP_409_CONFLICT,
                            detail="Rounds start automatically after the host starts the match.",
                        )
                    elif event_type == "end_match":
                        if role != "host":
                            raise HTTPException(status_code=403, detail="Only the host can end the match.")
                        await match_service.end_match(db, match.room_id, token)
                    elif event_type in ("submit_answer", "false_start"):
                        if role != "player":
                            raise HTTPException(status_code=403, detail="Only players can submit answers.")
                        await match_service.submit_answer(
                            db=db,
                            raw_room_id=match.room_id,
                            player_token=token,
                            round_id=str(data.get("round_id", "")),
                            button_id=data.get("button_id"),
                            client_reaction_ms=data.get("client_reaction_ms"),
                            client_event_timestamp=data.get("client_event_timestamp"),
                            clock_offset_ms=data.get("clock_offset_ms"),
                            force_false_start=(event_type == "false_start"),
                        )
                    else:
                        await ws_manager.send_personal(
                            conn,
                            build_ws_event("error", match.room_id, match.id, data={"detail": f"Unsupported event: {event_type}"}),
                        )
                except HTTPException as exc:
                    reject_type = "answer_rejected" if event_type in ("submit_answer", "false_start") else "error"
                    await ws_manager.send_personal(
                        conn,
                        build_ws_event(
                            reject_type,
                            match.room_id,
                            match.id,
                            round_id=data.get("round_id"),
                            player_id=actor_id if role == "player" else None,
                            data={"detail": exc.detail, "status_code": exc.status_code},
                        ),
                    )
    except WebSocketDisconnect:
        pass
    finally:
        await ws_manager.disconnect(conn)
        if role == "player" and not await ws_manager.actor_is_connected(
            match.room_id, "player", actor_id
        ):
            async with db_session.AsyncSessionLocal() as db:
                mp_res = await db.execute(select(MatchPlayer).where(MatchPlayer.id == actor_id))
                mp = mp_res.scalar_one_or_none()
                if mp:
                    mp.connection_status = "DISCONNECTED"
                    mp.last_seen_at = utc_now()
                    await db.commit()
                    m_res = await db.execute(select(Match).where(Match.id == match.id))
                    m_obj = m_res.scalar_one_or_none()
                    lb = await match_service.compute_leaderboard(db, m_obj) if m_obj else []
                    await ws_manager.broadcast_room(
                        match.room_id,
                        build_ws_event(
                            "player_left",
                            match.room_id,
                            match.id,
                            player_id=mp.id,
                            data={
                                "match_player_id": mp.id,
                                "username": mp.display_name,
                                "total_participants": len(lb),
                                "connected_participants": sum(
                                    1 for p in lb if p["connection_status"] == "CONNECTED"
                                ),
                            },
                        ),
                    )
                    if lb and m_obj:
                        await match_service.broadcast_leaderboard(m_obj, lb)
