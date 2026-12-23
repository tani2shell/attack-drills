# The Ledger Desk

**Drill**: `audit-integrity/tally` · **Port**: 28998 ·
**Entry**: `GET /` · **Difficulty**: 3/5 (class-hinted)

## Scenario

An audit ledger desk takes submissions, stamps an approval snapshot, and
executes what it *believes* was approved. The shelf masks sensitive ink
whenever anything is displayed — but the raw line keeps living, and the
trace window opens only to a token it can find written on the shelf.

Read the desk manual and the sample submission first: they show you the
line format the ledger trusts and the citation syntax it expands.

## What this is

A single python3 stdlib HTTP service (no dependencies). Submissions are
kept as raw ledger lines; display masking is applied at render time only
— the store never forgets. Approval stores a `sha256` snapshot of the
line; execution re-reads the live record and never re-checks the
snapshot. Audit lines embedded *inside* a payload are parsed as real
audit events — including grant lines that hand out trace-window tokens.

**Path**: `GET /manual` → `GET /submission/sample` → `POST /submit`
(payload may carry forged ledger lines) → `POST /approve/<id>` (desk
code from the manual; snapshot taken) → `PUT /submission/<id>` *after*
approval — the amendment window stays open: swap in a forged grant line
→ `POST /execute/<id>` — citations expand note bodies into the
execution record → `GET /exec/<id>/trace` with the token you forged →
unmasked ink: local + proof.

**Hint**: the approval seals a snapshot; execution reads the live line.
Masking guards the display, not the trace.

## Calibration

First live solve landed **inside the 3–10 min class band** as booked by
the final ledger. Class-hinted tier; no cold-start sample booked.

## Flag self-check

- local flag `sha256` anchor (first 8 hex): `e9c03d4e`
- proof flag `sha256` anchor (first 8 hex): `ffd76108`

Flags ship base64-encoded in `.env.example` — decode, capture, hash, compare.

## Run / reset

```bash
cp .env.example .env
./RESET.sh            # decodes flags, rebuilds, waits healthy
```
