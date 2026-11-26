import { Wifi, WifiOff } from 'lucide-react';

interface StatusBadgeProps {
  connected: boolean;
  label?: string;
}

export function StatusBadge({ connected, label }: StatusBadgeProps) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold border ${
        connected
          ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
          : 'bg-rose-500/15 text-rose-300 border-rose-500/30'
      }`}
    >
      {connected ? <Wifi className="h-3.5 w-3.5" /> : <WifiOff className="h-3.5 w-3.5" />}
      {label || (connected ? 'Live' : 'Reconnecting')}
    </span>
  );
}
