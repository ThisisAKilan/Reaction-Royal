# Reaction Royale — REST & WebSocket API Reference

## REST Endpoints

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/api/health` | Public | Health check for database and Redis connectivity |
| `GET` | `/api/time` | Public | Server UTC epoch milliseconds for clock synchronization |
| `POST` | `/api/rooms` | Public | Create a new competition room (`max_rounds` 1–20) |
| `GET` | `/api/rooms/{room_id}` | Public | Fetch room state, active round summary, and leaderboard |
| `POST` | `/api/rooms/{room_id}/join` | Public | Validate username and create signed player session |
| `POST` | `/api/rooms/{room_id}/start` | `X-Host-Token` | Transition room from `LOBBY` to `IN_PROGRESS` |
| `POST` | `/api/rooms/{room_id}/rounds` | `X-Host-Token` | Generate 30-button puzzle and start next round |
| `POST` | `/api/rooms/{room_id}/rounds/submit` | `X-Player-Token` | Submit button selection (REST fallback) |
| `POST` | `/api/rooms/{room_id}/end` | `X-Host-Token` | End match, cancel active round if any, finalize results |
| `GET` | `/api/rooms/{room_id}/leaderboard` | Public | Paginated & searchable global leaderboard |
| `GET` | `/api/rooms/{room_id}/results` | Public | Final champion, podium, and round summaries |
| `GET` | `/api/rooms/{room_id}/qr` | Public | PNG QR code encoding `{PUBLIC_APP_URL}/join/{room_id}` |
| `POST` | `/api/rooms/{room_id}/reconnect` | Body token | Rehydrate room + personal attempt state after disconnect |

## WebSocket Endpoint

Connect: `ws(s)://<host>/ws/rooms/{room_id}?role=host|player|arena&token=<token>`

### Client-to-Server Events
- `join_room`, `player_ready`, `reconnect`, `ping`
- `start_match`, `start_round`, `end_match` (Host only)
- `submit_answer`, `false_start` (Player only)

### Server-to-Client Events
All envelopes include `event_id`, `event_version` (`"1.0"`), `type`, `room_id`, `match_id`, `round_id`, `player_id`, `server_timestamp`, `server_epoch_ms`, and `data`.
- `room_created`, `player_joined`, `player_left`, `lobby_updated`
- `match_started`, `round_preparing`, `round_countdown`, `round_started`
- `answer_accepted`, `answer_rejected`, `false_start_recorded`, `player_result`
- `round_results`, `leaderboard_updated`, `match_finished`, `error`, `pong`
