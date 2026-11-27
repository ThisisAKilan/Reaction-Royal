import { create } from 'zustand';
import {
  LeaderboardEntry,
  MatchResults,
  PersonalRoundResult,
  RoomDetails,
  RoundDetailedResult,
  RoundSummary,
} from '../types/game';

interface HostAuth {
  roomId: string;
  hostToken: string;
  hostSessionId: string;
}

interface PlayerAuth {
  roomId: string;
  matchPlayerId: string;
  username: string;
  sessionToken: string;
}

interface GameState {
  room: RoomDetails | null;
  activeRound: RoundSummary | null;
  leaderboard: LeaderboardEntry[];
  lastRoundResults: RoundDetailedResult | null;
  personalResult: PersonalRoundResult | null;
  personalScore: number;
  personalRank: number | null;
  matchResults: MatchResults | null;
  clockOffsetMs: number;
  wsConnected: boolean;
  errorMessage: string | null;

  hostAuth: HostAuth | null;
  playerAuth: PlayerAuth | null;

  setRoom: (room: RoomDetails | null) => void;
  setActiveRound: (round: RoundSummary | null) => void;
  setLeaderboard: (entries: LeaderboardEntry[]) => void;
  setLastRoundResults: (results: RoundDetailedResult | null) => void;
  setPersonalResult: (result: PersonalRoundResult | null) => void;
  setPersonalStanding: (score: number, rank: number | null) => void;
  setMatchResults: (results: MatchResults | null) => void;
  setClockOffsetMs: (offsetMs: number) => void;
  setWsConnected: (connected: boolean) => void;
  setErrorMessage: (msg: string | null) => void;
  setHostAuth: (auth: HostAuth | null) => void;
  setPlayerAuth: (auth: PlayerAuth | null) => void;
  resetRoomState: () => void;
}

function loadJson<T>(key: string): T | null {
  try {
    const raw = sessionStorage.getItem(key) || localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : null;
  } catch {
    return null;
  }
}

function saveJson(key: string, value: unknown): void {
  try {
    if (value === null) {
      sessionStorage.removeItem(key);
      localStorage.removeItem(key);
    } else {
      const str = JSON.stringify(value);
      sessionStorage.setItem(key, str);
      localStorage.setItem(key, str);
    }
  } catch {
    // Ignore storage quota issues
  }
}

export const useGameStore = create<GameState>((set) => ({
  room: null,
  activeRound: null,
  leaderboard: [],
  lastRoundResults: null,
  personalResult: null,
  personalScore: 0,
  personalRank: null,
  matchResults: null,
  clockOffsetMs: 0,
  wsConnected: false,
  errorMessage: null,

  hostAuth: loadJson<HostAuth>('rr_host_auth'),
  playerAuth: loadJson<PlayerAuth>('rr_player_auth'),

  setRoom: (room) =>
    set({
      room,
      activeRound: room?.active_round ?? null,
      leaderboard: room?.leaderboard ?? [],
    }),
  setActiveRound: (activeRound) => set({ activeRound }),
  setLeaderboard: (leaderboard) => set({ leaderboard }),
  setLastRoundResults: (lastRoundResults) => set({ lastRoundResults }),
  setPersonalResult: (personalResult) => set({ personalResult }),
  setPersonalStanding: (personalScore, personalRank) => set({ personalScore, personalRank }),
  setMatchResults: (matchResults) => set({ matchResults }),
  setClockOffsetMs: (clockOffsetMs) => set({ clockOffsetMs }),
  setWsConnected: (wsConnected) => set({ wsConnected }),
  setErrorMessage: (errorMessage) => set({ errorMessage }),
  setHostAuth: (hostAuth) => {
    saveJson('rr_host_auth', hostAuth);
    set({ hostAuth });
  },
  setPlayerAuth: (playerAuth) => {
    saveJson('rr_player_auth', playerAuth);
    set({ playerAuth });
  },
  resetRoomState: () =>
    set({
      room: null,
      activeRound: null,
      leaderboard: [],
      lastRoundResults: null,
      personalResult: null,
      personalScore: 0,
      personalRank: null,
      matchResults: null,
      errorMessage: null,
    }),
}));
