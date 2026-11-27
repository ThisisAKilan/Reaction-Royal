export type ButtonColour =
  | 'RED'
  | 'BLUE'
  | 'GREEN'
  | 'YELLOW'
  | 'PURPLE'
  | 'ORANGE'
  | 'PINK'
  | 'CYAN';

export interface PuzzleButton {
  button_id: string;
  number: number;
  colour: ButtonColour;
  position: number;
  row: number;
  column: number;
}

export interface LeaderboardEntry {
  rank: number;
  match_player_id: string;
  username: string;
  cumulative_score: number;
  latest_reaction_ms: number | null;
  best_reaction_ms: number | null;
  average_reaction_ms: number | null;
  correct_count: number;
  wrong_count: number;
  false_start_count: number;
  no_response_count: number;
  completed_rounds: number;
  connection_status: 'CONNECTED' | 'DISCONNECTED' | string;
  rank_change: number;
  latest_points_delta: number;
}

export interface RoundSummary {
  round_id: string;
  round_number: number;
  status: 'WAITING' | 'PREPARING' | 'COUNTDOWN' | 'ACTIVE' | 'COMPLETED' | 'CANCELLED' | string;
  target_button_id?: string | null;
  target_number?: number | null;
  target_colour?: ButtonColour | null;
  scheduled_start_at: string;
  scheduled_start_epoch_ms?: number;
  reaction_deadline: string;
  reaction_deadline_epoch_ms?: number;
  eligible_count?: number;
  submitted_count?: number;
  correct_count?: number;
  wrong_count?: number;
  false_start_count?: number;
  no_response_count?: number;
  fastest_reaction_ms?: number | null;
  average_reaction_ms?: number | null;
  highest_round_points?: number | null;
  eligible_player_ids?: string[];
  grid_data?: PuzzleButton[];
}

export interface RoomDetails {
  match_id: string;
  room_id: string;
  status: 'LOBBY' | 'IN_PROGRESS' | 'FINISHED' | string;
  duration_minutes: number;
  current_round: number;
  completed_rounds: number;
  joining_url: string;
  qr_url: string;
  total_participants: number;
  connected_participants: number;
  disconnected_participants: number;
  created_at: string;
  started_at?: string | null;
  deadline_at?: string | null;
  deadline_epoch_ms?: number | null;
  finished_at?: string | null;
  active_round: RoundSummary | null;
  leaderboard: LeaderboardEntry[];
}

export interface PersonalRoundResult {
  round_id: string;
  round_number?: number;
  result_status: 'CORRECT' | 'WRONG' | 'FALSE_START' | 'NO_RESPONSE' | string;
  points: number;
  cumulative_score?: number;
  rank?: number;
  reaction_time_ms: number | null;
  target_button_id?: string;
  target_number?: number;
  target_colour?: ButtonColour;
  selected_button_id?: string | null;
  selected_number?: number | null;
  selected_colour?: ButtonColour | null;
}

export interface RoundDetailedResult {
  summary: RoundSummary;
  target_button_id: string;
  target_number: number;
  target_colour: ButtonColour;
  player_results: Array<{
    match_player_id: string;
    username: string;
    result_status: string;
    points: number;
    reaction_time_ms: number | null;
    selected_number: number | null;
    selected_colour: ButtonColour | null;
  }>;
}

export interface MatchResults {
  match_id: string;
  room_id: string;
  status: string;
  total_rounds_completed: number;
  duration_minutes: number;
  started_at: string | null;
  finished_at: string | null;
  duration_seconds: number | null;
  fastest_reaction_ms: number | null;
  fastest_player: string | null;
  champion: LeaderboardEntry | null;
  podium: LeaderboardEntry[];
  leaderboard: LeaderboardEntry[];
  rounds: RoundSummary[];
}

export interface WSEventEnvelope<T = Record<string, any>> {
  event_id: string;
  event_version: string;
  type: string;
  room_id: string;
  match_id: string;
  round_id: string | null;
  player_id: string | null;
  server_timestamp: string;
  server_epoch_ms: number;
  data: T;
}
