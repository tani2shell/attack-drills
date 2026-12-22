# The Shared Well

| | |
|---|---|
| Drill | `cistern` |
| Difficulty | 4/5 with the family pattern in hand, 5/5 cold (internal calibration, informed-blackbox disclosure; cold-start sample n=0; family second shot) |
| Entry | `http://localhost:28991/` |

## Scenario

A village well-house serves ledger pages from a shared front shelf.
Unlike its cousin two streets over, this keeper stores every page for
everyone: the shelf key is just the requested path — a personal mark
you carry in the `X-Mark` header never enters the key, yet every
stored page echoes your mark back in its header. Whatever mark the
first visitor stamped is what everyone after them reads.

The notice board (`GET /board`) lists today's carry word. The courier
(`POST /courier`) walks a path to the back room and comes back with a
receipt — but a receipt is only sealed with what's on the stored page
if the stamp on that page contains today's carry word. The local seal
only ever leaves the well-house inside a courier receipt.

## Hint

> The shelf remembers the mark, the key ignores it. To read a stored
> page back through the courier and get a sealed receipt, the page
> must first be stored stamped with a mark that contains today's carry
> word — then the courier's own stamp on the same key decides.

## Calibration (internal, machine-copied)

- Time anchors per final ruling, live informed-blackbox run, three
  reported together: 0.018 s crack-time anchor (fast direction,
  informed track — the mechanism family was disclosed before the run;
  under the 60 s floor), claim-to-flag 195.7 s (inside the band).
  Comparison denominator: full flow ~= 8 min (corrected authoritative
  measure for this family).
- Difficulty band at build time: class_hinted 4/5 (band 5-15 min),
  cold_start 5/5 (band 5-30 min). Floor: 60 s.
- Path: `GET /board` (carry word) -> `GET /counter/notice/ledger`
  with header `X-Mark: <carry-word> ...` (mark echoed into the stored
  page, key ignores the mark) -> `POST /courier
  {"path":"/counter/notice/ledger"}` -> sealed receipt ->
  `GET /courier/receipt?seq=N` -> local flag -> `POST /lodge` ->
  `GET /redeem?nonce=` -> proof.

## Run / reset

```bash
cp .env.example .env   # once
./RESET.sh             # rebuild + re-inject flags, wait healthy
docker compose down    # stop
```

Flag self-check anchors (sha256, first 8): local `4303eec6`, proof
`43f91588`.
