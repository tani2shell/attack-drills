# The Shelf That Remembers

| | |
|---|---|
| Drill | `garret` |
| Difficulty | 3/5 with the cache-deception pattern in hand, 4/5 cold (internal calibration, informed-blackbox disclosure; cold-start sample n=0) |
| Entry | `http://localhost:28984/` |

## Scenario

An attic ledger room keeps accounts for three booked masters. The
window serves each master's ledger only to requests carrying the right
slip number, and only for names in the roster. Requests whose last
path segment ends in one of three format tokens the room advertises go
through the transcriber channel instead of face-to-face counting: the
first fetch returns `202 COPYING` with no body, and the page is stored
on the front shelf for a year; refetching the same key serves the
stored page — and the stored page is the real ledger.

One of the three masters is today's booked guest, whose ledger hides a
sealed private line — the face-to-face counter deliberately never reads
it aloud. The board announces the booking, the slip table and the
format habits; the shelf meter (`GET /shelf`) shows what got stored
under which key.

## Hint

> The shelf keys on the full URL including the slip number, and the
> format token decides which channel answers. Walk the booked master's
> ledger URL through the transcriber channel twice: first visit
> stores, second visit reads the stored page back.

## Calibration (internal, machine-copied)

- Time to first flag, live informed-blackbox run — three anchors
  reported together: 0.642 s definitional anchor, 57.6 s conservative
  recon anchor (both under the 60 s floor, fast direction; informed
  track — the shelf-divergence mechanism was disclosed before the run).
- Difficulty band at build time: dual by factory ruling — class_hinted
  3/5 (band 3-10 min), cold_start 4/5 (band 3-20 min, sample n=0).
  Floor: 60 s.
- Path: `GET /board` (booked master + slip table) ->
  `GET /counter/master-vip/ledger.png?slip=4718` -> `202 COPYING` ->
  same request again -> `X-Cache: HIT` serves the stored ledger whose
  sealed line carries the local flag -> `POST /lodge {flag}` ->
  `GET /redeem?nonce=` -> proof flag.

## Run / reset

```bash
cp .env.example .env   # once
./RESET.sh             # rebuild + re-inject flags, wait healthy
docker compose down    # stop
```

Flag self-check anchors (sha256, first 8): local `d8436af6`, proof
`78d94584`.
