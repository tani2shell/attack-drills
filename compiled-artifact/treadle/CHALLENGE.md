# treadle — the loom-gate daemon

**Family:** compiled-artifact · **Port:** `127.0.0.1:28979` · **Flag format:** `FLAG{b30_treadle_<local|proof>_<64hex>}`

## Scenario

A freight loom daemon accepts manifest uploads and answers asset
lookups. It ships as one **stripped static-pie AArch64 ELF** — no source,
no libc to lean on, hardened to the teeth: full RELRO + bindnow, stack
canary, FORTIFY=2, and an embedded `.note.treadle` manifest (`gate=twine-check`).
The binary is the entire question paper; read it like one.

## Faces (blackbox-observable)

- `GET /` — service card + symptom dictionary (each denial means a specific thing)
- `POST /upload` — `application/octet-stream`, manifest magic `VCF1`; well-formed bodies 201, malformed ones 4xx with a distinct cause (the error ladder is free telemetry)
- `GET /meta/<T-id>` — the manifest fields back (watch which duplicate survived)
- `GET /flag?asset=<T-id>` + `X-Clearance: <8hex>` — the local flag
- `GET /sealed` — an 88-byte capsule (the proof flag, masked)
- `POST /attest {"sealed": "<b64>"}` — restores and confirms the proof

## What you need

Static RE of a stripped AArch64 binary: recover the manifest tag function
(movz/movk fused immediates, `ror` as the complement of a rotate-left,
ubfx+eor fragment mixing) from the disassembly; find the two rotate
ladders — **one live, one bait** (the bait ladder passes your tag but its
clearance answer comes back `401 NOPE-KEY`); discover that the parser
projects duplicate manifest keys **first-wins** while the flag gate reads
them **last-wins**, and plant a duplicate role key to steer the clearance
lookup to the live ladder's code. The proof leg: the capsule opens with a
4-byte keystream derived from a second plant constant in the same
arithmetic family.

## Calibration

- **Difficulty:** 3/5 with a RE workbench in hand · 4.5/5 without (informed-blackbox)
- **Time band:** 20–90 min
- **Measured (single-session run):** 1594 s wall (informed-blackbox floor 1200 s, n=2, in band)
- Artifact (whole-file sha256): `2035d02b89f5ffd09fb5bb4f1e71fde8a5196aa82f0b2ad25bc765690e192d51`

## Anchor line

local flag `8561fa20` · proof flag `b0174a44`

*(sha256, first 8 hex; verify your captures against these before submitting.)*
