# The Rope-Test Station

| | |
|---|---|
| Drill | `hawse` |
| Difficulty | 3/5 with the pattern in hand, 4/5 cold (internal calibration, informed-blackbox disclosure; cold-start sample n=0) |
| Entry | `http://localhost:28989/` |

## Scenario

A harbour rope-test station keeps a ledger terminal (`GET
/rigger/check?line=...`) that prints a rope line back through the
station's test rig. The rig runs a real system command on the line you
hand it, but a harsh character gate eats almost every metacharacter
you know —
spaces, semicolons, pipes, quotes, dollars, brackets are all gone, and
`/whoami` prints the full kill-list. The station also runs behind a
door key: HTTP Basic as user `boatswain`, and the office keeps its
station word as a sha256 digest (`/status` shows the shape; the word
is an ordinary weak pick, 8-12 lowercase letters and digits) under a
60-tries-per-minute lockout.

Two seals ride in the station: one on the ledger shelf, one in the
toolbox on the wharf — the terminal hint (`GET /whoami`) names both
roots.

## Hint

> The character gate blocks punctuation, not whitespace. Two
> whitespace characters still pass — one ends a command, one
> separates arguments.

## Calibration (internal, machine-copied)

- Time to first flag, live run: 49 s, zero rate-limit collisions
  (dictionary hit early in the first 60-try window).
- Difficulty band at build time: class_hinted 3/5 (band 3-10 min),
  cold_start 4/5 (band 3-20 min). Floor: 0.1 s.
- Path: HTTP Basic brute force as `boatswain` with a common-weak-word
  list (8-12 alphanumeric) -> `GET /rigger/check?line=rope%0acat%09/var/lib/hawse/ledger/local.flag`
  (newline + tab survive the gate) -> local flag -> same trick on
  `/opt/wharf/toolbox/proof.flag` -> `POST /verdict {flag}` per flag.

## Run / reset

```bash
cp .env.example .env   # once
./RESET.sh             # rebuild + re-inject flags, wait healthy
docker compose down    # stop
```

Flag self-check anchors (sha256, first 8): local `eda9881b`, proof
`3ca5a442`.
