import { useEffect, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { AlertTriangle, CheckCircle2, Clock, Trophy, XCircle } from 'lucide-react';
import { LeaderboardTable } from '../components/LeaderboardTable';
import { MatchCountdown } from '../components/MatchCountdown';
import { StatusBadge } from '../components/StatusBadge';
import { TargetCard } from '../components/TargetCard';
import { FortyButtonGrid } from '../components/FortyButtonGrid';
import { useRoomWebSocket } from '../hooks/useRoomWebSocket';
import { MainLayout } from '../layouts/MainLayout';
import { apiClient } from '../services/api';
import { useGameStore } from '../stores/useGameStore';
import { PuzzleButton } from '../types/game';
import { formatMs } from '../utils/format';

export function PlayerGamePage() {
  const { roomId = '' } = useParams();
  const navigate = useNavigate();

  const room = useGameStore((s) => s.room);
  const activeRound = useGameStore((s) => s.activeRound);
  const leaderboard = useGameStore((s) => s.leaderboard);
  const personalResult = useGameStore((s) => s.personalResult);
  const personalScore = useGameStore((s) => s.personalScore);
  const personalRank = useGameStore((s) => s.personalRank);
  const clockOffsetMs = useGameStore((s) => s.clockOffsetMs);
  const wsConnected = useGameStore((s) => s.wsConnected);
  const errorMessage = useGameStore((s) => s.errorMessage);
  const setErrorMessage = useGameStore((s) => s.setErrorMessage);
  const setPersonalResult = useGameStore((s) => s.setPersonalResult);
  const setPersonalStanding = useGameStore((s) => s.setPersonalStanding);
  const playerAuth = useGameStore((s) => s.playerAuth);

  const validAuth = playerAuth && playerAuth.roomId === roomId ? playerAuth : null;
  const { sendEvent } = useRoomWebSocket({
    roomId,
    role: 'player',
    token: validAuth?.sessionToken || '',
  });

  const [nowMs, setNowMs] = useState(() => Date.now());
  const [selectedButtonId, setSelectedButtonId] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const roundRevealPerfRef = useRef<number | null>(null);
  const activeRoundIdRef = useRef<string | null>(null);

  useEffect(() => {
    const id = window.setInterval(() => setNowMs(Date.now()), 100);
    return () => window.clearInterval(id);
  }, []);

  useEffect(() => {
    if (!activeRound) {
      activeRoundIdRef.current = null;
      roundRevealPerfRef.current = null;
      setSelectedButtonId(null);
      setSubmitting(false);
      return;
    }
    if (activeRound.round_id !== activeRoundIdRef.current) {
      activeRoundIdRef.current = activeRound.round_id;
      roundRevealPerfRef.current = null;
      setSelectedButtonId(null);
      setSubmitting(false);
    }
    if (activeRound.status === 'ACTIVE' && roundRevealPerfRef.current === null) {
      roundRevealPerfRef.current = performance.now();
    }
  }, [activeRound]);

  if (!validAuth) {
    return (
      <MainLayout maxWidthClass="max-w-lg">
        <div className="neon-card rounded-3xl p-6 text-center space-y-4 mt-8">
          <h1 className="font-display text-2xl font-bold text-white">Join Room First</h1>
          <p className="text-sm text-slate-300">
            Enter a username to join room <span className="font-mono text-cyan-300">{roomId}</span>.
          </p>
          <button
            type="button"
            onClick={() => navigate(`/join/${encodeURIComponent(roomId)}`)}
            className="rounded-xl bg-purple-600 hover:bg-purple-500 px-5 py-2.5 text-sm font-bold text-white"
          >
            Go to Join Page
          </button>
        </div>
      </MainLayout>
    );
  }

  const selfEntry = leaderboard.find((e) => e.match_player_id === validAuth.matchPlayerId);
  const currentScore = selfEntry?.cumulative_score ?? personalScore ?? personalResult?.cumulative_score ?? 0;
  const currentRank = selfEntry?.rank ?? personalRank ?? personalResult?.rank;

  const syncedNowMs = nowMs + clockOffsetMs;
  const countdownRemaining =
    activeRound?.scheduled_start_epoch_ms
      ? Math.max(0, (activeRound.scheduled_start_epoch_ms - syncedNowMs) / 1000)
      : null;
  const deadlineRemaining =
    activeRound?.reaction_deadline_epoch_ms
      ? Math.max(0, (activeRound.reaction_deadline_epoch_ms - syncedNowMs) / 1000)
      : null;

  const isEligible =
    !activeRound ||
    !activeRound.eligible_player_ids ||
    activeRound.eligible_player_ids.includes(validAuth.matchPlayerId);

  const hasResultForActiveRound =
    !!personalResult && (!activeRound || personalResult.round_id === activeRound.round_id);

  async function handleFalseStartTap() {
    if (!activeRound || submitting || hasResultForActiveRound || !isEligible) return;
    setSubmitting(true);
    const clientReactionMs =
      activeRound.scheduled_start_epoch_ms
        ? syncedNowMs - activeRound.scheduled_start_epoch_ms
        : -500;
    const sent = sendEvent('false_start', {
      round_id: activeRound.round_id,
      client_reaction_ms: Math.min(-50, Math.round(clientReactionMs)),
      client_event_timestamp: Date.now(),
      clock_offset_ms: clockOffsetMs,
    });
    if (!sent) {
      try {
        const { data } = await apiClient.post(
          `/api/rooms/${encodeURIComponent(roomId)}/rounds/submit`,
          {
            round_id: activeRound.round_id,
            button_id: '',
            client_reaction_ms: Math.min(-50, Math.round(clientReactionMs)),
          },
          { headers: { 'X-Player-Token': validAuth!.sessionToken } }
        );
        setPersonalResult(data);
        setPersonalStanding(data.cumulative_score, data.rank ?? null);
      } catch {
        setSubmitting(false);
      }
    }
  }

  async function handleSelectButton(button: PuzzleButton) {
    if (!activeRound || submitting || hasResultForActiveRound || !isEligible) return;
    if (activeRound.status !== 'ACTIVE') return;

    setSubmitting(true);
    setSelectedButtonId(button.button_id);

    const revealPerf = roundRevealPerfRef.current ?? performance.now();
    const clientReactionMs = Math.max(1, Math.round((performance.now() - revealPerf) * 100) / 100);

    const payload = {
      round_id: activeRound.round_id,
      button_id: button.button_id,
      client_reaction_ms: clientReactionMs,
      client_event_timestamp: Date.now(),
      clock_offset_ms: clockOffsetMs,
    };

    const sent = sendEvent('submit_answer', payload);
    if (!sent) {
      try {
        const { data } = await apiClient.post(
          `/api/rooms/${encodeURIComponent(roomId)}/rounds/submit`,
          payload,
          { headers: { 'X-Player-Token': validAuth!.sessionToken } }
        );
        setPersonalResult(data);
        setPersonalStanding(data.cumulative_score, data.rank ?? null);
      } catch (err: unknown) {
        const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
        setErrorMessage(detail || 'Submission failed.');
        setSubmitting(false);
      }
    }
  }

  return (
    <MainLayout
      maxWidthClass="max-w-4xl"
      brandTo={`/player/${encodeURIComponent(roomId)}`}
      headerRight={
        <div className="flex items-center gap-2 sm:gap-3">
          <div className="text-right leading-tight">
            <div className="text-xs font-bold text-white truncate max-w-[110px]">{validAuth.username}</div>
            <div className="text-[11px] font-mono text-cyan-300">
              {currentScore} pts {currentRank ? `• #${currentRank}` : ''}
            </div>
          </div>
          <StatusBadge connected={wsConnected} />
        </div>
      }
    >
      <div className="space-y-4">
        {errorMessage && (
          <div className="rounded-xl border border-rose-500/40 bg-rose-500/15 px-4 py-2.5 text-sm text-rose-200 flex justify-between items-center">
            <span>{errorMessage}</span>
            <button type="button" onClick={() => setErrorMessage(null)} className="text-xs underline ml-2">
              Close
            </button>
          </div>
        )}

        {room?.status === 'IN_PROGRESS' && (
          <div className="flex items-center justify-between gap-3">
            <span className="text-xs font-semibold text-slate-300">
              Round {activeRound?.round_number ?? room.current_round}
            </span>
            <MatchCountdown compact />
          </div>
        )}

        {/* Match Finished Banner */}
        {room?.status === 'FINISHED' && (
          <div className="neon-card rounded-3xl p-6 text-center space-y-4 border-amber-400/50">
            <Trophy className="h-12 w-12 text-amber-300 mx-auto" />
            <h1 className="font-display text-3xl font-extrabold text-white">Competition Finished!</h1>
            <p className="text-sm text-slate-300">
              Final Score: <span className="font-mono font-bold text-cyan-300">{currentScore} pts</span>
              {currentRank ? ` • Final Rank #${currentRank}` : ''}
            </p>
            <button
              type="button"
              onClick={() => navigate(`/results/${encodeURIComponent(roomId)}`)}
              className="rounded-xl bg-amber-400 hover:bg-amber-300 px-6 py-3 text-sm font-extrabold text-slate-950"
            >
              View Champion & Full Results
            </button>
          </div>
        )}

        {/* Lobby Waiting Screen */}
        {room?.status === 'LOBBY' && (
          <div className="neon-card rounded-3xl p-6 text-center space-y-4">
            <div className="text-xs font-bold uppercase tracking-widest text-purple-300">
              Room {roomId} • Lobby
            </div>
            <h1 className="font-display text-2xl sm:text-3xl font-extrabold text-white">
              Welcome, {validAuth.username}!
            </h1>
            <p className="text-sm text-slate-300">
              Waiting for the host to start the competition. Keep this screen open.
            </p>
            <div className="inline-flex items-center gap-2 rounded-full bg-slate-900 border border-slate-700 px-4 py-2 text-sm font-mono text-cyan-300">
              {room.total_participants} player{room.total_participants === 1 ? '' : 's'} in lobby
            </div>
          </div>
        )}

        {/* Late Joiner Waiting for Next Round */}
        {room?.status === 'IN_PROGRESS' && activeRound && !isEligible && (
          <div className="neon-card rounded-3xl p-6 text-center space-y-3 border-amber-400/40">
            <Clock className="h-10 w-10 text-amber-300 mx-auto" />
            <h2 className="font-display text-xl font-bold text-white">
              Round {activeRound.round_number} in Progress
            </h2>
            <p className="text-sm text-slate-300">
              You joined mid-round. You start with <strong>0 points</strong> and will enter automatically next round.
            </p>
          </div>
        )}

        {/* Between Rounds Waiting */}
        {room?.status === 'IN_PROGRESS' &&
          (!activeRound || activeRound.status === 'COMPLETED') &&
          !hasResultForActiveRound && (
            <div className="neon-card rounded-3xl p-6 text-center space-y-2">
              <div className="flex items-center justify-between gap-3">
                <div className="text-xs font-bold uppercase tracking-widest text-cyan-300">
                  {room.current_round === 0 ? 'Match ready' : `Round ${room.current_round} complete`}
                </div>
              </div>
              <h2 className="font-display text-2xl font-bold text-white">
                {room.current_round === 0 ? 'Waiting for Host to Start Round 1' : 'Waiting for Next Round'}
              </h2>
              <p className="text-sm text-slate-300">
                {room.current_round === 0
                  ? 'The host will start the first round. All following rounds start automatically.'
                  : 'The next round starts automatically.'}
              </p>
            </div>
          )}

        {/* Countdown Screen (Tap early = False Start) */}
        {room?.status === 'IN_PROGRESS' &&
          activeRound &&
          isEligible &&
          (activeRound.status === 'COUNTDOWN' || activeRound.status === 'PREPARING') &&
          !hasResultForActiveRound && (
            <div className="space-y-4">
              <TargetCard revealed={false} countdownSecondsLeft={countdownRemaining} />
              <button
                type="button"
                onClick={handleFalseStartTap}
                disabled={submitting}
                className="touch-tile w-full rounded-3xl border-2 border-dashed border-rose-400/40 bg-rose-500/5 py-16 text-center hover:bg-rose-500/10 transition"
              >
                <div className="font-display text-xl sm:text-2xl font-bold text-slate-200">
                  HOLD STEADY...
                </div>
                <div className="text-xs sm:text-sm text-rose-300 mt-1">
                  Tapping before the target appears causes a -25 pt FALSE START
                </div>
              </button>
            </div>
          )}

        {/* Active 40-Button Visual Search Gameplay */}
        {room?.status === 'IN_PROGRESS' &&
          activeRound &&
          isEligible &&
          activeRound.status === 'ACTIVE' &&
          !hasResultForActiveRound && (
            <div className="space-y-3 sm:space-y-4">
              <div className="flex items-center justify-between text-xs sm:text-sm font-semibold text-slate-300 px-1">
                <span>
                  Round <strong className="text-white">{activeRound.round_number}</strong>
                </span>
                <span className="font-mono text-cyan-300">
                  {deadlineRemaining !== null ? `${deadlineRemaining.toFixed(1)}s left` : ''}
                </span>
              </div>

              <TargetCard
                targetNumber={activeRound.target_number}
                targetColour={activeRound.target_colour}
                revealed={true}
              />

              {activeRound.grid_data && (
                <FortyButtonGrid
                  buttons={activeRound.grid_data}
                  disabled={submitting || hasResultForActiveRound}
                  selectedButtonId={selectedButtonId}
                  onSelectButton={handleSelectButton}
                />
              )}
            </div>
          )}

        {/* Personal Round Result & Waiting Screen */}
        {hasResultForActiveRound && personalResult && (
          <div
            data-testid="personal-result-card"
            className={`neon-card rounded-3xl p-5 sm:p-6 space-y-4 border-2 ${
              personalResult.result_status === 'CORRECT'
                ? 'border-emerald-400/60'
                : personalResult.result_status === 'FALSE_START'
                ? 'border-amber-400/60'
                : 'border-rose-400/60'
            }`}
          >
            <div className="flex items-center justify-between flex-wrap gap-3">
              <div className="flex items-center gap-2.5">
                {personalResult.result_status === 'CORRECT' ? (
                  <CheckCircle2 className="h-8 w-8 text-emerald-400" />
                ) : personalResult.result_status === 'FALSE_START' ? (
                  <AlertTriangle className="h-8 w-8 text-amber-400" />
                ) : (
                  <XCircle className="h-8 w-8 text-rose-400" />
                )}
                <div>
                  <div className="font-display text-2xl font-extrabold text-white">
                    {personalResult.result_status === 'CORRECT'
                      ? 'CORRECT!'
                      : personalResult.result_status === 'FALSE_START'
                      ? 'FALSE START!'
                      : personalResult.result_status === 'NO_RESPONSE'
                      ? 'TIME EXPIRED'
                      : 'WRONG ANSWER'}
                  </div>
                  <div className="text-xs text-slate-300">
                    Next round starts automatically...
                  </div>
                </div>
              </div>

              <div className="text-right">
                <div
                  className={`font-mono text-2xl font-black ${
                    personalResult.points > 0
                      ? 'text-emerald-400'
                      : personalResult.points < 0
                      ? 'text-rose-400'
                      : 'text-slate-300'
                  }`}
                >
                  {personalResult.points > 0 ? `+${personalResult.points}` : personalResult.points} pts
                </div>
                <div className="text-xs font-mono text-slate-300">
                  Reaction: {formatMs(personalResult.reaction_time_ms)}
                </div>
              </div>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
              <div className="rounded-xl bg-slate-900/80 border border-slate-800 p-3">
                <div className="text-slate-400">Target</div>
                <div className="font-mono font-bold text-white mt-0.5">
                  {personalResult.target_colour || '—'} {personalResult.target_number ?? ''}
                </div>
              </div>
              <div className="rounded-xl bg-slate-900/80 border border-slate-800 p-3">
                <div className="text-slate-400">Your Tap</div>
                <div className="font-mono font-bold text-white mt-0.5">
                  {personalResult.selected_colour
                    ? `${personalResult.selected_colour} ${personalResult.selected_number}`
                    : 'None'}
                </div>
              </div>
              <div className="rounded-xl bg-slate-900/80 border border-slate-800 p-3">
                <div className="text-slate-400">Cumulative Score</div>
                <div className="font-mono font-bold text-cyan-300 mt-0.5">{currentScore}</div>
              </div>
              <div className="rounded-xl bg-slate-900/80 border border-slate-800 p-3">
                <div className="text-slate-400">Current Rank</div>
                <div className="font-mono font-bold text-amber-300 mt-0.5">
                  {currentRank ? `#${currentRank}` : '—'}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Shared Live Leaderboard */}
        <LeaderboardTable
          entries={leaderboard}
          currentPlayerId={validAuth.matchPlayerId}
          compact={true}
          showSearch={false}
          pageSize={10}
          title={room?.status === 'FINISHED' ? 'Final Leaderboard' : 'Top 5 Leaderboard'}
        />
      </div>
    </MainLayout>
  );
}
