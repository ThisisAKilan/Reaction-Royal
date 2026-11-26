import { useEffect } from 'react';
import { fetchServerTime } from '../services/api';
import { useGameStore } from '../stores/useGameStore';

/**
 * Estimates clock offset (serverEpochMs - clientDateNowMs) using NTP-style RTT midpoint.
 */
export function useClockSync(enabled = true) {
  const setClockOffsetMs = useGameStore((s) => s.setClockOffsetMs);

  useEffect(() => {
    if (!enabled) return;
    let active = true;

    async function syncOnce() {
      const samples: number[] = [];
      for (let i = 0; i < 3; i++) {
        try {
          const t0 = performance.now();
          const wall0 = Date.now();
          const res = await fetchServerTime();
          const t1 = performance.now();
          const rtt = t1 - t0;
          const clientMidpoint = wall0 + rtt / 2;
          samples.push(res.server_epoch_ms - clientMidpoint);
        } catch {
          // Ignore transient sync error
        }
      }
      if (active && samples.length > 0) {
        samples.sort((a, b) => a - b);
        const median = samples[Math.floor(samples.length / 2)];
        setClockOffsetMs(median);
      }
    }

    syncOnce();
    const timer = window.setInterval(syncOnce, 25000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [enabled, setClockOffsetMs]);
}
