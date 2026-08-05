# Naruto Fan Club backend

Small Flask + MongoDB server providing accounts, friends, and match relay for
the Processing game. Run this on whichever machine both players' game clients
can reach (localhost for testing on one machine, a LAN IP for two computers
on the same network, or a public host/VPS with the ports forwarded for real
internet play).

## Setup

```bash
cd server
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# edit .env: set MONGODB_URI to your Atlas connection string
```

## Run

```bash
source .venv/bin/activate
python run.py
```

This starts the REST API (default port 5000) and the TCP match relay
(default port 6001) together. Both ports need to be reachable by both
players' game clients — open them in your firewall / router if playing
across different networks.

Point the Processing sketch at this server by editing `SERVER_HOST` in
`Naruto_Fan_Club/network.pyde`.

## API summary

- `POST /signup`, `POST /login` — `{username, password}` -> `{token, username}`
- `POST /heartbeat` — keeps you marked "online" for friends (call every ~10s)
- `POST /friends/request`, `POST /friends/accept` — `{username}`
- `GET /friends`, `GET /friends/requests`
- `POST /challenges` — `{opponent}` -> `{match_id}`
- `GET /challenges/pending`, `GET /challenges/<match_id>`
- `POST /challenges/<match_id>/accept`, `.../decline`, `.../finish`
- `GET /leaderboard`, `POST /leaderboard` — `{score}`

All authenticated routes take `Authorization: Bearer <token>`.

Sessions are kept in memory (not persisted), so restarting the server logs
everyone out. This is intentionally simple for a fan project, not
production-grade auth.
