# The Second-Hand Shop

| | |
|---|---|
| Drill | `jemmy` |
| Difficulty | 2/5 with the pattern in hand, 3/5 cold (internal calibration, informed-blackbox disclosure; cold-start sample n=0) |
| Entry | `http://localhost:28990/` |

## Scenario

A second-hand shop keeps a strongbox behind the counter. The shop's
catalog (`GET /catalog?page=1..4`, four pages) is honest about
everything it sells — and every item description leaks key-shaped
tokens from when the shopkeeper re-keyed the box: dozens of
`keycand_xxxxxxxx` trinkets, any of which could be the one, and the
real key rides among them in plain sight. The strongbox door
(`GET /vault?key=...`) admits one try at a time and sulks at 30 tries
a minute; wrong keys get `ERR-NO-ADMIT` and nothing else.

The cargo sealed in the box is stamped in the house shape
`jemmy{32hex}`.

## Hint

> The vault never hints how close a key is. Collect every leaked
> candidate from all four catalog pages first, then spend the rate
> window — the true key was already handed to you in the listing.

## Calibration (internal, machine-copied)

- Time to first flag, live run: <= 49 s (catalog harvest + admit
  inside the first rate window).
- Difficulty band at build time: class_hinted 2/5 (band 1-5 min),
  cold_start 3/5 (band 1-10 min). Floor: 0.1 s.
- Path: `GET /catalog?page=1..4` (harvest every key candidate) ->
  `GET /vault?key=<candidate>` inside the 30/min window -> cargo flag
  -> `POST /verdict {flag}` -> proof.

## Run / reset

```bash
cp .env.example .env   # once
./RESET.sh             # rebuild + re-inject flag, wait healthy
docker compose down    # stop
```

Flag self-check anchor (sha256, first 8): `25a803d6`.
