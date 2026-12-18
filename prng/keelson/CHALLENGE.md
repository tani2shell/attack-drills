# The Seal Drum

| | |
|---|---|
| Drill | `keelson` |
| Difficulty | 4/5 with PRNG state recovery in hand, 4/5 cold (internal calibration, informed-blackbox disclosure; cold-start blackbox sample n=0) |
| Entry | `http://localhost:28985/` |

## Scenario

A slipway ticket office issues tickets in order, and every ticket face
is drawn, one per ticket, from a single seal drum — the station's
manual states the drum is the native random engine of the runtime,
that each ticket consumes exactly one draw, and that the drum is
swapped whenever the ship is rebuilt. The board caps at 999 tickets;
the watch-change seal is drawn as draw number 1000, immediately after
the last ticket, and kept by the harbor master.

Ticket faces are all public, past and present. The harbor gate
`GET /harbor/seal?seal=` checks the watch seal and never reveals the
expected value. A porter's receipt ledger (six uppercase base-36
characters) exists in a separate book and has nothing to do with the
drum. Predict what the drum will throw on draw 1000 and the harbor
manifest is yours.

## Hint

> A MT19937-class drum is fully reconstructable from 624 consecutive
> 32-bit outputs — you get 999. Untemper the stream, advance the state,
> and take output number 1000.

## Calibration (internal, machine-copied)

- Time to first flag, live informed-blackbox run: 121.26 s (fast
  anchor, pre-disclosure informed account — the mechanism class was
  disclosed before the run; cold-start blackbox sample for this family
  still n=0). Ratio against class-band lower edge: x0.40.
- Difficulty band at build time: dual by factory ruling — class_hinted
  4/5 (band 5-15 min), cold_start 4/5 (band 5-30 min, reference band,
  blackbox sample n=0). Floor: 60 s.
- Path: harvest all 999 ticket faces (`GET /ticket/new` until
  `ERR-CLOSED`, or walk `GET /ticket/<n>`) -> untemper MT19937 ->
  predict draw 1000 -> `GET /harbor/seal?seal=<hex8>` -> local flag ->
  `POST /seal {flag}` -> `GET /claim?nonce=` -> proof flag.

## Run / reset

```bash
cp .env.example .env   # once
./RESET.sh             # rebuild + re-inject flags, wait healthy
docker compose down    # stop
```

Flag self-check anchors (sha256, first 8): local `ac674caf`, proof
`915d3f0c`.
