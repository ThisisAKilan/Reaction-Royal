import { Activity, CheckCircle2, Clock, XCircle, Zap } from 'lucide-react';
import { RoundDetailedResult, RoundSummary } from '../types/game';
import { getColourStyle } from '../utils/colors';
import { formatMs } from '../utils/format';

interface RoundStatsPanelProps {
  activeRound: RoundSummary | null;
  lastRoundResults: RoundDetailedResult | null;
}

export function RoundStatsPanel({ activeRound, lastRoundResults }: RoundStatsPanelProps) {
  const summary = lastRoundResults?.summary || activeRound;
  if (!summary) {
    return (
      <div className="neon-card rounded-2xl p-5 text-center text-sm text-slate-400">
        No round started yet. Click <span className="text-cyan-300 font-semibold">START ROUND</span> when players are ready.
      </div>
    );
  }

  const targetColourStyle = summary.target_colour ? getColourStyle(summary.target_colour) : null;

  return (
    <div className="neon-card rounded-2xl p-5 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="text-xs font-bold uppercase tracking-widest text-purple-300">
            Round {summary.round_number} Telemetry
          </div>
          <div className="text-sm text-slate-300 mt-0.5">
            Status: <span className="font-semibold text-white">{summary.status}</span>
          </div>
        </div>

        {summary.target_number !== null && summary.target_number !== undefined && targetColourStyle && (
          <div
            className={`inline-flex items-center gap-2 rounded-xl px-3.5 py-1.5 border font-mono font-bold ${targetColourStyle.bg} ${targetColourStyle.border} ${targetColourStyle.text}`}
          >
            <span className="text-xs font-sans uppercase">Target:</span>
            <span>
              {targetColourStyle.label} {summary.target_number}
            </span>
          </div>
        )}
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="rounded-xl bg-slate-900/80 border border-slate-800 p-3">
          <div className="text-xs text-slate-400 flex items-center gap-1">
            <Activity className="h-3.5 w-3.5 text-cyan-400" /> Submitted
          </div>
          <div className="font-mono text-xl font-bold text-white mt-1">
            {summary.submitted_count ?? 0} / {summary.eligible_count ?? 0}
          </div>
        </div>

        <div className="rounded-xl bg-slate-900/80 border border-slate-800 p-3">
          <div className="text-xs text-slate-400 flex items-center gap-1">
            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" /> Correct
          </div>
          <div className="font-mono text-xl font-bold text-emerald-400 mt-1">
            {summary.correct_count ?? 0}
          </div>
        </div>

        <div className="rounded-xl bg-slate-900/80 border border-slate-800 p-3">
          <div className="text-xs text-slate-400 flex items-center gap-1">
            <XCircle className="h-3.5 w-3.5 text-rose-400" /> Wrong / FS / NR
          </div>
          <div className="font-mono text-xl font-bold text-rose-300 mt-1">
            {summary.wrong_count ?? 0} / {summary.false_start_count ?? 0} / {summary.no_response_count ?? 0}
          </div>
        </div>

        <div className="rounded-xl bg-slate-900/80 border border-slate-800 p-3">
          <div className="text-xs text-slate-400 flex items-center gap-1">
            <Zap className="h-3.5 w-3.5 text-amber-400" /> Fastest / Avg
          </div>
          <div className="font-mono text-base font-bold text-amber-300 mt-1">
            {formatMs(summary.fastest_reaction_ms)} <span className="text-slate-500">/</span>{' '}
            <span className="text-slate-200">{formatMs(summary.average_reaction_ms)}</span>
          </div>
        </div>
      </div>

      {lastRoundResults && lastRoundResults.player_results.length > 0 && (
        <div className="border-t border-slate-800 pt-3">
          <div className="text-xs font-semibold uppercase tracking-wider text-slate-400 mb-2 flex items-center gap-1.5">
            <Clock className="h-3.5 w-3.5" /> Round Breakdown
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2 max-h-44 overflow-y-auto pr-1">
            {lastRoundResults.player_results.map((pr) => (
              <div
                key={pr.match_player_id}
                className="flex items-center justify-between rounded-lg bg-slate-900/70 border border-slate-800 px-3 py-1.5 text-xs"
              >
                <span className="font-medium text-white truncate max-w-[110px]">{pr.username}</span>
                <span
                  className={`font-semibold ${
                    pr.result_status === 'CORRECT'
                      ? 'text-emerald-400'
                      : pr.result_status === 'NO_RESPONSE'
                      ? 'text-slate-400'
                      : 'text-rose-400'
                  }`}
                >
                  {pr.result_status}
                </span>
                <span className="font-mono text-slate-300">{formatMs(pr.reaction_time_ms)}</span>
                <span
                  className={`font-mono font-bold ${
                    pr.points > 0 ? 'text-cyan-300' : pr.points < 0 ? 'text-rose-400' : 'text-slate-400'
                  }`}
                >
                  {pr.points > 0 ? `+${pr.points}` : pr.points}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
