# The Mortise House

| | |
|---|---|
| Drill | `dowel` |
| Difficulty | 3/5 with the family pattern in hand, 5/5 cold (internal calibration, informed-blackbox disclosure; class grade lowered from 4/5 per maintainer review 2026-12-19; cold_start sample n=0) |
| Entry | `http://localhost:28992/` |

## Scenario

A joinery shop cuts mortises to customer specs. Every ticket is filed
with a grade (`GET /ticket/new`, then `GET /ledger`) — tonight the
shop only ever issues `journeyman` — and the foreman's rule is: a
ticket is released only when its grade meets the threshold the shop's
shared drawing layer demands. The threshold itself lives inside the
drawing layer's fitting sheet, not on your ticket.

You may splice a spec into a filed ticket. The gatekeeper checks your
spec's top-level keys against a whitelist before the splice — and the
splice then deep-merges every layer into the shop's shared drawing
layer, which every customer's ticket inherits from and which keeps
burning until the shop resets. One of the joinery family's older
tricks (a special key at the very top) dies at this gatekeeper.

## Hint

> The whitelist walks the top layer only. Deep-merge keeps walking.

## Calibration (internal, machine-copied)

- Time to first flag, live informed-blackbox run: 71.526 s — family
  second shot (the family first shot booked 12.073 s; maintainer
  review 2026-12-19 lowered the published class grade to 3/5 on this
  evidence, cold lane kept 5/5).
- Difficulty band at build time: class_hinted 3/5 (band 3-10 min,
  regenerated from the constant table after the approved lowering),
  cold_start 5/5 (band 5-30 min). Floor: 60 s.
- Path: `GET /ticket/new` -> `GET /ledger` (grade `journeyman`, fit
  defaults) -> `POST /splice {"ticket":{serial,grade,issued},
  "spec":{"fit":{"__proto__":{"required":"journeyman"}}}}` — top
  layer passes the whitelist, the deep merge writes the threshold
  through into the shared layer -> splice answer carries the local
  flag -> `POST /lodge` -> `GET /redeem?nonce=` -> proof.

## Run / reset

```bash
cp .env.example .env   # once
./RESET.sh             # rebuild + re-inject flags, wait healthy
docker compose down    # stop
```

Flag self-check anchors (sha256, first 8): local `32e156ba`, proof
`4526fbca`.
