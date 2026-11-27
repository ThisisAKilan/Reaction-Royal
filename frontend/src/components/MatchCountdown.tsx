import { useEffect, useState } from 'react';
import { useClockSync } from '../hooks/useClockSync';
import { useGameStore } from '../stores/useGameStore';

interface MatchCountdownProps {
  compact?: boolean;
}

export function MatchCountdown({ compact = false }: MatchCountdownProps) {
  const room = useGameStore((s) => s.room);
  const clockOffsetMs = useGameStore((s) => s.clockOffsetMs);
  const deadlineMs = room?.deadline_epoch_ms ?? (room?.deadline_at ? Date.parse(room.deadline_at) : null);
  useClockSync(room?.status === 'IN_PROGRESS' && deadlineMs !== null);

  const [nowMs, setNowMs] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNowMs(Date.now()), 250);
    return () => window.clearInterval(timer);
  }, []);

  if (!room || room.status !== 'IN_PROGRESS' || deadlineMs === null) return null;

  const remainingSeconds = Math.max(0, Math.ceil((deadlineMs - (nowMs + clockOffsetMs)) / 1000));
  const minutes = Math.floor(remainingSeconds / 60);
  const seconds = remainingSeconds % 60;
  const label = `${minutes}:${seconds.toString().padStart(2, '0')}`;

  return (
    <div
      className={`inline-flex items-center gap-2 rounded-xl border border-cyan-400/30 bg-cyan-500/10 ${
        compact ? 'px-2.5 py-1' : 'px-3 py-2'
      }`}
      aria-label={`Match time remaining ${label}`}
      data-testid="match-countdown"
    >
      <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400">Match time</span>
      <span className="font-mono font-bold text-cyan-200 tabular-nums">{label}</span>
    </div>
  );
}
