import { FormEvent, useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { ArrowRight, Crosshair, ShieldAlert, Trophy } from 'lucide-react';
import { MainLayout } from '../layouts/MainLayout';
import { fetchRoomDetails, joinRoom } from '../services/api';
import { useGameStore } from '../stores/useGameStore';

export function JoinRoomPage() {
  const { roomId = '' } = useParams();
  const navigate = useNavigate();
  const normalizedRoomId = roomId.trim().toUpperCase();

  const playerAuth = useGameStore((s) => s.playerAuth);
  const setPlayerAuth = useGameStore((s) => s.setPlayerAuth);

  const [username, setUsername] = useState('');
  const [roomStatus, setRoomStatus] = useState<string | null>(null);
  const [playerCount, setPlayerCount] = useState<number>(0);
  const [loadingRoom, setLoadingRoom] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      setLoadingRoom(true);
      setError(null);
      try {
        const details = await fetchRoomDetails(normalizedRoomId);
        if (!active) return;
        setRoomStatus(details.status);
        setPlayerCount(details.total_participants);
      } catch (err: unknown) {
        if (!active) return;
        const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
        setError(detail || 'Room not found or has expired.');
      } finally {
        if (active) setLoadingRoom(false);
      }
    }
    if (normalizedRoomId) load();
    return () => {
      active = false;
    };
  }, [normalizedRoomId]);

  async function handleJoin(e: FormEvent) {
    e.preventDefault();
    const trimmed = username.trim();
    if (!trimmed) {
      setError('Please enter a username.');
      return;
    }
    if (submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      const res = await joinRoom(normalizedRoomId, trimmed);
      setPlayerAuth({
        roomId: res.room_id,
        matchPlayerId: res.match_player_id,
        username: res.username,
        sessionToken: res.session_token,
      });
      navigate(`/player/${encodeURIComponent(res.room_id)}`);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setError(detail || 'Could not join this competition.');
    } finally {
      setSubmitting(false);
    }
  }

  const hasExistingSession = playerAuth && playerAuth.roomId === normalizedRoomId;

  return (
    <MainLayout maxWidthClass="max-w-lg">
      <div className="neon-card rounded-3xl p-6 sm:p-7 space-y-5 mt-3">
        <div className="flex items-center justify-between">
          <div>
            <div className="text-xs font-bold uppercase tracking-widest text-cyan-300">Room Code</div>
            <div className="font-mono text-2xl font-extrabold text-white">{normalizedRoomId}</div>
          </div>
          {!loadingRoom && roomStatus && (
            <div className="text-right">
              <div className="text-xs text-slate-400">{playerCount} joined</div>
              <div className="text-xs font-bold text-purple-300">{roomStatus}</div>
            </div>
          )}
        </div>

        {hasExistingSession && roomStatus !== 'FINISHED' && (
          <div className="rounded-2xl border border-cyan-400/40 bg-cyan-500/10 p-4 flex items-center justify-between gap-3">
            <div className="text-xs text-cyan-100">
              Already joined as <strong>{playerAuth.username}</strong>
            </div>
            <button
              type="button"
              onClick={() => navigate(`/player/${encodeURIComponent(normalizedRoomId)}`)}
              className="rounded-xl bg-cyan-400 px-3.5 py-1.5 text-xs font-extrabold text-slate-950"
            >
              Rejoin Arena
            </button>
          </div>
        )}

        {roomStatus === 'FINISHED' ? (
          <div className="rounded-2xl border border-amber-400/40 bg-amber-500/10 p-4 space-y-3 text-center">
            <Trophy className="h-8 w-8 text-amber-300 mx-auto" />
            <div className="text-sm font-semibold text-white">This competition has already finished.</div>
            <button
              type="button"
              onClick={() => navigate(`/results/${encodeURIComponent(normalizedRoomId)}`)}
              className="rounded-xl bg-amber-400 px-4 py-2 text-xs font-extrabold text-slate-950"
            >
              View Final Results
            </button>
          </div>
        ) : (
          <form onSubmit={handleJoin} className="space-y-4">
            <div>
              <label htmlFor="username" className="block text-sm font-semibold text-slate-200 mb-2">
                Choose Your Player Name
              </label>
              <input
                id="username"
                type="text"
                maxLength={24}
                required
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="e.g. NeonFalcon"
                autoComplete="off"
                className="w-full rounded-2xl bg-slate-900 border border-slate-700 px-4 py-3.5 text-base text-white placeholder-slate-500 focus:border-cyan-400 focus:outline-none"
              />
            </div>

            {error && (
              <div className="rounded-xl border border-rose-500/40 bg-rose-500/15 px-4 py-3 text-sm text-rose-200 flex items-start gap-2">
                <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5" />
                <span>{error}</span>
              </div>
            )}

            <button
              type="submit"
              disabled={submitting || loadingRoom || roomStatus === null}
              className="w-full inline-flex items-center justify-center gap-2 rounded-2xl bg-gradient-to-r from-purple-600 to-cyan-500 px-5 py-4 text-base font-extrabold text-white shadow-lg shadow-purple-500/25 hover:brightness-110 disabled:opacity-50 transition"
            >
              {submitting ? 'Joining Room...' : 'Join Competition'}
              <ArrowRight className="h-5 w-5" />
            </button>
          </form>
        )}

        <div className="rounded-2xl bg-slate-900/75 border border-slate-800 p-4 space-y-2 text-xs text-slate-300">
          <div className="font-bold text-white flex items-center gap-1.5">
            <Crosshair className="h-4 w-4 text-cyan-300" />
            Quick Rules
          </div>
          <p>• Look at the target at the top (Colour + Number) when the round starts.</p>
          <p>• Tap the matching button in the 40-button grid as fast as possible.</p>
          <p>• Only 1 tap per round. Wrong taps or false starts cost -25 pts.</p>
        </div>
      </div>
    </MainLayout>
  );
}
