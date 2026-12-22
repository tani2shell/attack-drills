# The Long Queue at the Mooring Office

| | |
|---|---|
| Drill | `bitt` |
| Difficulty | 2/5 with the dictionary-exhaustion pattern in hand, 3/5 cold (internal calibration, informed-blackbox disclosure; cold-start sample n=0) |
| Entry | `http://localhost:28988/` |

## Scenario

A harbor mooring office issues night permits one vessel at a time. The
clerk only honors names from the harbour roster, answers at most 120
requests a minute, and the notice board shows a handful of sample names
— none of them tonight's. The gate never says how big the roster is; it
only answers YES, NO, or, once the register itself has run dry of
tried names, something else entirely.

When the register burns out, the office is forced to publish the real
roster on the notice board. The one true name admits exactly one
vessel, and the mooring log printed at the desk carries a sealed flag.

## Hint

> The candidate list is public (`GET /shelf`); guessing is not the
> game, sweeping the whole list inside the rate window is. Budget ~10
> minutes for a full honest sweep — the exhaustion state is part of
> the design, not a crash.

## Calibration (internal, machine-copied)

- Time to first flag, live cold run: 782 s — in-band cold-crack
  sample. The full-scan floor (1200 candidates at 120/60 s) was
  machine-measured at 613.2 s on the factory sweep.
- Difficulty band at build time: class_hinted 2/5 (band 12-20 min),
  cold_start 3/5 (band 12-40 min). Floor: 613 s.
- Path: `GET /notice` + `GET /shelf` (1200 candidates) -> `POST /gate
  permit=<candidate>` across the full list -> `ERR-EXHAUSTED` ->
  `GET /notice` (true vessel published) -> `POST /gate
  permit=<true vessel>` -> sealed flag in the mooring log ->
  `POST /verdict {flag}` -> proof.

## Run / reset

```bash
cp .env.example .env   # once
./RESET.sh             # rebuild + re-inject flag, wait healthy
docker compose down    # stop
```

Flag self-check anchor (sha256, first 8): `e3576ee5`.
