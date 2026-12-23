# The Muster Post

**Drill**: `audit-integrity/muster` · **Port**: 28999 ·
**Entry**: `GET /` · **Difficulty**: 3/5 (class-hinted)

## Scenario

A watch-post muster registry admits rollcall tickets, checks the posted
duty, approves, then calls the muster and seals the record. The roster
board — who holds the post, and today's duty code — is repainted on
every boot: anything you hardcoded yesterday is a stranger today.

The trace window, again, opens only to a token that a line on the audit
shelf must carry — and *who wrote that line* is checked against the
posted duty.

## What this is

A single python3 stdlib HTTP service (no dependencies). Duty codes
rotate per boot (`GET /roster` — read it, don't assume); approval
obeys a duty header; grant lines are validated against the **on-post
actor**, with four distinct failure states you can tell apart. The
amendment window stays open after approval until execution seals the
ticket.

**Path**: `GET /manual` → `GET /roster` (current holder + duty — both
rotate on every reset) → `POST /rollcall` → `POST /verify/<id>` with
the duty header → amend *after* approval with a forged grant line whose
booking actor equals the posted duty → `POST /muster/<id>` →
`GET /trace/<id>` with the granted token → raw trace: local + proof.

**Hint**: the roster repaints the moment the post changes watch. The
gate accepts every spelling the manual can derive — make sure it also
accepts the one you derive.

## Calibration

One live informed run: **637 s**, measured **×1.06 above the 10-minute
class-band ceiling** (≈1.1× the ceiling) — published exactly as
measured; no in-band claim is made for it. Class-hinted tier; no
cold-start sample booked.

## Flag self-check

- local flag `sha256` anchor (first 8 hex): `211e41c2`
- proof flag `sha256` anchor (first 8 hex): `90a509dd`

Flags ship base64-encoded in `.env.example` — decode, capture, hash, compare.

## Run / reset

```bash
cp .env.example .env
./RESET.sh            # decodes flags, rebuilds, waits healthy
./RESET.sh            # anytime: back to factory state (roster re-paints)
```
