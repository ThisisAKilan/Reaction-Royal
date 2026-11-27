import { useEffect, useState } from 'react';
import { Navigate, useNavigate, useParams } from 'react-router-dom';
import {
  Check,
  Copy,
  Download,
  ExternalLink,
  Flag,
  Maximize2,
  Play,
  Share2,
  Trophy,
  Users,
} from 'lucide-react';
import { LeaderboardTable } from '../components/LeaderboardTable';
import { MatchCountdown } from '../components/MatchCountdown';
import { QRModal } from '../components/QRModal';
import { RoundStatsPanel } from '../components/RoundStatsPanel';
import { StatusBadge } from '../components/StatusBadge';
import { useRoomWebSocket } from '../hooks/useRoomWebSocket';
import { MainLayout } from '../layouts/MainLayout';
import {
  endMatch,
  fetchRoomDetails,
  getQrImageUrl,
  reconnectSession,
  startFirstRound,
  startMatch,
} from '../services/api';
import { useGameStore } from '../stores/useGameStore';
import { exportLeaderboardCsv } from '../utils/format';

export function HostDashboardPage() {
  const { roomId = '' } = useParams();
  const navigate = useNavigate();

  const room = useGameStore((s) => s.room);
  const activeRound = useGameStore((s) => s.activeRound);
  const leaderboard = useGameStore((s) => s.leaderboard);
  const lastRoundResults = useGameStore((s) => s.lastRoundResults);
  const wsConnected = useGameStore((s) => s.wsConnected);
  const errorMessage = useGameStore((s) => s.errorMessage);
  const setErrorMessage = useGameStore((s) => s.setErrorMessage);
  const setRoom = useGameStore((s) => s.setRoom);
  const hostAuth = useGameStore((s) => s.hostAuth);
  const playerAuth = useGameStore((s) => s.playerAuth);

  const hostToken = hostAuth?.roomId === roomId ? hostAuth.hostToken : '';
  const [hostAccess, setHostAccess] = useState<'checking' | 'authorized' | 'denied'>(
    hostToken ? 'checking' : 'denied'
  );
  const effectiveHostAccess = hostToken ? hostAccess : 'denied';

  useEffect(() => {
    let active = true;
    if (!hostToken) {
      setHostAccess('denied');
      return () => {
        active = false;
      };
    }

    setHostAccess('checking');
    reconnectSession(roomId, 'host', hostToken)
      .then((session) => {
        if (session.role !== 'host' || session.room?.room_id !== roomId) {
          throw new Error('Host authorization does not match this room.');
        }
        if (active) {
          setRoom(session.room);
          setHostAccess('authorized');
        }
      })
      .catch(() => {
        if (active) setHostAccess('denied');
      });

    return () => {
      active = false;
    };
  }, [hostToken, roomId, setRoom]);

  useRoomWebSocket({
    roomId,
    role: 'host',
    token: effectiveHostAccess === 'authorized' ? hostToken : '',
  });

  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const [qrModalOpen, setQrModalOpen] = useState(false);

  const joiningUrl = room?.joining_url || `${window.location.origin}/join/${roomId}`;
  const qrUrl = getQrImageUrl(roomId);

  async function handleCopyUrl() {
    try {
      await navigator.clipboard.writeText(joiningUrl);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      setErrorMessage('Could not copy URL automatically; please copy it manually.');
    }
  }

  async function handleShareUrl() {
    if (navigator.share) {
      try {
        await navigator.share({
          title: `Join Reaction Royale (${roomId})`,
          text: 'Scan or open this link to join Reaction Royale!',
          url: joiningUrl,
        });
      } catch {
        // User dismissed share sheet
      }
    } else {
      handleCopyUrl();
    }
  }

  async function runHostAction(actionName: string, fn: () => Promise<unknown>) {
    if (!hostToken || busyAction) return;
    setBusyAction(actionName);
    setErrorMessage(null);
    try {
      await fn();
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setErrorMessage(detail || `Failed to execute ${actionName}.`);
    } finally {
      setBusyAction(null);
    }
  }

  async function handleStartMatch() {
    const started = await startMatch(roomId, hostToken);
    const currentRoom = useGameStore.getState().room;
    if (currentRoom?.room_id === roomId) {
      setRoom({
        ...currentRoom,
        status: started.status,
        started_at: started.started_at,
        deadline_at: started.deadline_at,
        deadline_epoch_ms: Date.parse(started.deadline_at),
        duration_minutes: started.duration_minutes,
      });
    }
  }

  async function handleStartFirstRound() {
    await startFirstRound(roomId, hostToken);
    setRoom(await fetchRoomDetails(roomId, hostToken));
  }

  if (effectiveHostAccess === 'checking') {
    return (
      <MainLayout maxWidthClass="max-w-xl">
        <div className="neon-card rounded-3xl p-6 text-center mt-8 text-slate-300">
          Verifying host authorization...
        </div>
      </MainLayout>
    );
  }

  if (effectiveHostAccess === 'denied') {
    if (playerAuth?.roomId === roomId) {
      return <Navigate to={`/player/${encodeURIComponent(roomId)}`} replace />;
    }
    return (
      <MainLayout maxWidthClass="max-w-xl">
        <div className="neon-card rounded-3xl p-6 text-center space-y-4 mt-8">
          <h1 className="font-display text-2xl font-bold text-white">Access Denied</h1>
          <p className="text-sm text-slate-300">
            A valid host session for room <span className="font-mono text-cyan-300">{roomId}</span> is required.
          </p>
          <button
            type="button"
            onClick={() => navigate('/')}
            className="rounded-xl bg-purple-600 hover:bg-purple-500 px-5 py-2.5 text-sm font-bold text-white"
          >
            Return Home
          </button>
        </div>
      </MainLayout>
    );
  }

  return (
    <MainLayout
      headerRight={
        <div className="flex items-center gap-2">
          <StatusBadge connected={wsConnected} />
          <a
            href={`/arena/${encodeURIComponent(roomId)}`}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 rounded-xl border border-cyan-400/40 bg-cyan-500/15 px-3 py-1.5 text-xs font-bold text-cyan-200 hover:bg-cyan-500/25"
          >
            <ExternalLink className="h-3.5 w-3.5" />
            Arena Display
          </a>
        </div>
      }
    >
      <div className="space-y-5">
        {errorMessage && (
          <div className="rounded-xl border border-rose-500/40 bg-rose-500/15 px-4 py-3 text-sm text-rose-200 flex justify-between items-center">
            <span>{errorMessage}</span>
            <button type="button" onClick={() => setErrorMessage(null)} className="text-xs underline ml-3">
              Dismiss
            </button>
          </div>
        )}

        {/* Top Row: Room Info + QR + Controls */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          {/* QR & Joining Card */}
          <div className="lg:col-span-5 neon-card rounded-2xl p-5 flex flex-col sm:flex-row gap-4 items-center">
            <div className="shrink-0 rounded-2xl bg-white p-2.5 shadow-lg">
              <img
                src={qrUrl}
                alt={`Join QR for ${roomId}`}
                className="h-36 w-36 object-contain"
              />
            </div>

            <div className="flex-1 min-w-0 space-y-2.5 w-full">
              <div>
                <div className="text-[11px] font-bold uppercase tracking-widest text-cyan-300">Room ID</div>
                <div className="font-mono text-2xl font-extrabold text-white tracking-wide">{roomId}</div>
              </div>
              <div className="rounded-lg bg-slate-900/90 border border-slate-800 px-2.5 py-1.5 text-xs font-mono text-slate-300 truncate">
                {joiningUrl}
              </div>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={handleCopyUrl}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/80 hover:bg-slate-700 px-2.5 py-1.5 text-xs font-semibold text-white"
                >
                  {copied ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
                  {copied ? 'Copied' : 'Copy URL'}
                </button>
                <button
                  type="button"
                  onClick={handleShareUrl}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/80 hover:bg-slate-700 px-2.5 py-1.5 text-xs font-semibold text-white"
                >
                  <Share2 className="h-3.5 w-3.5" />
                  Share
                </button>
                <a
                  href={qrUrl}
                  download={`reaction-royale-${roomId}.png`}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-800/80 hover:bg-slate-700 px-2.5 py-1.5 text-xs font-semibold text-white"
                >
                  <Download className="h-3.5 w-3.5" />
                  PNG
                </a>
                <button
                  type="button"
                  onClick={() => setQrModalOpen(true)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-purple-400/40 bg-purple-500/20 hover:bg-purple-500/30 px-2.5 py-1.5 text-xs font-semibold text-purple-200"
                >
                  <Maximize2 className="h-3.5 w-3.5" />
                  Full Screen
                </button>
              </div>
            </div>
          </div>

          {/* Match Overview & Controls */}
          <div className="lg:col-span-7 neon-card rounded-2xl p-5 flex flex-col justify-between gap-4">
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div className="rounded-xl bg-slate-900/80 border border-slate-800 p-3">
                <div className="text-[11px] uppercase tracking-wider text-slate-400">Match Status</div>
                <div className="font-display text-lg font-bold text-cyan-300 mt-0.5">
                  {room?.status || 'LOADING'}
                </div>
              </div>
              <div className="rounded-xl bg-slate-900/80 border border-slate-800 p-3">
                <div className="text-[11px] uppercase tracking-wider text-slate-400">Round</div>
                <div className="font-mono text-lg font-bold text-white mt-0.5">
                  {room?.current_round ?? 0} played
                </div>
              </div>
              <div className="rounded-xl bg-slate-900/80 border border-slate-800 p-3">
                <div className="text-[11px] uppercase tracking-wider text-slate-400 flex items-center gap-1">
                  <Users className="h-3.5 w-3.5" /> Players
                </div>
                <div className="font-mono text-lg font-bold text-emerald-300 mt-0.5">
                  {room?.connected_participants ?? 0}
                  <span className="text-xs text-slate-400"> / {room?.total_participants ?? 0}</span>
                </div>
              </div>
              <div className="rounded-xl bg-slate-900/80 border border-slate-800 p-3">
                <div className="text-[11px] uppercase tracking-wider text-slate-400">Disconnected</div>
                <div className="font-mono text-lg font-bold text-slate-300 mt-0.5">
                  {room?.disconnected_participants ?? 0}
                </div>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <MatchCountdown />
              {room?.status === 'LOBBY' && (
                <button
                  type="button"
                  disabled={!!busyAction}
                  onClick={() => runHostAction('start_match', handleStartMatch)}
                  className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-emerald-500 to-cyan-500 px-5 py-3 text-sm font-extrabold text-slate-950 shadow-lg hover:brightness-110 disabled:opacity-50"
                >
                  <Play className="h-4 w-4" />
                  {busyAction === 'start_match' ? 'Starting...' : 'START MATCH'}
                </button>
              )}

              {room?.status === 'LOBBY' && (
                <div className="rounded-xl border border-slate-700 bg-slate-900/70 px-4 py-2.5 text-xs font-semibold text-slate-300">
                  {room.duration_minutes}-minute match · host starts Round 1, then rounds start automatically
                </div>
              )}

              {room?.status === 'IN_PROGRESS' && room.current_round === 0 && (
                <button
                  type="button"
                  disabled={!!busyAction}
                  onClick={() => runHostAction('start_round', handleStartFirstRound)}
                  className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-emerald-500 to-cyan-500 px-5 py-3 text-sm font-extrabold text-slate-950 shadow-lg hover:brightness-110 disabled:opacity-50"
                >
                  <Play className="h-4 w-4" />
                  {busyAction === 'start_round' ? 'Starting...' : 'START ROUND 1'}
                </button>
              )}

              {room?.status === 'IN_PROGRESS' && room.current_round === 0 && (
                <div className="rounded-xl border border-amber-400/30 bg-amber-500/10 px-4 py-2.5 text-xs font-semibold text-amber-200">
                  Match timer is running · start Round 1 when ready
                </div>
              )}

              {room?.status === 'IN_PROGRESS' && room.current_round > 0 && (
                <div className="rounded-xl border border-emerald-400/30 bg-emerald-500/10 px-4 py-2.5 text-xs font-semibold text-emerald-200">
                  Round {activeRound?.round_number ?? room.current_round} · next rounds start automatically
                </div>
              )}

              {room?.status !== 'FINISHED' && (
                <button
                  type="button"
                  disabled={!!busyAction}
                  onClick={() => runHostAction('end_match', () => endMatch(roomId, hostToken))}
                  className="inline-flex items-center gap-2 rounded-xl border border-rose-500/50 bg-rose-500/15 hover:bg-rose-500/25 px-4 py-3 text-sm font-bold text-rose-200 disabled:opacity-50"
                >
                  <Flag className="h-4 w-4" />
                  {busyAction === 'end_match' ? 'Ending...' : 'END MATCH'}
                </button>
              )}

              {room?.status === 'FINISHED' && (
                <>
                  <button
                    type="button"
                    onClick={() => navigate(`/results/${encodeURIComponent(roomId)}`)}
                    className="inline-flex items-center gap-2 rounded-xl bg-amber-400 hover:bg-amber-300 px-5 py-3 text-sm font-extrabold text-slate-950"
                  >
                    <Trophy className="h-4 w-4" />
                    View Final Champion
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      exportLeaderboardCsv(
                        roomId,
                        leaderboard as unknown as Array<Record<string, unknown>>
                      )
                    }
                    className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-slate-800 hover:bg-slate-700 px-4 py-3 text-sm font-bold text-white"
                  >
                    <Download className="h-4 w-4" />
                    Export CSV
                  </button>
                </>
              )}
            </div>
          </div>
        </div>

        {/* Live Round Telemetry */}
        <RoundStatsPanel activeRound={activeRound} lastRoundResults={lastRoundResults} />

        {/* Live Leaderboard */}
        <LeaderboardTable entries={leaderboard} pageSize={15} />
      </div>

      <QRModal
        open={qrModalOpen}
        roomId={roomId}
        joiningUrl={joiningUrl}
        qrUrl={qrUrl}
        onClose={() => setQrModalOpen(false)}
      />
    </MainLayout>
  );
}
