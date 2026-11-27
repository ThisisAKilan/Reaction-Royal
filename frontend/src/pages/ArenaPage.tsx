import { useParams } from 'react-router-dom';
import { Crown, Trophy, Users, Zap } from 'lucide-react';
import { LeaderboardTable } from '../components/LeaderboardTable';
import { MatchCountdown } from '../components/MatchCountdown';
import { StatusBadge } from '../components/StatusBadge';
import { TargetCard } from '../components/TargetCard';
import { useRoomWebSocket } from '../hooks/useRoomWebSocket';
import { MainLayout } from '../layouts/MainLayout';
import { useGameStore } from '../stores/useGameStore';
import { formatMs } from '../utils/format';

export function ArenaPage() {
  const { roomId = '' } = useParams();
  const room = useGameStore((s) => s.room);
  const activeRound = useGameStore((s) => s.activeRound);
  const leaderboard = useGameStore((s) => s.leaderboard);
  const wsConnected = useGameStore((s) => s.wsConnected);

  useRoomWebSocket({ roomId, role: 'arena' });

  const leader = leaderboard[0] || null;
  const visibleLeaderboard = room?.status === 'FINISHED' ? leaderboard : leaderboard.slice(0, 5);

  return (
    <MainLayout
      headerRight={
        <div className="flex items-center gap-3">
          <span className="rounded-full bg-purple-500/20 border border-purple-400/40 px-3 py-1 text-xs font-bold text-purple-200 uppercase tracking-wider">
            Live Spectator Arena
          </span>
          <StatusBadge connected={wsConnected} />
        </div>
      }
    >
      <div className="space-y-6">
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <div className="neon-card rounded-2xl p-5">
            <div className="text-xs uppercase tracking-widest text-slate-400">Room</div>
            <div className="font-mono text-3xl font-black text-cyan-300 mt-1">{roomId}</div>
          </div>
          <div className="neon-card rounded-2xl p-5">
            <div className="text-xs uppercase tracking-widest text-slate-400">Round</div>
            <div className="font-mono text-3xl font-black text-white mt-1">
              {room?.current_round ?? 0}
            </div>
          </div>
          <div className="neon-card rounded-2xl p-5">
            <div className="text-xs uppercase tracking-widest text-slate-400 flex items-center gap-1">
              <Users className="h-4 w-4 text-emerald-400" /> Eligible Players
            </div>
            <div className="font-mono text-3xl font-black text-emerald-300 mt-1">
              {activeRound?.eligible_count ?? room?.total_participants ?? 0}
            </div>
          </div>
          <div className="neon-card rounded-2xl p-5">
            <div className="text-xs uppercase tracking-widest text-slate-400 flex items-center gap-1">
              <Zap className="h-4 w-4 text-amber-400" /> Fastest / Correct
            </div>
            <div className="font-mono text-2xl font-black text-amber-300 mt-1">
              {formatMs(activeRound?.fastest_reaction_ms)}
              <span className="text-sm text-slate-400 ml-2">({activeRound?.correct_count ?? 0} hits)</span>
            </div>
          </div>
        </div>

        {room?.status === 'FINISHED' && leader && (
          <div className="neon-card rounded-3xl p-8 text-center border-2 border-amber-400/70 bg-gradient-to-br from-amber-500/15 via-purple-600/15 to-cyan-500/15">
            <Trophy className="h-14 w-14 text-amber-300 mx-auto mb-2" />
            <div className="text-xs font-extrabold uppercase tracking-widest text-amber-300">
              Reaction Royale Champion
            </div>
            <div className="font-display text-4xl sm:text-5xl font-black text-white mt-1">
              {leader.username}
            </div>
            <div className="font-mono text-2xl font-bold text-cyan-300 mt-2">
              {leader.cumulative_score} Points • Best {formatMs(leader.best_reaction_ms)}
            </div>
          </div>
        )}

        {room?.status === 'IN_PROGRESS' && activeRound && (
          <TargetCard
            targetNumber={activeRound.target_number}
            targetColour={activeRound.target_colour}
            revealed={activeRound.status === 'ACTIVE' || activeRound.status === 'COMPLETED'}
          />
        )}

        {leader && room?.status !== 'FINISHED' && (
          <div className="neon-card rounded-2xl p-5 flex items-center justify-between border-amber-400/40">
            <div className="flex items-center gap-3">
              <Crown className="h-8 w-8 text-amber-300" />
              <div>
                <div className="text-xs font-bold uppercase tracking-widest text-amber-300">Current Leader</div>
                <div className="font-display text-2xl font-extrabold text-white">{leader.username}</div>
              </div>
            </div>
            <div className="text-right font-mono">
              <div className="text-2xl font-black text-cyan-300">{leader.cumulative_score} pts</div>
              <div className="text-xs text-slate-400">Best {formatMs(leader.best_reaction_ms)}</div>
            </div>
          </div>
        )}

        {room?.status === 'IN_PROGRESS' && <MatchCountdown />}
        <LeaderboardTable
          entries={visibleLeaderboard}
          showSearch={false}
          pageSize={5}
          compact={room?.status !== 'FINISHED'}
          title={room?.status === 'FINISHED' ? 'Final Leaderboard' : 'Top 5 Leaderboard'}
        />
      </div>
    </MainLayout>
  );
}
