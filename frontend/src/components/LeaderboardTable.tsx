import { useMemo, useState } from 'react';
import { ArrowDown, ArrowUp, Crown, Search, Wifi, WifiOff } from 'lucide-react';
import { LeaderboardEntry } from '../types/game';
import { formatMs } from '../utils/format';

interface LeaderboardTableProps {
  entries: LeaderboardEntry[];
  currentPlayerId?: string | null;
  pageSize?: number;
  compact?: boolean;
  showSearch?: boolean;
  title?: string;
}

export function LeaderboardTable({
  entries,
  currentPlayerId,
  pageSize = 15,
  compact = false,
  showSearch = true,
  title = 'Global Leaderboard',
}: LeaderboardTableProps) {
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return entries;
    return entries.filter((e) => e.username.toLowerCase().includes(q));
  }, [entries, search]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const safePage = Math.min(page, totalPages);
  const pageEntries = filtered.slice((safePage - 1) * pageSize, safePage * pageSize);

  return (
    <div className="neon-card rounded-2xl p-4 sm:p-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 mb-4">
        <div>
          <h3 className="font-display text-lg font-bold text-white flex items-center gap-2">
            <Crown className="h-5 w-5 text-amber-400" />
            {title}
            <span className="text-xs font-mono font-semibold text-slate-400">
              ({entries.length})
            </span>
          </h3>
        </div>
        {showSearch && (
          <div className="relative w-full sm:w-64">
            <Search className="h-4 w-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder="Search player..."
              className="w-full rounded-xl bg-slate-900/90 border border-slate-700 pl-9 pr-3 py-1.5 text-sm text-white placeholder-slate-500 focus:border-cyan-400 focus:outline-none"
            />
          </div>
        )}
      </div>

      {pageEntries.length === 0 ? (
        <div className="text-center py-8 text-sm text-slate-400">
          {entries.length === 0 ? 'Waiting for players to join...' : 'No players match your search.'}
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse text-sm">
            <thead>
              <tr className="border-b border-slate-800 text-[11px] uppercase tracking-wider text-slate-400">
                <th className="py-2 pr-3">Rank</th>
                <th className="py-2 pr-3">Player</th>
                <th className="py-2 pr-3 text-right">Score</th>
                {!compact && <th className="py-2 pr-3 text-right">Latest</th>}
                {!compact && <th className="py-2 pr-3 text-right">Best</th>}
                {!compact && <th className="py-2 pr-3 text-right">Avg</th>}
                {!compact && <th className="py-2 pr-3 text-center">C / W / FS / NR</th>}
                {!compact && <th className="py-2 text-center">Status</th>}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60">
              {pageEntries.map((row) => {
                const isSelf = currentPlayerId && row.match_player_id === currentPlayerId;
                const rankBadge =
                  row.rank === 1
                    ? 'bg-amber-400/20 text-amber-300 border-amber-400/50'
                    : row.rank === 2
                    ? 'bg-slate-300/20 text-slate-200 border-slate-300/40'
                    : row.rank === 3
                    ? 'bg-orange-400/20 text-orange-300 border-orange-400/40'
                    : 'bg-slate-800/70 text-slate-300 border-slate-700';

                return (
                  <tr
                    key={row.match_player_id}
                    className={`${
                      isSelf
                        ? 'bg-purple-500/20 ring-1 ring-inset ring-purple-400/50'
                        : row.rank <= 3
                        ? 'bg-slate-900/50'
                        : 'hover:bg-slate-900/40'
                    }`}
                  >
                    <td className="py-2.5 pr-3 whitespace-nowrap">
                      <div className="inline-flex items-center gap-1.5">
                        <span
                          className={`inline-flex h-7 min-w-[28px] items-center justify-center rounded-lg border px-1.5 font-mono text-xs font-bold ${rankBadge}`}
                        >
                          #{row.rank}
                        </span>
                        {row.rank_change > 0 && (
                          <span className="text-emerald-400 text-xs inline-flex items-center">
                            <ArrowUp className="h-3 w-3" />
                            {row.rank_change}
                          </span>
                        )}
                        {row.rank_change < 0 && (
                          <span className="text-rose-400 text-xs inline-flex items-center">
                            <ArrowDown className="h-3 w-3" />
                            {Math.abs(row.rank_change)}
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="py-2.5 pr-3 font-semibold text-white">
                      <div className="flex items-center gap-2">
                        <span className="truncate max-w-[140px] sm:max-w-[220px]">
                          {row.username}
                        </span>
                        {isSelf && (
                          <span className="rounded bg-purple-500/30 px-1.5 py-0.5 text-[10px] font-bold text-purple-200">
                            YOU
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="py-2.5 pr-3 text-right font-mono font-bold text-cyan-300 whitespace-nowrap">
                      {row.cumulative_score}
                      {row.latest_points_delta !== 0 && (
                        <span
                          className={`ml-1.5 text-[11px] ${
                            row.latest_points_delta > 0 ? 'text-emerald-400' : 'text-rose-400'
                          }`}
                        >
                          ({row.latest_points_delta > 0 ? `+${row.latest_points_delta}` : row.latest_points_delta})
                        </span>
                      )}
                    </td>
                    {!compact && (
                      <td className="py-2.5 pr-3 text-right font-mono text-slate-200 whitespace-nowrap">
                        {formatMs(row.latest_reaction_ms)}
                      </td>
                    )}
                    {!compact && (
                      <td className="py-2.5 pr-3 text-right font-mono text-emerald-300 whitespace-nowrap">
                        {formatMs(row.best_reaction_ms)}
                      </td>
                    )}
                    {!compact && (
                      <td className="py-2.5 pr-3 text-right font-mono text-slate-300 whitespace-nowrap">
                        {formatMs(row.average_reaction_ms)}
                      </td>
                    )}
                    {!compact && (
                      <td className="py-2.5 pr-3 text-center font-mono text-xs text-slate-300 whitespace-nowrap">
                        <span className="text-emerald-400">{row.correct_count}</span> /{' '}
                        <span className="text-rose-400">{row.wrong_count}</span> /{' '}
                        <span className="text-amber-400">{row.false_start_count}</span> /{' '}
                        <span className="text-slate-400">{row.no_response_count}</span>
                      </td>
                    )}
                    {!compact && (
                      <td className="py-2.5 text-center">
                        {row.connection_status === 'CONNECTED' ? (
                          <span className="inline-flex items-center gap-1 text-xs text-emerald-400">
                            <Wifi className="h-3.5 w-3.5" />
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-xs text-slate-500">
                            <WifiOff className="h-3.5 w-3.5" />
                          </span>
                        )}
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {totalPages > 1 && (
        <div className="mt-4 flex items-center justify-between text-xs text-slate-400">
          <span>
            Page {safePage} of {totalPages}
          </span>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={safePage <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="rounded-lg border border-slate-700 px-2.5 py-1 disabled:opacity-40 hover:bg-slate-800"
            >
              Prev
            </button>
            <button
              type="button"
              disabled={safePage >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              className="rounded-lg border border-slate-700 px-2.5 py-1 disabled:opacity-40 hover:bg-slate-800"
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
