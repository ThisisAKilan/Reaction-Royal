import { useCallback, useEffect, useRef } from 'react';
import { fetchRoomDetails, getWebSocketUrl, reconnectSession } from '../services/api';
import { useGameStore } from '../stores/useGameStore';
import { RoomDetails, WSEventEnvelope } from '../types/game';

interface UseRoomWebSocketOptions {
  roomId: string;
  role: 'host' | 'player' | 'arena';
  token?: string;
}

export function useRoomWebSocket({ roomId, role, token = '' }: UseRoomWebSocketOptions) {
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimerRef = useRef<number | null>(null);
  const intentionalCloseRef = useRef(false);

  const setRoom = useGameStore((s) => s.setRoom);
  const setActiveRound = useGameStore((s) => s.setActiveRound);
  const setLeaderboard = useGameStore((s) => s.setLeaderboard);
  const setLastRoundResults = useGameStore((s) => s.setLastRoundResults);
  const setPersonalResult = useGameStore((s) => s.setPersonalResult);
  const setPersonalStanding = useGameStore((s) => s.setPersonalStanding);
  const setMatchResults = useGameStore((s) => s.setMatchResults);
  const setWsConnected = useGameStore((s) => s.setWsConnected);
  const setErrorMessage = useGameStore((s) => s.setErrorMessage);

  function applyRoomSnapshot(snapshot: RoomDetails) {
    const current = useGameStore.getState().room;
    if (current?.match_id === snapshot.match_id) {
      const statusOrder: Record<string, number> = {
        LOBBY: 0,
        IN_PROGRESS: 1,
        FINISHING: 2,
        FINISHED: 3,
      };
      if (
        (statusOrder[snapshot.status] ?? 0) < (statusOrder[current.status] ?? 0) ||
        snapshot.current_round < current.current_round
      ) {
        return;
      }

      const roundOrder: Record<string, number> = {
        PREPARING: 0,
        COUNTDOWN: 1,
        ACTIVE: 2,
        COMPLETED: 3,
      };
      if (
        snapshot.status !== 'FINISHED' &&
        snapshot.current_round === current.current_round &&
        current.active_round &&
        (roundOrder[snapshot.active_round?.status ?? ''] ?? -1) <
          (roundOrder[current.active_round.status] ?? -1)
      ) {
        snapshot = { ...snapshot, active_round: current.active_round };
      }
    }
    setRoom(snapshot);
  }

  const sendEvent = useCallback((type: string, data: Record<string, unknown> = {}) => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type, data }));
      return true;
    }
    return false;
  }, []);

  useEffect(() => {
    if (!roomId) return;
    if (role !== 'arena' && !token) return;

    intentionalCloseRef.current = false;
    let attempt = 0;

    async function hydrateState() {
      try {
        if (role !== 'arena' && token) {
          const rec = await reconnectSession(roomId, role, token);
          applyRoomSnapshot(rec.room);
          if (role === 'player') {
            setPersonalStanding(rec.cumulative_score ?? 0, rec.rank ?? null);
          }
          if (rec.personal_attempt) {
            setPersonalResult(rec.personal_attempt);
          }
        } else {
          const details = await fetchRoomDetails(roomId);
          applyRoomSnapshot(details);
        }
      } catch (err: unknown) {
        const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
        if (detail) setErrorMessage(detail);
      }
    }

    function connect() {
      if (intentionalCloseRef.current) return;
      const url = getWebSocketUrl(roomId, role, token);
      const ws = new WebSocket(url);
      wsRef.current = ws;

      ws.onopen = () => {
        attempt = 0;
        setWsConnected(true);
        setErrorMessage(null);
        hydrateState();
      };

      ws.onmessage = (evt) => {
        try {
          const envelope = JSON.parse(evt.data) as WSEventEnvelope;
          const { type, data } = envelope;

          switch (type) {
            case 'player_joined':
            case 'player_left':
            case 'lobby_updated':
              if (data.room) {
                setRoom(data.room);
              } else {
                const current = useGameStore.getState().room;
                if (current) {
                  setRoom({
                    ...current,
                    total_participants: data.total_participants ?? current.total_participants,
                    connected_participants: data.connected_participants ?? current.connected_participants,
                    disconnected_participants:
                      (data.total_participants ?? current.total_participants) -
                      (data.connected_participants ?? current.connected_participants),
                    status:
                      current.status !== 'LOBBY' && data.match_status === 'LOBBY'
                        ? current.status
                        : data.match_status ?? current.status,
                  });
                }
              }
              break;

            case 'match_started': {
              const current = useGameStore.getState().room;
              if (current) {
                setRoom({
                  ...current,
                  status: 'IN_PROGRESS',
                  started_at: data.started_at,
                  deadline_at: data.deadline_at,
                  deadline_epoch_ms: data.deadline_epoch_ms,
                  duration_minutes: data.duration_minutes ?? current.duration_minutes,
                });
              } else {
                void hydrateState();
              }
              break;
            }

            case 'match_timer': {
              const current = useGameStore.getState().room;
              if (current) {
                setRoom({
                  ...current,
                  deadline_at: data.deadline_at,
                  deadline_epoch_ms: data.deadline_epoch_ms,
                });
              }
              break;
            }

            case 'round_preparing':
            case 'round_countdown': {
              setPersonalResult(null);
              setLastRoundResults(null);
              const nextRound = {
                round_id: data.round_id,
                round_number: data.round_number,
                status: 'COUNTDOWN',
                scheduled_start_at: data.scheduled_start_at,
                scheduled_start_epoch_ms: data.scheduled_start_epoch_ms,
                reaction_deadline: data.reaction_deadline,
                reaction_deadline_epoch_ms: data.reaction_deadline_epoch_ms,
                eligible_player_ids: data.eligible_player_ids,
                eligible_count: data.eligible_count,
              };
              setActiveRound(nextRound);
              const current = useGameStore.getState().room;
              if (current) {
                setRoom({
                  ...current,
                  status: 'IN_PROGRESS',
                  current_round: data.round_number,
                  active_round: nextRound,
                });
              } else {
                void hydrateState();
              }
              break;
            }

            case 'round_started': {
              const startedRound = {
                round_id: data.round_id,
                round_number: data.round_number,
                status: 'ACTIVE',
                target_number: data.target_number,
                target_colour: data.target_colour,
                grid_data: data.grid_data,
                eligible_player_ids: data.eligible_player_ids,
                scheduled_start_at: data.scheduled_start_at,
                scheduled_start_epoch_ms: data.scheduled_start_epoch_ms,
                reaction_deadline: data.reaction_deadline,
                reaction_deadline_epoch_ms: data.reaction_deadline_epoch_ms,
              };
              setActiveRound(startedRound);
              const current = useGameStore.getState().room;
              if (current) {
                setRoom({
                  ...current,
                  status: 'IN_PROGRESS',
                  current_round: data.round_number,
                  active_round: startedRound,
                });
              } else {
                void hydrateState();
              }
              break;
            }

            case 'answer_accepted':
            case 'false_start_recorded':
            case 'player_result':
              setPersonalResult(data as never);
              if (typeof data.cumulative_score === 'number') {
                setPersonalStanding(data.cumulative_score, data.rank ?? null);
              }
              break;

            case 'personal_standing':
              setPersonalStanding(data.cumulative_score, data.rank ?? null);
              break;

            case 'answer_rejected':
            case 'error':
              setErrorMessage(data.detail || 'Action could not be processed.');
              break;

            case 'round_results': {
              setLastRoundResults(data as never);
              setActiveRound(data.summary);
              const current = useGameStore.getState().room;
              if (current) {
                setRoom({
                  ...current,
                  completed_rounds: (current.completed_rounds || 0) + 1,
                  active_round: data.summary,
                });
              }
              break;
            }

            case 'leaderboard_updated':
              if (Array.isArray(data.leaderboard)) {
                setLeaderboard(data.leaderboard);
                const playerId = useGameStore.getState().playerAuth?.matchPlayerId;
                const standing = data.leaderboard.find((entry: { match_player_id: string }) =>
                  entry.match_player_id === playerId
                );
                if (standing) {
                  setPersonalStanding(standing.cumulative_score, standing.rank);
                }
              }
              if (data.round_summary) {
                const existing = useGameStore.getState().activeRound;
                setActiveRound({ ...(existing || {}), ...data.round_summary });
              }
              break;

            case 'match_finished': {
              setMatchResults(data as never);
              if (Array.isArray(data.leaderboard)) {
                setLeaderboard(data.leaderboard);
              }
              const current = useGameStore.getState().room;
              if (current) {
                setRoom({
                  ...current,
                  status: 'FINISHED',
                  finished_at: data.finished_at,
                  active_round: null,
                  leaderboard: data.leaderboard || current.leaderboard,
                });
              }
              break;
            }

            case 'pong':
              break;
          }
        } catch {
          // Ignore malformed message
        }
      };

      ws.onclose = () => {
        setWsConnected(false);
        if (!intentionalCloseRef.current) {
          const delay = Math.min(8000, 800 * Math.pow(1.6, attempt));
          attempt += 1;
          reconnectTimerRef.current = window.setTimeout(connect, delay);
        }
      };
    }

    connect();
    void hydrateState();
    const heartbeat = window.setInterval(() => {
      sendEvent('ping', { client_sent_ms: Date.now() });
    }, 15000);

    return () => {
      intentionalCloseRef.current = true;
      window.clearInterval(heartbeat);
      if (reconnectTimerRef.current !== null) {
        window.clearTimeout(reconnectTimerRef.current);
      }
      if (wsRef.current) {
        wsRef.current.close();
      }
    };
  }, [
    roomId,
    role,
    token,
    sendEvent,
    setRoom,
    setActiveRound,
    setLeaderboard,
    setLastRoundResults,
    setPersonalResult,
    setPersonalStanding,
    setMatchResults,
    setWsConnected,
    setErrorMessage,
  ]);

  return { sendEvent };
}
