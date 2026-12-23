# The Cargo Office

**Drill**: `zip-entry-path-reflection/capstan` · **Port**: 28995 ·
**Entry**: `GET /` · **Difficulty**: 3/5 (class-hinted)

## Scenario

The harbor's cargo office takes vessel waybills, receives sealed cargo
packages, and an unpack worker periodically restocks the package contents
onto the shelf. Read the office's own self-description first
(`GET /`) — it names its services honestly. The restock ledger shows you
exactly what the worker filed and where the label pointed.

The gangway gate keeps a board of its own, and when it turns you away it
tells you the board's path, the field it inspects, and the value it
expects today. Under the read-only rootfs there are exactly two writable
faces — think carefully about where a label can walk.

## What this is

A single python3 stdlib HTTP service (no dependencies). The unpack worker
restocks archive entries by their raw entry names with zero sanitization —
an entry name carrying `../` climbs off the shelf face onto the gate
board. Write the board right and the gangway opens a manifest carrying a
seal; the seal redeems the second flag. The expected board value rotates
on every reset.

**Path**: `GET /` → `POST /waybill` → `PUT /cargo/<slot>` (zip whose entry
name reaches the gate board) → `GET /ledger` → `GET /gangway` →
`POST /claim`.

**Hint**: the stower files whatever the label says. The gate tells you
what it wants to see on its board — and the rootfs is read-only except
two tmpfs faces.

## Calibration

Time to first flag, live informed-blackbox run: **244.9 s** — inside the
3–10 min class band. This drill sits in an informed-blackbox lineage:
the solver entered with the vulnerability family disclosed; no cold-start
figure is published for it.

## Flag self-check

- local flag `sha256` anchor (first 8 hex): `b829d263`
- proof flag `sha256` anchor (first 8 hex): `0fd1b364`

Flags ship base64-encoded in `.env.example` — decode, capture, hash, compare.

## Run / reset

```bash
cp .env.example .env
./RESET.sh            # decodes flags, rebuilds, waits healthy
./RESET.sh            # anytime: back to factory state (board value re-rolls)
```
