"""Core match, round, submission, leaderboard, and lifecycle orchestration service."""

from __future__ import annotations

import asyncio
import json
from datetime import timedelta
import logging
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.database import session as db_session
from app.core.config import get_settings
from app.game.engine import generate_round_puzzle
from app.game.leaderboard import LeaderboardPlayerStats, rank_leaderboard
from app.game.scoring import (
    FALSE_START_PENALTY,
    NO_RESPONSE_POINTS,
    WRONG_ANSWER_PENALTY,
    apply_score_floor,
    calculate_correct_points,
    validate_submission_timing,
)
from app.models.game import (
    HostSession,
    Match,
    MatchEvent,
    MatchPlayer,
    Player,
    PlayerRoundResult,
    Round,
    RoundButton,
)
from app.redis.client import redis_manager
from app.security.sanitize import normalize_username, sanitize_username, validate_room_id
from app.security.tokens import (
    generate_host_token,
    generate_player_session_token,
    generate_room_id,
    sign_player_session,
    verify_host_token,
    verify_player_session_signature,
)
from app.utils.time import ensure_utc, to_epoch_ms, utc_now
from app.websocket.manager import build_ws_event, ws_manager

logger = logging.getLogger(__name__)


class RoundTimerRegistry:
    """Tracks local lifecycle tasks; timestamps and status remain persisted in PostgreSQL."""

    def __init__(self) -> None:
        self._tasks: Dict[str, asyncio.Task] = {}
        self._locks: Dict[str, asyncio.Lock] = {}
        self._match_tasks: Dict[str, asyncio.Task] = {}
        self._match_events: Dict[str, asyncio.Event] = {}

    def get_lock(self, round_id: str) -> asyncio.Lock:
        if round_id not in self._locks:
            self._locks[round_id] = asyncio.Lock()
        return self._locks[round_id]

    def register(self, round_id: str, task: asyncio.Task) -> None:
        old = self._tasks.get(round_id)
        if old and not old.done():
            old.cancel()
        self._tasks[round_id] = task

    def has_round_task(self, round_id: str) -> bool:
        task = self._tasks.get(round_id)
        return task is not None and not task.done()

    def register_match(self, match_id: str, task: asyncio.Task) -> None:
        old = self._match_tasks.get(match_id)
        if old and not old.done():
            if task is not old and not task.done():
                task.cancel()
            return
        self._match_tasks[match_id] = task

    def has_match_task(self, match_id: str) -> bool:
        task = self._match_tasks.get(match_id)
        return task is not None and not task.done()

    def match_event(self, match_id: str) -> asyncio.Event:
        return self._match_events.setdefault(match_id, asyncio.Event())

    def notify_match(self, match_id: str) -> None:
        self.match_event(match_id).set()

    async def cancel_match(self, match_id: str) -> None:
        task = self._match_tasks.pop(match_id, None)
        if task and not task.done() and task is not asyncio.current_task():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        self._match_events.pop(match_id, None)

    async def cancel_for_round(self, round_id: str) -> None:
        task = self._tasks.pop(round_id, None)
        if task and not task.done() and task is not asyncio.current_task():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    async def cancel_all(self) -> None:
        current_task = asyncio.current_task()
        tasks = [
            task
            for task in list(self._tasks.values()) + list(self._match_tasks.values())
            if not task.done() and task is not current_task
        ]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._tasks.clear()
        self._match_tasks.clear()
        self._match_events.clear()


round_timers = RoundTimerRegistry()


def _log_match_stage(
    event_name: str,
    room_id: str,
    match_id: str,
    round_number: int,
    **details: Any,
) -> None:
    logger.info(
        "%s %s",
        event_name,
        json.dumps(
            {
                "room_id": room_id,
                "match_id": match_id,
                "round_number": round_number,
                "timestamp": utc_now().isoformat(),
                **details,
            },
            separators=(",", ":"),
            sort_keys=True,
        ),
    )


def build_joining_url(room_id: str) -> str:
    settings = get_settings()
    base = settings.public_app_url.rstrip("/")
    if settings.environment.lower() in {"production", "prod"}:
        if not base.lower().startswith("https://"):
            raise HTTPException(status_code=500, detail="PUBLIC_APP_URL must use HTTPS in production.")
        if "localhost" in base.lower() or "127.0.0.1" in base.lower():
            raise HTTPException(status_code=500, detail="PUBLIC_APP_URL cannot use localhost in production.")
    return f"{base}/join/{room_id}"


async def broadcast_leaderboard(
    match: Match,
    leaderboard: List[dict],
    round_id: Optional[str] = None,
    round_summary: Optional[dict] = None,
    include_personal_standings: bool = False,
) -> None:
    """Keep the live player feed limited to five rows; only authenticated hosts get all rows."""
    event_data = {"leaderboard": leaderboard}
    if round_summary is not None:
        event_data["round_summary"] = round_summary
    public_data = {**event_data, "leaderboard": leaderboard if match.status == "FINISHED" else leaderboard[:5]}

    await ws_manager.broadcast_room(
        match.room_id,
        build_ws_event(
            "leaderboard_updated", match.room_id, match.id, round_id=round_id, data=event_data
        ),
        target_roles={"host"},
    )
    await ws_manager.broadcast_room(
        match.room_id,
        build_ws_event(
            "leaderboard_updated", match.room_id, match.id, round_id=round_id, data=public_data
        ),
        target_roles={"player", "arena"},
    )
    if include_personal_standings:
        for entry in leaderboard:
            await ws_manager.send_to_player(
                match.room_id,
                entry["match_player_id"],
                build_ws_event(
                    "personal_standing",
                    match.room_id,
                    match.id,
                    round_id=round_id,
                    player_id=entry["match_player_id"],
                    data={
                        "cumulative_score": entry["cumulative_score"],
                        "rank": entry["rank"],
                    },
                ),
            )


async def _get_match_by_room(db: AsyncSession, raw_room_id: str) -> Match:
    try:
        room_id = validate_room_id(raw_room_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room not found.") from exc

    res = await db.execute(select(Match).where(Match.room_id == room_id))
    match = res.scalar_one_or_none()
    if match is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room not found.")
    if ensure_utc(match.expires_at) < utc_now() and match.status != "FINISHED":
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Room has expired.")
    return match


async def verify_host_for_match(db: AsyncSession, match: Match, raw_token: str) -> HostSession:
    if not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Host token required.")
    res = await db.execute(
        select(HostSession).where(
            HostSession.match_id == match.id,
            HostSession.revoked_at.is_(None),
        )
    )
    sessions = res.scalars().all()
    now = utc_now()
    for hs in sessions:
        if ensure_utc(hs.expires_at) >= now and verify_host_token(raw_token, hs.token_hash):
            return hs
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid or expired host credentials.")


async def authenticate_player_for_match(
    db: AsyncSession, match: Match, signed_token: str
) -> MatchPlayer:
    session_id = verify_player_session_signature(signed_token, match.id)
    if not session_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid player session.")
    res = await db.execute(
        select(MatchPlayer).where(
            MatchPlayer.match_id == match.id,
            MatchPlayer.session_id == session_id,
        )
    )
    mp = res.scalar_one_or_none()
    if mp is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Player session not found.")
    return mp


async def create_room(db: AsyncSession, duration_minutes: int = 3) -> dict:
    settings = get_settings()
    if not 1 <= duration_minutes <= 120:
        raise HTTPException(status_code=422, detail="Match duration must be between 1 and 120 minutes.")
    now = utc_now()
    expires_at = now + timedelta(seconds=settings.room_ttl_seconds)

    room_id = ""
    for _ in range(10):
        candidate = generate_room_id()
        existing = await db.execute(select(Match.id).where(Match.room_id == candidate))
        if existing.scalar_one_or_none() is None:
            room_id = candidate
            break
    if not room_id:
        raise HTTPException(status_code=500, detail="Could not allocate a unique room ID.")

    raw_host_token, token_hash = generate_host_token()
    match = Match(
        room_id=room_id,
        status="LOBBY",
        current_round=0,
        duration_minutes=duration_minutes,
        created_at=now,
        expires_at=expires_at,
    )
    db.add(match)
    await db.flush()

    host_session = HostSession(
        match_id=match.id,
        token_hash=token_hash,
        created_at=now,
        expires_at=expires_at,
    )
    db.add(host_session)
    await db.flush()

    match.host_session_id = host_session.id
    db.add(
        MatchEvent(
            match_id=match.id,
            event_type="room_created",
            event_payload={"room_id": room_id, "duration_minutes": duration_minutes},
        )
    )
    await db.commit()

    joining_url = build_joining_url(room_id)
    await redis_manager.set_room_state(
        room_id,
        {
            "match_id": match.id,
            "room_id": room_id,
            "status": match.status,
            "duration_minutes": match.duration_minutes,
            "current_round": 0,
        },
        ttl_seconds=settings.room_ttl_seconds,
    )

    return {
        "match_id": match.id,
        "room_id": room_id,
        "host_session_id": host_session.id,
        "host_token": raw_host_token,
        "joining_url": joining_url,
        "qr_url": f"/api/rooms/{room_id}/qr",
        "duration_minutes": match.duration_minutes,
        "status": match.status,
        "created_at": match.created_at,
    }


async def join_room(db: AsyncSession, raw_room_id: str, raw_username: str) -> dict:
    settings = get_settings()
    match = await _get_match_by_room(db, raw_room_id)
    if match.status == "FINISHED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This competition has already finished.",
        )

    try:
        clean_name = sanitize_username(raw_username, max_length=settings.max_username_length)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    norm_name = normalize_username(clean_name)
    dup_res = await db.execute(
        select(MatchPlayer.id).where(
            MatchPlayer.match_id == match.id,
            MatchPlayer.normalized_name == norm_name,
        )
    )
    if dup_res.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username is already taken in this room. Please choose another.",
        )

    now = utc_now()
    player = Player(display_name=clean_name, created_at=now)
    db.add(player)
    await db.flush()

    session_id = generate_player_session_token()
    mp = MatchPlayer(
        match_id=match.id,
        player_id=player.id,
        display_name=clean_name,
        normalized_name=norm_name,
        session_id=session_id,
        cumulative_score=0,
        connection_status="CONNECTED",
        joined_at=now,
        last_seen_at=now,
    )
    db.add(mp)
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Username is already taken in this room.",
        ) from exc

    # Check if a round is currently in progress -> late joiner waits for next round
    active_round_res = await db.execute(
        select(Round).where(
            Round.match_id == match.id,
            Round.status.in_(["PREPARING", "COUNTDOWN", "ACTIVE"]),
        )
    )
    active_round = active_round_res.scalar_one_or_none()
    waiting_for_next = active_round is not None
    eligible_current = not waiting_for_next

    db.add(
        MatchEvent(
            match_id=match.id,
            round_id=active_round.id if active_round else None,
            player_id=mp.id,
            event_type="player_joined",
            event_payload={"username": clean_name, "waiting_for_next_round": waiting_for_next},
        )
    )
    await db.commit()

    signed_token = sign_player_session(session_id, match.id)
    await redis_manager.set_player_session(
        session_id,
        {"match_id": match.id, "room_id": match.room_id, "match_player_id": mp.id, "username": clean_name},
        ttl_seconds=settings.room_ttl_seconds,
    )

    leaderboard = await compute_leaderboard(db, match)
    await redis_manager.update_leaderboard_cache(match.room_id, leaderboard, settings.room_ttl_seconds)

    await ws_manager.broadcast_room(
        match.room_id,
        build_ws_event(
            "player_joined",
            match.room_id,
            match.id,
            player_id=mp.id,
            data={
                "match_player_id": mp.id,
                "username": clean_name,
                "total_participants": len(leaderboard),
                "waiting_for_next_round": waiting_for_next,
            },
        ),
    )
    await ws_manager.broadcast_room(
        match.room_id,
        build_ws_event(
            "lobby_updated",
            match.room_id,
            match.id,
            data={
                "total_participants": len(leaderboard),
                "connected_participants": sum(1 for p in leaderboard if p["connection_status"] == "CONNECTED"),
                "match_status": match.status,
            },
        ),
    )
    await broadcast_leaderboard(match, leaderboard)

    return {
        "match_id": match.id,
        "room_id": match.room_id,
        "match_player_id": mp.id,
        "player_id": player.id,
        "username": clean_name,
        "session_token": signed_token,
        "cumulative_score": mp.cumulative_score,
        "match_status": match.status,
        "current_round": match.current_round,
        "eligible_for_current_round": eligible_current,
        "waiting_for_next_round": waiting_for_next,
    }


async def start_match(db: AsyncSession, raw_room_id: str, host_token: str) -> dict:
    match = await _get_match_by_room(db, raw_room_id)
    _log_match_stage(
        "HOST_START_MATCH_REQUEST_RECEIVED",
        match.room_id,
        match.id,
        match.current_round,
        match_status=match.status,
    )
    locked_match = await db.execute(select(Match).where(Match.id == match.id).with_for_update())
    match = locked_match.scalar_one()
    await verify_host_for_match(db, match, host_token)

    if match.status != "LOBBY":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Match has already started or finished.")

    now = utc_now()
    match.status = "IN_PROGRESS"
    match.started_at = now
    match.deadline_at = now + timedelta(minutes=match.duration_minutes)
    _log_match_stage(
        "MATCH_STATUS_CHANGED_TO_IN_PROGRESS",
        match.room_id,
        match.id,
        match.current_round,
        started_at=now.isoformat(),
    )
    _log_match_stage(
        "MATCH_DEADLINE_INITIALIZED",
        match.room_id,
        match.id,
        match.current_round,
        deadline_at=match.deadline_at.isoformat(),
        duration_minutes=match.duration_minutes,
    )
    db.add(
        MatchEvent(
            match_id=match.id,
            event_type="match_started",
            event_payload={
                "started_at": now.isoformat(),
                "deadline_at": match.deadline_at.isoformat(),
                "duration_minutes": match.duration_minutes,
            },
        )
    )
    await db.commit()

    await ws_manager.broadcast_room(
        match.room_id,
        build_ws_event(
            "match_started",
            match.room_id,
            match.id,
            data={
                "status": "IN_PROGRESS",
                "started_at": now.isoformat(),
                "deadline_at": match.deadline_at.isoformat(),
                "deadline_epoch_ms": round(to_epoch_ms(match.deadline_at), 2),
                "duration_minutes": match.duration_minutes,
            },
        ),
    )
    task = asyncio.create_task(
        _coordinate_match_lifecycle(
            session_factory=db_session.AsyncSessionLocal,
            match_id=match.id,
            room_id=match.room_id,
        )
    )
    round_timers.register_match(match.id, task)
    _log_match_stage(
        "MATCH_ROUND_SCHEDULER_REGISTERED",
        match.room_id,
        match.id,
        match.current_round,
        registered=round_timers.has_match_task(match.id),
    )
    _log_match_stage(
        "HOST_START_MATCH_SERVICE_RETURNING",
        match.room_id,
        match.id,
        match.current_round,
    )
    return {
        "room_id": match.room_id,
        "status": match.status,
        "started_at": now.isoformat(),
        "deadline_at": match.deadline_at.isoformat(),
        "duration_minutes": match.duration_minutes,
    }


async def start_first_round(db: AsyncSession, raw_room_id: str, host_token: str) -> dict:
    return await start_next_round(
        db,
        raw_room_id,
        host_token,
        session_factory=db_session.AsyncSessionLocal,
        countdown_seconds=0,
        first_round_only=True,
    )


async def start_next_round(
    db: AsyncSession,
    raw_room_id: str,
    host_token: str,
    session_factory: async_sessionmaker[AsyncSession],
    countdown_seconds: Optional[int] = None,
    duration_seconds: Optional[int] = None,
    automatic: bool = False,
    first_round_only: bool = False,
) -> dict:
    settings = get_settings()
    match = await _get_match_by_room(db, raw_room_id)
    locked_match = await db.execute(
        select(Match).where(Match.id == match.id).with_for_update()
    )
    match = locked_match.scalar_one()
    if not automatic:
        await verify_host_for_match(db, match, host_token)

    if match.status != "IN_PROGRESS":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The match is not accepting new rounds.")
    if first_round_only and match.current_round != 0:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Round 1 has already been started.")
    if match.deadline_at is None or ensure_utc(match.deadline_at) <= utc_now():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The match deadline has passed.")
    _log_match_stage(
        "MATCH_STATE_VALIDATED",
        match.room_id,
        match.id,
        match.current_round + 1,
        match_status=match.status,
        deadline_at=ensure_utc(match.deadline_at).isoformat(),
        automatic=automatic,
    )

    existing_active = await db.execute(
        select(Round).where(
            Round.match_id == match.id,
            Round.status.in_(["PREPARING", "COUNTDOWN", "ACTIVE"]),
        )
    )
    if existing_active.scalar_one_or_none() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A round is already in progress.")

    players_res = await db.execute(
        select(MatchPlayer).where(MatchPlayer.match_id == match.id).order_by(MatchPlayer.joined_at)
    )
    players = players_res.scalars().all()
    eligible_ids = [p.id for p in players]

    _log_match_stage(
        "ROUND_INITIALIZATION_CALLED",
        match.room_id,
        match.id,
        match.current_round + 1,
        automatic=automatic,
    )
    if match.current_round == 0:
        _log_match_stage(
            "ROUND_1_INITIALIZATION_STARTED",
            match.room_id,
            match.id,
            1,
            deadline_at=ensure_utc(match.deadline_at).isoformat(),
        )

    puzzle = generate_round_puzzle(
        min_number=settings.grid_min_number,
        max_number=settings.grid_max_number,
    )
    _log_match_stage(
        "ROUND_1_DATA_GENERATED" if match.current_round == 0 else "ROUND_DATA_GENERATED",
        match.room_id,
        match.id,
        match.current_round + 1,
        button_count=len(puzzle.buttons),
    )

    now = utc_now()
    time_remaining = (ensure_utc(match.deadline_at) - now).total_seconds()
    if time_remaining < 1:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Not enough match time remains for another round.")
    cd_sec = settings.round_countdown_seconds if countdown_seconds is None else max(0, countdown_seconds)
    dur_sec = settings.round_duration_seconds if duration_seconds is None else max(1, duration_seconds)
    if automatic:
        cd_sec = min(cd_sec, max(0.0, time_remaining - 1.0))
    scheduled_start = now + timedelta(seconds=cd_sec)
    reaction_deadline = min(
        scheduled_start + timedelta(seconds=dur_sec),
        ensure_utc(match.deadline_at),
    )
    next_round_num = match.current_round + 1
    initial_status = "ACTIVE" if cd_sec == 0 else "COUNTDOWN"

    rnd = Round(
        match_id=match.id,
        round_number=next_round_num,
        target_button_id=puzzle.target_button.button_id,
        target_number=puzzle.target_button.number,
        target_colour=puzzle.target_button.colour,
        grid_data=puzzle.grid_dicts(),
        eligible_player_ids=eligible_ids,
        scheduled_start_at=scheduled_start,
        reaction_deadline=reaction_deadline,
        status=initial_status,
        started_at=now if cd_sec == 0 else None,
    )
    db.add(rnd)
    await db.flush()

    for btn in puzzle.buttons:
        db.add(
            RoundButton(
                round_id=rnd.id,
                button_id=btn.button_id,
                number=btn.number,
                colour=btn.colour,
                grid_position=btn.position,
                row_number=btn.row,
                column_number=btn.column,
            )
        )

    match.current_round = next_round_num
    db.add(
        MatchEvent(
            match_id=match.id,
            round_id=rnd.id,
            event_type="round_created",
            event_payload={
                "round_number": next_round_num,
                "eligible_count": len(eligible_ids),
                "scheduled_start_at": scheduled_start.isoformat(),
                "reaction_deadline": reaction_deadline.isoformat(),
            },
        )
    )
    await db.commit()
    round_timers.notify_match(match.id)

    await redis_manager.set_round_eligibility(match.room_id, rnd.id, eligible_ids, settings.room_ttl_seconds)
    redis_state_saved = await redis_manager.set_room_state(
        match.room_id,
        {
            "match_id": match.id,
            "room_id": match.room_id,
            "status": match.status,
            "duration_minutes": match.duration_minutes,
            "deadline_at": ensure_utc(match.deadline_at).isoformat(),
            "current_round": next_round_num,
            "active_round_id": rnd.id,
            "round_status": initial_status,
        },
        ttl_seconds=settings.room_ttl_seconds,
    )
    _log_match_stage(
        "ROUND_STATE_SAVED",
        match.room_id,
        match.id,
        next_round_num,
        round_id=rnd.id,
        postgres_saved=True,
        redis_saved=redis_state_saved,
    )
    if next_round_num == 1:
        _log_match_stage(
            "ROUND_1_STATE_SAVED",
            match.room_id,
            match.id,
            next_round_num,
            postgres_saved=True,
            redis_saved=redis_state_saved,
            round_id=rnd.id,
        )

    prep_payload = {
        "round_id": rnd.id,
        "round_number": rnd.round_number,
        "duration_minutes": match.duration_minutes,
        "deadline_at": ensure_utc(match.deadline_at).isoformat(),
        "eligible_player_ids": eligible_ids,
        "eligible_count": len(eligible_ids),
        "countdown_seconds": cd_sec,
        "duration_seconds": dur_sec,
        "scheduled_start_at": scheduled_start.isoformat(),
        "scheduled_start_epoch_ms": round(to_epoch_ms(scheduled_start), 2),
        "reaction_deadline": reaction_deadline.isoformat(),
        "reaction_deadline_epoch_ms": round(to_epoch_ms(reaction_deadline), 2),
    }
    await ws_manager.broadcast_room(
        match.room_id,
        build_ws_event("round_preparing", match.room_id, match.id, round_id=rnd.id, data=prep_payload),
    )

    if cd_sec == 0:
        await _broadcast_round_started(match, rnd)
    else:
        await ws_manager.broadcast_room(
            match.room_id,
            build_ws_event("round_countdown", match.room_id, match.id, round_id=rnd.id, data=prep_payload),
        )

    # Launch background coordinator task for scheduled start & deadline finalization
    task = asyncio.create_task(
        _coordinate_round_lifecycle(
            session_factory=session_factory,
            match_id=match.id,
            room_id=match.room_id,
            round_id=rnd.id,
            round_number=rnd.round_number,
            scheduled_start=scheduled_start,
            reaction_deadline=reaction_deadline,
        )
    )
    round_timers.register(rnd.id, task)
    _log_match_stage(
        "ROUND_TIMER_SCHEDULER_REGISTERED",
        match.room_id,
        match.id,
        rnd.round_number,
        round_id=rnd.id,
        registered=round_timers.has_round_task(rnd.id),
    )

    return {
        "round_id": rnd.id,
        "round_number": rnd.round_number,
        "status": rnd.status,
        "target_number": rnd.target_number,
        "target_colour": rnd.target_colour,
        "scheduled_start_at": rnd.scheduled_start_at,
        "scheduled_start_epoch_ms": round(to_epoch_ms(scheduled_start), 2),
        "reaction_deadline": rnd.reaction_deadline,
        "reaction_deadline_epoch_ms": round(to_epoch_ms(reaction_deadline), 2),
        "eligible_player_ids": eligible_ids,
        "grid_data": rnd.grid_data,
    }


async def _broadcast_round_started(match: Match, rnd: Round) -> None:
    """Broadcast the shared 40-button grid and target at official scheduled start."""
    started_data = {
        "round_id": rnd.id,
        "round_number": rnd.round_number,
        "duration_minutes": match.duration_minutes,
        "deadline_at": ensure_utc(match.deadline_at).isoformat(),
        "deadline_epoch_ms": round(to_epoch_ms(match.deadline_at), 2),
        "target_number": rnd.target_number,
        "target_colour": rnd.target_colour,
        "grid_data": rnd.grid_data,
        "eligible_player_ids": rnd.eligible_player_ids,
        "scheduled_start_at": ensure_utc(rnd.scheduled_start_at).isoformat(),
        "scheduled_start_epoch_ms": round(to_epoch_ms(rnd.scheduled_start_at), 2),
        "reaction_deadline": ensure_utc(rnd.reaction_deadline).isoformat(),
        "reaction_deadline_epoch_ms": round(to_epoch_ms(rnd.reaction_deadline), 2),
    }
    await ws_manager.broadcast_room(
        match.room_id,
        build_ws_event("round_started", match.room_id, match.id, round_id=rnd.id, data=started_data),
    )
    _log_match_stage(
        "ROUND_START_BROADCAST",
        match.room_id,
        match.id,
        rnd.round_number,
        round_id=rnd.id,
        button_count=len(rnd.grid_data),
    )
    _log_match_stage(
        "ROUND_START_EVENT_BROADCAST",
        match.room_id,
        match.id,
        rnd.round_number,
        round_id=rnd.id,
        button_count=len(rnd.grid_data),
    )


async def _coordinate_round_lifecycle(
    session_factory: async_sessionmaker[AsyncSession],
    match_id: str,
    room_id: str,
    round_id: str,
    round_number: int,
    scheduled_start,
    reaction_deadline,
) -> None:
    _log_match_stage(
        "ROUND_TIMER_SCHEDULER_EXECUTING",
        room_id,
        match_id,
        round_number,
        round_id=round_id,
    )
    try:
        delay_to_start = (ensure_utc(scheduled_start) - utc_now()).total_seconds()
        if delay_to_start > 0:
            await asyncio.sleep(delay_to_start)

        async with session_factory() as db:
            res = await db.execute(select(Round).where(Round.id == round_id).with_for_update())
            rnd = res.scalar_one_or_none()
            m_res = await db.execute(select(Match).where(Match.id == match_id))
            match = m_res.scalar_one_or_none()
            if (
                rnd
                and match
                and rnd.status == "COUNTDOWN"
                and match.status == "IN_PROGRESS"
                and utc_now() < ensure_utc(match.deadline_at)
            ):
                rnd.status = "ACTIVE"
                rnd.started_at = utc_now()
                await db.commit()
                await _broadcast_round_started(match, rnd)

        delay_to_end = (ensure_utc(reaction_deadline) - utc_now()).total_seconds()
        if delay_to_end > 0:
            await asyncio.sleep(delay_to_end)

        async with session_factory() as db:
            await finalize_round(db, round_id)
    except asyncio.CancelledError:
        return
    except Exception as exc:
        _log_match_stage(
            "ROUND_LIFECYCLE_SCHEDULER_FAILED",
            room_id,
            match_id,
            round_number,
            round_id=round_id,
            error_type=type(exc).__name__,
        )
        logger.exception("Error in round lifecycle task for round %s: %s", round_id, exc)


async def _broadcast_match_timer(match: Match) -> None:
    if match.deadline_at is None:
        return
    await ws_manager.broadcast_room(
        match.room_id,
        build_ws_event(
            "match_timer",
            match.room_id,
            match.id,
            data={
                "deadline_at": ensure_utc(match.deadline_at).isoformat(),
                "deadline_epoch_ms": round(to_epoch_ms(match.deadline_at), 2),
                "duration_minutes": match.duration_minutes,
            },
        ),
    )


async def _coordinate_match_lifecycle(
    session_factory: async_sessionmaker[AsyncSession],
    match_id: str,
    room_id: str,
) -> None:
    previous_round = 0
    event = round_timers.match_event(match_id)
    scheduler_logged = False
    while True:
        try:
            event.clear()
            async with session_factory() as db:
                match_res = await db.execute(select(Match).where(Match.id == match_id))
                match = match_res.scalar_one_or_none()
                if match is None or match.status != "IN_PROGRESS":
                    return
                if match.deadline_at is None and match.started_at is not None:
                    match.deadline_at = ensure_utc(match.started_at) + timedelta(minutes=match.duration_minutes)
                    await db.commit()
                if match.deadline_at is None:
                    logger.error("In-progress match %s has no start time or deadline", match_id)
                    return
                deadline = ensure_utc(match.deadline_at)
                current_round = match.current_round
                if not scheduler_logged:
                    _log_match_stage(
                        "MATCH_ROUND_SCHEDULER_EXECUTING",
                        room_id,
                        match_id,
                        current_round,
                    )
                    scheduler_logged = True
                active_res = await db.execute(
                    select(Round).where(
                        Round.match_id == match.id,
                        Round.status.in_(["PREPARING", "COUNTDOWN", "ACTIVE"]),
                    )
                )
                active_round = active_res.scalar_one_or_none()

            now = utc_now()
            if now >= deadline:
                if active_round:
                    async with session_factory() as db:
                        await finalize_round(db, active_round.id)
                async with session_factory() as db:
                    await end_match(db, room_id, "", automatic=True)
                return

            if active_round:
                if not round_timers.has_round_task(active_round.id):
                    round_timers.register(
                        active_round.id,
                        asyncio.create_task(
                            _coordinate_round_lifecycle(
                                session_factory=session_factory,
                                match_id=match_id,
                                room_id=room_id,
                                round_id=active_round.id,
                                round_number=active_round.round_number,
                                scheduled_start=active_round.scheduled_start_at,
                                reaction_deadline=active_round.reaction_deadline,
                            )
                        ),
                    )
                timeout = min(5.0, max(0.1, (deadline - now).total_seconds()))
                try:
                    await asyncio.wait_for(event.wait(), timeout=timeout)
                except asyncio.TimeoutError:
                    async with session_factory() as db:
                        match_res = await db.execute(select(Match).where(Match.id == match_id))
                        current_match = match_res.scalar_one_or_none()
                        if current_match and current_match.status == "IN_PROGRESS":
                            await _broadcast_match_timer(current_match)
                continue

            if current_round == 0:
                timeout = min(5.0, max(0.1, (deadline - now).total_seconds()))
                try:
                    await asyncio.wait_for(event.wait(), timeout=timeout)
                except asyncio.TimeoutError:
                    async with session_factory() as db:
                        match_res = await db.execute(select(Match).where(Match.id == match_id))
                        current_match = match_res.scalar_one_or_none()
                        if current_match and current_match.status == "IN_PROGRESS":
                            await _broadcast_match_timer(current_match)
                continue

            if current_round > previous_round:
                previous_round = current_round
                transition = get_settings().round_transition_seconds
                _log_match_stage(
                    "NEXT_ROUND_SCHEDULED",
                    room_id,
                    match_id,
                    current_round + 1,
                    previous_round=current_round,
                    transition_seconds=transition,
                )
                await asyncio.sleep(min(transition, max(0.0, (deadline - now).total_seconds())))
                _log_match_stage(
                    "NEXT_ROUND_TASK_STARTED",
                    room_id,
                    match_id,
                    current_round + 1,
                    transition_seconds=transition,
                )
                continue

            _log_match_stage(
                "MATCH_STATE_VALIDATED",
                room_id,
                match_id,
                current_round + 1,
                match_status="IN_PROGRESS",
                deadline_at=deadline.isoformat(),
            )
            _log_match_stage(
                "NEXT_ROUND_TASK_EXECUTED",
                room_id,
                match_id,
                current_round + 1,
            )
            try:
                async with session_factory() as db:
                    await start_next_round(
                        db,
                        room_id,
                        "",
                        session_factory=session_factory,
                        automatic=True,
                    )
            except HTTPException as exc:
                if exc.status_code != status.HTTP_409_CONFLICT:
                    raise
                await asyncio.sleep(0.1)
        except asyncio.CancelledError:
            return
        except Exception as exc:
            _log_match_stage(
                "NEXT_ROUND_FAILED",
                room_id,
                match_id,
                previous_round + 1,
                error_type=type(exc).__name__,
            )
            logger.exception(
                "Automatic next-round scheduler failed for room %s match %s",
                room_id,
                match_id,
            )
            await asyncio.sleep(1)


async def resume_active_matches(session_factory: async_sessionmaker[AsyncSession]) -> None:
    """Resume persisted deadlines after a backend restart without creating database tick records."""
    async with session_factory() as db:
        result = await db.execute(select(Match).where(Match.status.in_(["IN_PROGRESS", "FINISHING"])))
        matches = result.scalars().all()
    for match in matches:
        if match.status == "FINISHING":
            async with session_factory() as db:
                await end_match(db, match.room_id, "", automatic=True, resume_finishing=True)
            continue
        round_timers.register_match(
            match.id,
            asyncio.create_task(
                _coordinate_match_lifecycle(
                    session_factory=session_factory,
                    match_id=match.id,
                    room_id=match.room_id,
                )
            ),
        )


async def submit_answer(
    db: AsyncSession,
    raw_room_id: str,
    player_token: str,
    round_id: str,
    button_id: Optional[str],
    client_reaction_ms: Optional[float] = None,
    client_event_timestamp: Optional[float] = None,
    clock_offset_ms: Optional[float] = None,
    force_false_start: bool = False,
) -> dict:
    match = await _get_match_by_room(db, raw_room_id)
    if match.status != "IN_PROGRESS":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The match is not accepting answers.")

    mp = await authenticate_player_for_match(db, match, player_token)
    rnd_res = await db.execute(
        select(Round).where(Round.id == round_id, Round.match_id == match.id)
    )
    rnd = rnd_res.scalar_one_or_none()
    if rnd is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Round not found for this room.")

    if rnd.status in ("COMPLETED", "CANCELLED"):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This round has already ended.")

    if mp.id not in (rnd.eligible_player_ids or []):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You joined after this round began and will participate starting next round.",
        )

    existing_res = await db.execute(
        select(PlayerRoundResult).where(
            PlayerRoundResult.round_id == rnd.id,
            PlayerRoundResult.match_player_id == mp.id,
        )
    )
    if existing_res.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="You have already submitted your attempt for this round.",
        )

    server_now = utc_now()
    scheduled_start = ensure_utc(rnd.scheduled_start_at)
    deadline = ensure_utc(rnd.reaction_deadline)
    server_elapsed_ms = (server_now - scheduled_start).total_seconds() * 1000.0
    round_duration_ms = max(1000.0, (deadline - scheduled_start).total_seconds() * 1000.0)

    is_false_start = force_false_start or rnd.status in ("PREPARING", "COUNTDOWN")
    selected_button: Optional[dict] = None
    if not is_false_start:
        if not button_id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="button_id is required.")
        btn_map = {b["button_id"]: b for b in rnd.grid_data}
        selected_button = btn_map.get(button_id)
        if selected_button is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid button ID for this round.")

    timing = validate_submission_timing(
        server_elapsed_ms=server_elapsed_ms,
        round_duration_ms=round_duration_ms,
        client_reaction_ms=client_reaction_ms,
    )
    if is_false_start or timing.is_false_start:
        result_status = "FALSE_START"
        points = FALSE_START_PENALTY
        effective_rt = timing.effective_reaction_ms
    elif timing.is_expired:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Reaction deadline has expired.")
    else:
        effective_rt = timing.effective_reaction_ms if timing.effective_reaction_ms is not None else max(0.0, server_elapsed_ms)
        if selected_button is not None and selected_button["button_id"] == rnd.target_button_id:
            result_status = "CORRECT"
            points = calculate_correct_points(effective_rt)
        else:
            result_status = "WRONG"
            points = WRONG_ANSWER_PENALTY

    new_score = apply_score_floor(mp.cumulative_score, points)
    mp.cumulative_score = new_score
    mp.last_seen_at = server_now

    attempt = PlayerRoundResult(
        round_id=rnd.id,
        match_player_id=mp.id,
        selected_button_id=selected_button["button_id"] if selected_button else None,
        selected_number=selected_button["number"] if selected_button else None,
        selected_colour=selected_button["colour"] if selected_button else None,
        reaction_time_ms=effective_rt,
        points=points,
        result_status=result_status,
        client_event_timestamp=client_event_timestamp,
        server_received_timestamp=server_now,
        clock_offset_ms=clock_offset_ms,
        submitted_at=server_now,
    )
    db.add(attempt)
    db.add(
        MatchEvent(
            match_id=match.id,
            round_id=rnd.id,
            player_id=mp.id,
            event_type=f"submission_{result_status.lower()}",
            event_payload={
                "selected_button_id": attempt.selected_button_id,
                "reaction_time_ms": effective_rt,
                "points": points,
                "timing_note": timing.plausibility_note,
            },
        )
    )
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate submission rejected.",
        ) from exc

    leaderboard = await compute_leaderboard(db, match)
    rank = next((e["rank"] for e in leaderboard if e["match_player_id"] == mp.id), 1)
    await redis_manager.update_leaderboard_cache(match.room_id, leaderboard, get_settings().room_ttl_seconds)

    personal_payload = {
        "round_id": rnd.id,
        "round_number": rnd.round_number,
        "match_player_id": mp.id,
        "result_status": result_status,
        "points": points,
        "cumulative_score": new_score,
        "rank": rank,
        "reaction_time_ms": effective_rt,
        "target_button_id": rnd.target_button_id,
        "target_number": rnd.target_number,
        "target_colour": rnd.target_colour,
        "selected_button_id": attempt.selected_button_id,
        "selected_number": attempt.selected_number,
        "selected_colour": attempt.selected_colour,
    }

    if result_status == "FALSE_START":
        await ws_manager.send_to_player(
            match.room_id,
            mp.id,
            build_ws_event("false_start_recorded", match.room_id, match.id, round_id=rnd.id, player_id=mp.id, data=personal_payload),
        )
    else:
        await ws_manager.send_to_player(
            match.room_id,
            mp.id,
            build_ws_event("answer_accepted", match.room_id, match.id, round_id=rnd.id, player_id=mp.id, data=personal_payload),
        )
    await ws_manager.send_to_player(
        match.room_id,
        mp.id,
        build_ws_event("player_result", match.room_id, match.id, round_id=rnd.id, player_id=mp.id, data=personal_payload),
    )

    round_stats = await build_round_summary(db, rnd, include_target=True)
    round_stats["scheduled_start_at"] = ensure_utc(rnd.scheduled_start_at).isoformat()
    round_stats["reaction_deadline"] = ensure_utc(rnd.reaction_deadline).isoformat()
    await broadcast_leaderboard(match, leaderboard, round_id=rnd.id, round_summary=round_stats)

    # Auto-finalize round if all eligible players have responded
    eligible_count = len(rnd.eligible_player_ids or [])
    if eligible_count > 0 and round_stats["submitted_count"] >= eligible_count:
        await finalize_round(db, rnd.id)

    return personal_payload


async def finalize_round(db: AsyncSession, round_id: str) -> Optional[dict]:
    lock = round_timers.get_lock(round_id)
    async with lock:
        rnd_res = await db.execute(select(Round).where(Round.id == round_id).with_for_update())
        rnd = rnd_res.scalar_one_or_none()
        if rnd is None or rnd.status in ("COMPLETED", "CANCELLED"):
            return None

        m_res = await db.execute(select(Match).where(Match.id == rnd.match_id))
        match = m_res.scalar_one_or_none()
        if match is None:
            return None

        existing_res = await db.execute(
            select(PlayerRoundResult.match_player_id).where(PlayerRoundResult.round_id == rnd.id)
        )
        submitted_ids = set(existing_res.scalars().all())
        now = utc_now()

        for mp_id in rnd.eligible_player_ids or []:
            if mp_id not in submitted_ids:
                db.add(
                    PlayerRoundResult(
                        round_id=rnd.id,
                        match_player_id=mp_id,
                        selected_button_id=None,
                        selected_number=None,
                        selected_colour=None,
                        reaction_time_ms=None,
                        points=NO_RESPONSE_POINTS,
                        result_status="NO_RESPONSE",
                        submitted_at=now,
                    )
                )

        rnd.status = "COMPLETED"
        rnd.ended_at = now
        db.add(
            MatchEvent(
                match_id=match.id,
                round_id=rnd.id,
                event_type="round_completed",
                event_payload={"round_number": rnd.round_number},
            )
        )
        await db.commit()
        _log_match_stage(
            "ROUND_COMPLETED",
            match.room_id,
            match.id,
            rnd.round_number,
            round_id=rnd.id,
            completed_at=now.isoformat(),
        )
        await round_timers.cancel_for_round(rnd.id)

        leaderboard = await compute_leaderboard(db, match)
        await redis_manager.update_leaderboard_cache(match.room_id, leaderboard, get_settings().room_ttl_seconds)
        round_details = await build_round_detailed_results(db, rnd)

        await ws_manager.broadcast_room(
            match.room_id,
            build_ws_event(
                "round_results",
                match.room_id,
                match.id,
                round_id=rnd.id,
                data=round_details,
            ),
            target_roles={"host"},
        )
        await broadcast_leaderboard(
            match,
            leaderboard,
            round_id=rnd.id,
            round_summary=round_details["summary"],
            include_personal_standings=True,
        )
        entries_by_id = {entry["match_player_id"]: entry for entry in leaderboard}
        for result in round_details["player_results"]:
            if result["result_status"] != "NO_RESPONSE":
                continue
            standing = entries_by_id[result["match_player_id"]]
            await ws_manager.send_to_player(
                match.room_id,
                result["match_player_id"],
                build_ws_event(
                    "player_result",
                    match.room_id,
                    match.id,
                    round_id=rnd.id,
                    player_id=result["match_player_id"],
                    data={
                        "round_id": rnd.id,
                        "round_number": rnd.round_number,
                        "result_status": "NO_RESPONSE",
                        "points": 0,
                        "cumulative_score": standing["cumulative_score"],
                        "rank": standing["rank"],
                        "reaction_time_ms": None,
                        "target_button_id": rnd.target_button_id,
                        "target_number": rnd.target_number,
                        "target_colour": rnd.target_colour,
                        "selected_button_id": None,
                        "selected_number": None,
                        "selected_colour": None,
                    },
                ),
            )
        round_timers.notify_match(match.id)
        return round_details


async def end_match(
    db: AsyncSession,
    raw_room_id: str,
    host_token: str,
    automatic: bool = False,
    resume_finishing: bool = False,
) -> dict:
    match = await _get_match_by_room(db, raw_room_id)
    if not automatic:
        await verify_host_for_match(db, match, host_token)

    if match.status == "FINISHED":
        return await get_match_results(db, match.room_id)
    if match.status == "FINISHING":
        if not resume_finishing:
            if automatic:
                return {"room_id": match.room_id, "status": "FINISHING"}
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The match is already being finalized.")
        now = ensure_utc(match.finished_at) if match.finished_at else utc_now()
    else:
        locked_match = await db.execute(select(Match).where(Match.id == match.id).with_for_update())
        match = locked_match.scalar_one()
        if match.status == "FINISHED":
            return await get_match_results(db, match.room_id)
        if match.status == "FINISHING":
            if not resume_finishing:
                if automatic:
                    return {"room_id": match.room_id, "status": "FINISHING"}
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The match is already being finalized.")
            now = ensure_utc(match.finished_at) if match.finished_at else utc_now()
        else:
            now = utc_now()
            match.status = "FINISHING"
            match.finished_at = now
            await db.commit()

    # A host stop finalizes an active round now; a countdown that has not begun is cancelled.
    active_rounds_res = await db.execute(
        select(Round).where(
            Round.match_id == match.id,
            Round.status.in_(["WAITING", "PREPARING", "COUNTDOWN", "ACTIVE"]),
        )
    )
    active_rounds = active_rounds_res.scalars().all()
    for rnd in active_rounds:
        if rnd.status == "ACTIVE" or ensure_utc(rnd.scheduled_start_at) <= now:
            await finalize_round(db, rnd.id)
        else:
            await round_timers.cancel_for_round(rnd.id)
            rnd.status = "CANCELLED"
            rnd.ended_at = now

    await db.flush()

    # Recompute cumulative scores deterministically from COMPLETED rounds only
    await _recalculate_scores_from_completed_rounds(db, match.id)

    match.status = "FINISHED"
    db.add(MatchEvent(match_id=match.id, event_type="match_finished", event_payload={"finished_at": now.isoformat()}))
    await db.commit()

    results = await get_match_results(db, match.room_id)
    await redis_manager.update_leaderboard_cache(match.room_id, results["leaderboard"], get_settings().room_ttl_seconds)
    await redis_manager.set_room_state(
        match.room_id,
        {
            "match_id": match.id,
            "room_id": match.room_id,
            "status": "FINISHED",
            "duration_minutes": match.duration_minutes,
            "deadline_at": match.deadline_at.isoformat() if match.deadline_at else None,
            "current_round": match.current_round,
        },
        ttl_seconds=get_settings().room_ttl_seconds,
    )

    await ws_manager.broadcast_room(
        match.room_id,
        build_ws_event("match_finished", match.room_id, match.id, data=results),
    )
    await broadcast_leaderboard(match, results["leaderboard"])
    await round_timers.cancel_match(match.id)
    return results


async def _recalculate_scores_from_completed_rounds(db: AsyncSession, match_id: str) -> None:
    players_res = await db.execute(select(MatchPlayer).where(MatchPlayer.match_id == match_id))
    players = {p.id: p for p in players_res.scalars().all()}
    for p in players.values():
        p.cumulative_score = 0

    completed_res = await db.execute(
        select(PlayerRoundResult, Round.round_number)
        .join(Round, PlayerRoundResult.round_id == Round.id)
        .where(Round.match_id == match_id, Round.status == "COMPLETED")
        .order_by(Round.round_number.asc())
    )
    for res_row, _ in completed_res.all():
        mp = players.get(res_row.match_player_id)
        if mp:
            mp.cumulative_score = apply_score_floor(mp.cumulative_score, res_row.points)


async def compute_leaderboard(db: AsyncSession, match: Match) -> List[dict]:
    players_res = await db.execute(select(MatchPlayer).where(MatchPlayer.match_id == match.id))
    players = players_res.scalars().all()
    if not players:
        return []
    presence = await redis_manager.get_presence_states(
        match.room_id, [f"player:{player.id}" for player in players]
    )

    results_res = await db.execute(
        select(PlayerRoundResult, Round.round_number, Round.status)
        .join(Round, PlayerRoundResult.round_id == Round.id)
        .where(Round.match_id == match.id, Round.status != "CANCELLED")
        .order_by(Round.round_number.asc(), PlayerRoundResult.submitted_at.asc())
    )
    rows = results_res.all()

    by_player: Dict[str, List[Tuple[PlayerRoundResult, int, str]]] = {p.id: [] for p in players}
    for pr, rnum, rstatus in rows:
        if pr.match_player_id in by_player:
            by_player[pr.match_player_id].append((pr, rnum, rstatus))

    stats_list: List[LeaderboardPlayerStats] = []
    for mp in players:
        attempts = by_player.get(mp.id, [])
        valid_rts = [
            pr.reaction_time_ms
            for pr, _, _ in attempts
            if pr.result_status == "CORRECT" and pr.reaction_time_ms is not None
        ]
        latest_pr = attempts[-1][0] if attempts else None
        latest_rt = (
            latest_pr.reaction_time_ms
            if latest_pr and latest_pr.result_status in ("CORRECT", "WRONG")
            else None
        )
        completed_count = sum(1 for _, _, st in attempts if st == "COMPLETED")

        stats_list.append(
            LeaderboardPlayerStats(
                match_player_id=mp.id,
                username=mp.display_name,
                cumulative_score=mp.cumulative_score,
                latest_reaction_ms=round(latest_rt, 2) if latest_rt is not None else None,
                best_reaction_ms=round(min(valid_rts), 2) if valid_rts else None,
                average_reaction_ms=round(sum(valid_rts) / len(valid_rts), 2) if valid_rts else None,
                correct_count=sum(1 for pr, _, _ in attempts if pr.result_status == "CORRECT"),
                wrong_count=sum(1 for pr, _, _ in attempts if pr.result_status == "WRONG"),
                false_start_count=sum(1 for pr, _, _ in attempts if pr.result_status == "FALSE_START"),
                no_response_count=sum(1 for pr, _, _ in attempts if pr.result_status == "NO_RESPONSE"),
                completed_rounds=completed_count,
                connection_status=(
                    "CONNECTED"
                    if presence is not None and presence.get(f"player:{mp.id}", False)
                    else "DISCONNECTED"
                    if presence is not None
                    else mp.connection_status
                ),
                joined_at=ensure_utc(mp.joined_at),
                latest_points_delta=latest_pr.points if latest_pr else 0,
            )
        )

    ranked = rank_leaderboard(stats_list)
    return [entry.to_dict() for entry in ranked]


async def build_round_summary(db: AsyncSession, rnd: Round, include_target: bool = True) -> dict:
    res = await db.execute(select(PlayerRoundResult).where(PlayerRoundResult.round_id == rnd.id))
    attempts = res.scalars().all()
    valid_rts = [a.reaction_time_ms for a in attempts if a.result_status == "CORRECT" and a.reaction_time_ms is not None]
    points_list = [a.points for a in attempts]
    reveal_target = include_target or rnd.status in ("ACTIVE", "COMPLETED")
    return {
        "round_id": rnd.id,
        "round_number": rnd.round_number,
        "status": rnd.status,
        "target_button_id": rnd.target_button_id if rnd.status == "COMPLETED" else None,
        "target_number": rnd.target_number if reveal_target else None,
        "target_colour": rnd.target_colour if reveal_target else None,
        "scheduled_start_at": rnd.scheduled_start_at,
        "reaction_deadline": rnd.reaction_deadline,
        "eligible_count": len(rnd.eligible_player_ids or []),
        "submitted_count": len(attempts),
        "correct_count": sum(1 for a in attempts if a.result_status == "CORRECT"),
        "wrong_count": sum(1 for a in attempts if a.result_status == "WRONG"),
        "false_start_count": sum(1 for a in attempts if a.result_status == "FALSE_START"),
        "no_response_count": sum(1 for a in attempts if a.result_status == "NO_RESPONSE"),
        "fastest_reaction_ms": round(min(valid_rts), 2) if valid_rts else None,
        "average_reaction_ms": round(sum(valid_rts) / len(valid_rts), 2) if valid_rts else None,
        "highest_round_points": max(points_list) if points_list else None,
    }


async def build_round_detailed_results(db: AsyncSession, rnd: Round) -> dict:
    summary = await build_round_summary(db, rnd, include_target=True)
    summary["scheduled_start_at"] = ensure_utc(rnd.scheduled_start_at).isoformat()
    summary["reaction_deadline"] = ensure_utc(rnd.reaction_deadline).isoformat()
    res = await db.execute(
        select(PlayerRoundResult, MatchPlayer.display_name)
        .join(MatchPlayer, PlayerRoundResult.match_player_id == MatchPlayer.id)
        .where(PlayerRoundResult.round_id == rnd.id)
        .order_by(PlayerRoundResult.points.desc(), PlayerRoundResult.reaction_time_ms.asc())
    )
    player_breakdown = []
    for pr, uname in res.all():
        player_breakdown.append(
            {
                "match_player_id": pr.match_player_id,
                "username": uname,
                "result_status": pr.result_status,
                "points": pr.points,
                "reaction_time_ms": pr.reaction_time_ms,
                "selected_number": pr.selected_number,
                "selected_colour": pr.selected_colour,
            }
        )
    return {
        "summary": summary,
        "target_button_id": rnd.target_button_id,
        "target_number": rnd.target_number,
        "target_colour": rnd.target_colour,
        "player_results": player_breakdown,
    }


async def get_room_details(
    db: AsyncSession,
    raw_room_id: str,
    include_full_leaderboard: bool = False,
) -> dict:
    match = await _get_match_by_room(db, raw_room_id)
    leaderboard = await compute_leaderboard(db, match)
    total = len(leaderboard)
    connected = sum(1 for p in leaderboard if p["connection_status"] == "CONNECTED")

    rounds_res = await db.execute(
        select(Round).where(Round.match_id == match.id).order_by(Round.round_number.desc())
    )
    rounds = rounds_res.scalars().all()
    completed_rounds = sum(1 for r in rounds if r.status == "COMPLETED")
    active_rnd = next((r for r in rounds if r.status in ("PREPARING", "COUNTDOWN", "ACTIVE")), None)
    active_round_payload = None
    if active_rnd:
        active_round_payload = await build_round_summary(db, active_rnd, include_target=active_rnd.status == "ACTIVE")
        active_round_payload["scheduled_start_at"] = ensure_utc(active_rnd.scheduled_start_at).isoformat()
        active_round_payload["scheduled_start_epoch_ms"] = round(to_epoch_ms(active_rnd.scheduled_start_at), 2)
        active_round_payload["reaction_deadline"] = ensure_utc(active_rnd.reaction_deadline).isoformat()
        active_round_payload["reaction_deadline_epoch_ms"] = round(to_epoch_ms(active_rnd.reaction_deadline), 2)
        active_round_payload["eligible_player_ids"] = active_rnd.eligible_player_ids
        if active_rnd.status == "ACTIVE":
            active_round_payload["grid_data"] = active_rnd.grid_data

    return {
        "match_id": match.id,
        "room_id": match.room_id,
        "status": match.status,
        "duration_minutes": match.duration_minutes,
        "current_round": match.current_round,
        "completed_rounds": completed_rounds,
        "joining_url": build_joining_url(match.room_id),
        "qr_url": f"/api/rooms/{match.room_id}/qr",
        "total_participants": total,
        "connected_participants": connected,
        "disconnected_participants": total - connected,
        "created_at": match.created_at,
        "started_at": match.started_at,
        "deadline_at": match.deadline_at,
        "deadline_epoch_ms": round(to_epoch_ms(match.deadline_at), 2) if match.deadline_at else None,
        "finished_at": match.finished_at,
        "active_round": active_round_payload,
        "leaderboard": (
            leaderboard
            if include_full_leaderboard or match.status == "FINISHED"
            else leaderboard[:5]
        ),
    }


async def get_match_results(db: AsyncSession, raw_room_id: str) -> dict:
    match = await _get_match_by_room(db, raw_room_id)
    if match.status != "FINISHED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Final results are available after the match has finished.",
        )
    leaderboard = await compute_leaderboard(db, match)
    rounds_res = await db.execute(
        select(Round).where(Round.match_id == match.id, Round.status == "COMPLETED").order_by(Round.round_number.asc())
    )
    completed_rounds = rounds_res.scalars().all()
    round_summaries = []
    for rnd in completed_rounds:
        s = await build_round_summary(db, rnd, include_target=True)
        s["scheduled_start_at"] = ensure_utc(rnd.scheduled_start_at).isoformat()
        s["reaction_deadline"] = ensure_utc(rnd.reaction_deadline).isoformat()
        round_summaries.append(s)

    fastest_rt: Optional[float] = None
    fastest_player: Optional[str] = None
    for entry in leaderboard:
        if entry["best_reaction_ms"] is not None:
            if fastest_rt is None or entry["best_reaction_ms"] < fastest_rt:
                fastest_rt = entry["best_reaction_ms"]
                fastest_player = entry["username"]

    duration_seconds = None
    if match.started_at and match.finished_at:
        duration_seconds = round(
            (ensure_utc(match.finished_at) - ensure_utc(match.started_at)).total_seconds(), 2
        )

    return {
        "match_id": match.id,
        "room_id": match.room_id,
        "status": match.status,
        "total_rounds_completed": len(completed_rounds),
        "duration_minutes": match.duration_minutes,
        "started_at": ensure_utc(match.started_at).isoformat() if match.started_at else None,
        "finished_at": ensure_utc(match.finished_at).isoformat() if match.finished_at else None,
        "duration_seconds": duration_seconds,
        "fastest_reaction_ms": fastest_rt,
        "fastest_player": fastest_player,
        "champion": leaderboard[0] if leaderboard else None,
        "podium": leaderboard[:3],
        "leaderboard": leaderboard,
        "rounds": round_summaries,
    }


async def reconnect_actor(db: AsyncSession, raw_room_id: str, role: str, token: str) -> dict:
    match = await _get_match_by_room(db, raw_room_id)
    if role == "host":
        hs = await verify_host_for_match(db, match, token)
        details = await get_room_details(db, match.room_id, include_full_leaderboard=True)
        return {"role": "host", "host_session_id": hs.id, "room": details}

    mp = await authenticate_player_for_match(db, match, token)
    details = await get_room_details(db, match.room_id)

    personal_attempt = None
    if details["active_round"]:
        rnd_id = details["active_round"]["round_id"]
        pr_res = await db.execute(
            select(PlayerRoundResult).where(
                PlayerRoundResult.round_id == rnd_id,
                PlayerRoundResult.match_player_id == mp.id,
            )
        )
        pr = pr_res.scalar_one_or_none()
        if pr:
            personal_attempt = {
                "round_id": rnd_id,
                "result_status": pr.result_status,
                "points": pr.points,
                "reaction_time_ms": pr.reaction_time_ms,
                "selected_button_id": pr.selected_button_id,
                "selected_number": pr.selected_number,
                "selected_colour": pr.selected_colour,
            }

    full_leaderboard = await compute_leaderboard(db, match)
    own_rank = next(
        (entry["rank"] for entry in full_leaderboard if entry["match_player_id"] == mp.id),
        None,
    )
    return {
        "role": "player",
        "match_player_id": mp.id,
        "username": mp.display_name,
        "cumulative_score": mp.cumulative_score,
        "rank": own_rank,
        "personal_attempt": personal_attempt,
        "room": details,
    }
