import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { Award, Download, Home, Medal, Trophy, Zap } from 'lucide-react';
import { LeaderboardTable } from '../components/LeaderboardTable';
import { MainLayout } from '../layouts/MainLayout';
import { fetchMatchResults } from '../services/api';
import { MatchResults } from '../types/game';
import { exportLeaderboardCsv, formatDuration, formatMs } from '../utils/format';

export function ResultsPage() {
  const { roomId = '' } = useParams();
  const [results, setResults] = useState<MatchResults | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    fetchMatchResults(roomId)
      .then((data) => {
        if (active) setResults(data);
      })
      .catch((err) => {
        if (active) {
          setError(err?.response?.data?.detail || 'Could not load match results.');
        }
      });
    return () => {
      active = false;
    };
  }, [roomId]);

  return (
    <MainLayout
      headerRight={
        <Link
          to="/"
          className="inline-flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-700"
        >
          <Home className="h-3.5 w-3.5" />
          Home
        </Link>
      }
    >
      {error && (
        <div className="neon-card rounded-2xl p-6 text-center text-rose-300">{error}</div>
      )}

      {!results && !error && (
        <div className="neon-card rounded-2xl p-8 text-center text-slate-300">Loading final results...</div>
      )}

      {results && (
        <div className="space-y-6">
          {/* Champion Hero */}
          <div className="neon-card rounded-3xl p-6 sm:p-8 text-center border-2 border-amber-400/60">
            <Trophy className="h-14 w-14 text-amber-300 mx-auto mb-2" />
            <div className="text-xs font-extrabold uppercase tracking-widest text-amber-300">
              Room {results.room_id} • Overall Champion
            </div>
            <h1 className="font-display text-3xl sm:text-5xl font-black text-white mt-1">
              {results.champion ? results.champion.username : 'No Participants'}
            </h1>
            {results.champion && (
              <p className="font-mono text-lg sm:text-xl text-cyan-300 mt-2">
                {results.champion.cumulative_score} pts • Best {formatMs(results.champion.best_reaction_ms)}
              </p>
            )}

            <div className="mt-6 flex flex-wrap justify-center gap-3">
              <button
                type="button"
                onClick={() =>
                  exportLeaderboardCsv(
                    results.room_id,
                    results.leaderboard as unknown as Array<Record<string, unknown>>
                  )
                }
                className="inline-flex items-center gap-2 rounded-xl bg-purple-600 hover:bg-purple-500 px-4 py-2.5 text-sm font-bold text-white"
              >
                <Download className="h-4 w-4" />
                Export Results CSV
              </button>
            </div>
          </div>

          {/* Top 3 Podium */}
          {results.podium.length > 0 && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              {results.podium.map((entry, idx) => (
                <div key={entry.match_player_id} className="neon-card rounded-2xl p-5 flex items-center gap-4">
                  <div className="h-12 w-12 rounded-2xl bg-amber-400/15 border border-amber-400/40 flex items-center justify-center text-amber-300">
                    {idx === 0 ? <Trophy className="h-6 w-6" /> : idx === 1 ? <Medal className="h-6 w-6" /> : <Award className="h-6 w-6" />}
                  </div>
                  <div>
                    <div className="text-xs font-mono text-slate-400">Rank #{entry.rank}</div>
                    <div className="font-display text-xl font-bold text-white">{entry.username}</div>
                    <div className="text-xs font-mono text-cyan-300">
                      {entry.cumulative_score} pts • Best {formatMs(entry.best_reaction_ms)}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* Match Stats */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="neon-card rounded-2xl p-4">
              <div className="text-xs text-slate-400">Rounds Completed</div>
              <div className="font-mono text-2xl font-bold text-white mt-1">
                {results.total_rounds_completed} / {results.max_rounds}
              </div>
            </div>
            <div className="neon-card rounded-2xl p-4">
              <div className="text-xs text-slate-400">Match Duration</div>
              <div className="font-mono text-2xl font-bold text-white mt-1">
                {formatDuration(results.duration_seconds)}
              </div>
            </div>
            <div className="neon-card rounded-2xl p-4">
              <div className="text-xs text-slate-400 flex items-center gap-1">
                <Zap className="h-3.5 w-3.5 text-amber-400" /> Fastest Reaction of Match
              </div>
              <div className="font-mono text-2xl font-bold text-amber-300 mt-1">
                {formatMs(results.fastest_reaction_ms)}
                {results.fastest_player ? (
                  <span className="text-xs text-slate-300 ml-2">({results.fastest_player})</span>
                ) : null}
              </div>
            </div>
          </div>

          <LeaderboardTable entries={results.leaderboard} pageSize={25} />
        </div>
      )}
    </MainLayout>
  );
}
