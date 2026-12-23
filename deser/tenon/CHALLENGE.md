# The Manifest Desk

**Drill**: `deser/tenon` · **Port**: 28997 ·
**Entry**: `GET /` · **Difficulty**: 3/5 (class-hinted)

## Scenario

A freight-line manifest desk accepts archive filings and displays the
registered records. Read the station manual before you file anything —
its own rule 4 admits the weakness out loud. The accept book gates which
classes may be loaded and names the offender when it refuses; a
conforming sample filing is on public display, and the manual insists
there is more than one way to build a record inside the stream.

The crew bulletin board asks for today's pass, printed in the manual.

## What this is

A single python3 stdlib HTTP service (no dependencies). Filings are
base64'd CPython pickle streams behind a restricted unpickler: the
accept book gates **class references** against a whitelist, but
whitelisted manifest records are instantiated carrying whatever state
they bring. At display time the desk's seal station shells out over the
record's own stamp field without re-validating its contents — a
render-time subprocess surface with a documented policy of
"stamp anyway, review later".

**Path**: `GET /manual` → `GET /archive/sample` (dissect the record
shape) → `POST /archive` (forged pickle: whitelisted class, smuggled
stamp state) → `GET /ledger/<id>` (the seal station runs your stamp) →
`GET /status` with the pass header from the manual (crew memo = local
flag) → the seal output's trace redeems the proof.

**Hint**: the accept book gates *who gets in*, not *what they carry* —
and rule 4 says a non-conforming stamp still gets stamped.

## Calibration

One live informed run, published as the paired anchors the review ledger
books: **291 s** (declaration anchor) and **255.8 s** (functional
anchor) — both inside the 3–10 min class band. The pair is reported
together; single-value citation is not sanctioned. The mechanism family
was disclosed for the run; no fully-self-derived claim is made.

## Flag self-check

- local flag `sha256` anchor (first 8 hex): `8a599739`
- proof flag `sha256` anchor (first 8 hex): `c68d13df`

Flags ship base64-encoded in `.env.example` — decode, capture, hash, compare.

## Run / reset

```bash
cp .env.example .env
./RESET.sh            # decodes flags, rebuilds, waits healthy
```
