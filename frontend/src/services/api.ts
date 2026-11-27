import axios from 'axios';
import { MatchResults, RoomDetails } from '../types/game';

const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '').trim();

export const apiClient = axios.create({
  baseURL: API_BASE,
  timeout: 12000,
});

export interface CreateRoomResult {
  match_id: string;
  room_id: string;
  host_session_id: string;
  host_token: string;
  joining_url: string;
  qr_url: string;
  duration_minutes: number;
  status: string;
  created_at: string;
}

export interface JoinRoomResult {
  match_id: string;
  room_id: string;
  match_player_id: string;
  player_id: string;
  username: string;
  session_token: string;
  cumulative_score: number;
  match_status: string;
  current_round: number;
  eligible_for_current_round: boolean;
  waiting_for_next_round: boolean;
}

export interface StartMatchResult {
  room_id: string;
  status: string;
  started_at: string;
  deadline_at: string;
  duration_minutes: number;
}

export async function fetchServerTime(): Promise<{ server_epoch_ms: number }> {
  const { data } = await apiClient.get('/api/time');
  return data;
}

export async function createRoom(
  durationMinutes: number,
  hostCreationKey: string
): Promise<CreateRoomResult> {
  const { data } = await apiClient.post<CreateRoomResult>(
    '/api/rooms',
    { duration_minutes: durationMinutes },
    { headers: { 'X-Host-Creation-Key': hostCreationKey } }
  );
  return data;
}

export async function fetchRoomDetails(roomId: string, hostToken = ''): Promise<RoomDetails> {
  const { data } = await apiClient.get<RoomDetails>(`/api/rooms/${encodeURIComponent(roomId)}`, {
    headers: hostToken ? { 'X-Host-Token': hostToken } : undefined,
  });
  return data;
}

export async function joinRoom(roomId: string, username: string): Promise<JoinRoomResult> {
  const { data } = await apiClient.post<JoinRoomResult>(
    `/api/rooms/${encodeURIComponent(roomId)}/join`,
    { username }
  );
  return data;
}

export async function startMatch(roomId: string, hostToken: string): Promise<StartMatchResult> {
  const { data } = await apiClient.post<StartMatchResult>(
    `/api/rooms/${encodeURIComponent(roomId)}/start`,
    {},
    { headers: { 'X-Host-Token': hostToken } }
  );
  return data;
}

export async function startFirstRound(roomId: string, hostToken: string): Promise<void> {
  await apiClient.post(
    `/api/rooms/${encodeURIComponent(roomId)}/rounds`,
    {},
    { headers: { 'X-Host-Token': hostToken } }
  );
}

export async function endMatch(roomId: string, hostToken: string): Promise<MatchResults> {
  const { data } = await apiClient.post<MatchResults>(
    `/api/rooms/${encodeURIComponent(roomId)}/end`,
    {},
    { headers: { 'X-Host-Token': hostToken } }
  );
  return data;
}

export async function fetchMatchResults(roomId: string): Promise<MatchResults> {
  const { data } = await apiClient.get<MatchResults>(`/api/rooms/${encodeURIComponent(roomId)}/results`);
  return data;
}

export async function reconnectSession(roomId: string, role: 'host' | 'player', token: string) {
  const { data } = await apiClient.post(`/api/rooms/${encodeURIComponent(roomId)}/reconnect`, {
    role,
    token,
  });
  return data;
}

export function getQrImageUrl(roomId: string): string {
  const base = API_BASE.replace(/\/$/, '');
  return `${base}/api/rooms/${encodeURIComponent(roomId)}/qr`;
}

export function getWebSocketUrl(roomId: string, role: 'host' | 'player' | 'arena', token = ''): string {
  const wsBase = (import.meta.env.VITE_WS_BASE_URL || '').replace(/\/$/, '').trim();
  let origin: string;
  if (wsBase) {
    origin = wsBase
      .replace(/^https:/i, 'wss:')
      .replace(/^http:/i, 'ws:');
  } else {
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    origin = `${proto}//${window.location.host}`;
  }
  const params = new URLSearchParams({ role });
  if (token) params.set('token', token);
  return `${origin}/ws/rooms/${encodeURIComponent(roomId)}?${params.toString()}`;
}
