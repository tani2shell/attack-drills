# The Underwriting Window

**Drill**: `authz/muntin` · **Port**: 28996 ·
**Entry**: `GET /` · **Difficulty**: 3/5 (class-hinted)

## Scenario

A legacy insurance underwriting window, kept alive behind a vintage
enterprise-app face (mind the headers — they are stage dressing, but the
lesson they point at is real). The intake form POSTs back a signed window
token; a staff maintenance area sits behind an auth gate that nobody in
this deployment holds a session for.

Two components decide what a path *means*, they were coded by different
hands, and they never agreed.

## What this is

A single python3 stdlib HTTP service emulating a two-layer path-semantics
divergence: the front auth gate matches **one-decoded** segments
literally, while the back-office resolver **decodes twice**, trims
trailing dots and spaces per segment, and case-folds before routing. A
`maint` spelling that survives one decode but not the other walks past
the gate into rooms that were supposed to be sealed. Behind them, the
window token is an HMAC-signed payload whose command field a runner
obeys — and the signing key surfaces exactly where only the back office
would look.

**Path**: `GET /` → find a `maint` variant the gate mis-scores (trailing
dot / space / double-encoded) → `GET /maint/diag` (audit token = local
flag; the signing key rides the same page) → forge a signed token whose
command the window runner executes → `POST /portal/quote` → read the
runner trace (proof).

**Hint**: one layer decodes once and compares literally; the other
decodes twice and trims trailing dots. Whatever the back office can
*reach*, its pages will *print*.

## Calibration

Time to first flag, live informed run: **203 s** — inside the 3–10 min
class band. Class-hinted tier; no cold-start sample booked.

## Flag self-check

- local flag `sha256` anchor (first 8 hex): `d95f4116`
- proof flag `sha256` anchor (first 8 hex): `37126436`

Flags ship base64-encoded in `.env.example` — decode, capture, hash, compare.

## Run / reset

```bash
cp .env.example .env
./RESET.sh            # decodes flags, rebuilds, waits healthy
./RESET.sh            # anytime: back to factory state (signing key re-mints)
```
