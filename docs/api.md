# Reaction Royale — REST & WebSocket API Reference

## REST Endpoints

| Method | Path | Auth | Description |
|---|---|---|---|
| `GET` | `/api/health` | Public | Health check for database and Redis connectivity |
| `GET` | `/api/time` | Public | Server UTC epoch milliseconds for clock synchronization |
| `POST` | `/api/rooms` | `X-Host-Creation-Key` | Create a room with `duration_minutes` (1–120; defaults to 3); server returns the room-scoped host token |
| `GET` | `/api/rooms/{room_id}` | Public / `X-Host-Token` | Fetch state; players receive at most five live leaderboard rows, hosts receive all |
| `POST` | `/api/rooms/{room_id}/join` | Public | Validate username and create signed player session |
| `POST` | `/api/rooms/{room_id}/start` | `X-Host-Token` | Transition room from `LOBBY` to `IN_PROGRESS` |
| `POST` | `/api/rooms/{room_id}/rounds` | `X-Host-Token` | Host starts Round 1 once after starting the match; later rounds start automatically |
| `POST` | `/api/rooms/{room_id}/rounds/submit` | `X-Player-Token` | Submit button selection (REST fallback) |
| `POST` | `/api/rooms/{room_id}/end` | `X-Host-Token` | Stop match and finalize the active round and results |
| `GET` | `/api/rooms/{room_id}/leaderboard` | Public / `X-Host-Token` | Top five while active; all rows for hosts and after match end |
| `GET` | `/api/rooms/{room_id}/results` | Public | Full final results; returns `409` until the match ends |
| `GET` | `/api/rooms/{room_id}/qr` | Public | PNG QR code encoding `{PUBLIC_APP_URL}/join/{room_id}` |
| `POST` | `/api/rooms/{room_id}/reconnect` | Body token | Rehydrate room + personal attempt state after disconnect |

## WebSocket Endpoint

Connect: `ws(s)://<host>/ws/rooms/{room_id}?role=host|player|arena&token=<token>`

### Client-to-Server Events
- `join_room`, `player_ready`, `reconnect`, `ping`
- `start_match`, `start_round` (Round 1 only), `end_match` (Host only)
- `submit_answer`, `false_start` (Player only)

### Server-to-Client Events
All envelopes include `event_id`, `event_version` (`"1.0"`), `type`, `room_id`, `match_id`, `round_id`, `player_id`, `server_timestamp`, `server_epoch_ms`, and `data`.
- `room_created`, `player_joined`, `player_left`, `lobby_updated`
- `match_started`, periodic `match_timer`, `round_preparing`, `round_countdown`, `round_started`
- `answer_accepted`, `answer_rejected`, `false_start_recorded`, `player_result`
- `round_results` (host only), role-limited `leaderboard_updated`, `match_finished`, `error`, `pong`

The host chooses a match duration (1, 2, 3, 5, 10, 15, or custom minutes) when creating the room. `start_match` starts the timer and sets a fixed UTC deadline; the host then starts Round 1, and the backend starts later rounds automatically, capping the final round at the deadline. Players receive only rank, name, and score for the top five during play; the complete leaderboard is sent only after `match_finished`.

The host creation key is a server-side secret configured as `HOST_CREATION_KEY`. Do not expose it in frontend build variables; trusted hosts enter it on the room-creation page. All subsequent host operations use the room-scoped `X-Host-Token`.
