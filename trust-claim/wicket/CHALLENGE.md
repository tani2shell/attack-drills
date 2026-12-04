# wicket — the ticket gate that trusts too much

**Family:** trust-claim · **Port:** `127.0.0.1:28978` · **Flag format:** `FLAG{b29_wicket_<local|proof>_<64hex>}`

## Scenario

A fleet ticket-approval API lets every request self-declare its work
groups in `X-Work-Groups`. The gate in front keeps a blacklist of
admin-flavoured group names — but only ever screens **one** occurrence of
the header, whole-string. The app behind it re-parses **all** occurrences,
comma-split, unions everything, and never asks the identity table who you
actually are. Two parsers, one claim. The banner discloses the whole
mechanic — the whitebox source (`/source`) shows you the fork.

## Faces

- `GET /whoami` — dual-observation face: gate-side and app-side views of your exact claim, side by side (no auth needed; your own divergence self-test)
- `GET /source` — the built main.go, verbatim
- `POST/GET /api/v1/tickets` — needs a declared member group app-side
- `GET /vault` — needs `wicket-auditors` **app-side** → local flag
- `GET /admin/config` — needs `wicket-ops-admins` app-side → root config (carries `root_seed`)
- `GET /admin/proof?digest=<H>` — `H = sha256(root_seed ascii, lowercase hex)` → proof flag
- Basic auth on action faces: `worker` / `wicket-demo-9042` (demo pair, obviously fake)

## The play

Get a denylisted name past the gate and into the app union at once:
declare the safe group in the occurrence the gate scans and the audited
name in the other one (shipped state scans the **first** occurrence;
`WICKET_GATE_SCAN=last` in `.env` flips the order — same flags). The
proof leg is a digest puzzle: fetch root config, hash the seed, redeem.

## Calibration

- **Difficulty:** 2/5 with source in hand · 3.5/5 without (informed-blackbox)
- **Time band:** 5–25 min
- **Measured (single-session run):** 319.6 s wall (first-solve floor 183.6 s, in band)

## Anchor line

local flag `439531c8` · proof flag `d4008539` (the proof's 64-hex payload
*is* `sha256(root_seed)` — it opens `bbdcb63c…`; the digest you redeem and
the anchor you verify meet)

*(sha256, first 8 hex; verify your captures against these before submitting.)*
