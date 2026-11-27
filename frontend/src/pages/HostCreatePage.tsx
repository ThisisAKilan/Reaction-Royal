import { FormEvent, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Play, SlidersHorizontal } from 'lucide-react';
import { MainLayout } from '../layouts/MainLayout';
import { createRoom } from '../services/api';
import { useGameStore } from '../stores/useGameStore';

export function HostCreatePage() {
  const navigate = useNavigate();
  const setHostAuth = useGameStore((s) => s.setHostAuth);
  const [selectedDuration, setSelectedDuration] = useState('3');
  const [customDuration, setCustomDuration] = useState(20);
  const [hostCreationKey, setHostCreationKey] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    if (loading) return;
    setLoading(true);
    setError(null);
    try {
      const durationMinutes =
        selectedDuration === 'custom' ? customDuration : Number(selectedDuration);
      if (!Number.isInteger(durationMinutes) || durationMinutes < 1 || durationMinutes > 120) {
        setError('Choose a match duration between 1 and 120 minutes.');
        return;
      }
      const res = await createRoom(durationMinutes, hostCreationKey);
      setHostAuth({
        roomId: res.room_id,
        hostToken: res.host_token,
        hostSessionId: res.host_session_id,
      });
      navigate(`/host/${encodeURIComponent(res.room_id)}`);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setError(detail || 'Failed to create competition room. Please verify backend connectivity.');
    } finally {
      setLoading(false);
    }
  }

  return (
    <MainLayout maxWidthClass="max-w-2xl">
      <div className="neon-card rounded-3xl p-6 sm:p-8 mt-6 space-y-6">
        <div className="space-y-2">
          <div className="inline-flex items-center gap-2 text-xs font-bold uppercase tracking-widest text-purple-300">
            <SlidersHorizontal className="h-4 w-4" /> Host Setup
          </div>
          <h1 className="font-display text-3xl font-extrabold text-white">Create Competition Room</h1>
          <p className="text-sm text-slate-300">
            Generate a cryptographically unique room code, live QR code, and secure host control console.
          </p>
        </div>

        <form onSubmit={handleCreate} className="space-y-5">
          <div>
            <label htmlFor="hostCreationKey" className="block text-sm font-semibold text-slate-200 mb-2">
              Host Creation Key
            </label>
            <input
              id="hostCreationKey"
              type="password"
              autoComplete="current-password"
              required
              value={hostCreationKey}
              onChange={(e) => setHostCreationKey(e.target.value)}
              className="w-full rounded-xl bg-slate-900 border border-slate-700 px-4 py-3 font-mono text-white focus:border-cyan-400 focus:outline-none"
            />
            <p className="text-xs text-slate-400 mt-1.5">
              Enter the host key provided by your Reaction Royale administrator.
            </p>
          </div>
          <div>
            <label htmlFor="matchDuration" className="block text-sm font-semibold text-slate-200 mb-2">
              Match Duration
            </label>
            <select
              aria-label="Match duration"
              value={selectedDuration}
              onChange={(e) => setSelectedDuration(e.target.value)}
              className="w-full rounded-xl bg-slate-900 border border-slate-700 px-4 py-3 font-mono text-white focus:border-cyan-400 focus:outline-none"
            >
              {[1, 2, 3, 5, 10, 15].map((minutes) => (
                <option key={minutes} value={minutes}>
                  {minutes} minute{minutes === 1 ? '' : 's'}
                </option>
              ))}
              <option value="custom">Custom duration</option>
            </select>
            {selectedDuration === 'custom' && (
              <div className="mt-3">
                <label htmlFor="customDuration" className="block text-xs font-semibold text-slate-300 mb-1.5">
                  Custom duration in minutes (1–120)
                </label>
                <input
                  id="customDuration"
                  type="number"
                  min={1}
                  max={120}
                  step={1}
                  required
                  value={customDuration}
                  onChange={(e) => setCustomDuration(Number(e.target.value))}
                  className="w-full rounded-xl bg-slate-900 border border-slate-700 px-4 py-3 font-mono text-white focus:border-cyan-400 focus:outline-none"
                />
              </div>
            )}
            <p className="text-xs text-slate-400 mt-1.5">
              Rounds progress automatically. You can end the match early from the host dashboard.
            </p>
          </div>

          {error && (
            <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full inline-flex items-center justify-center gap-2 rounded-2xl bg-gradient-to-r from-purple-600 to-cyan-500 px-6 py-4 text-base font-extrabold text-white shadow-lg shadow-purple-500/25 hover:brightness-110 disabled:opacity-50 transition"
          >
            <Play className="h-5 w-5" />
            {loading ? 'Generating Secure Room...' : 'Launch Room & Generate QR'}
          </button>
        </form>
      </div>
    </MainLayout>
  );
}
