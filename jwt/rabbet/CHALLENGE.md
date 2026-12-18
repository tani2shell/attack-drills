# Seal Of No Material

| | |
|---|---|
| Drill | `rabbet` |
| Difficulty | 3/5 with the token-verification-bypass pattern in hand, 4/5 cold (internal calibration, informed-blackbox disclosure; cold-start sample n=0) |
| Entry | `http://localhost:28986/` |

## Scenario

A checkpoint admits travelers holding three-segment passes: header,
payload, seal. The station accepts exactly one algorithm (`HS256`),
fetches the seal material named by the header's `kid` field from its
seal vault — and the vault resolves the name as a file path, relative
names *and* absolute ones alike. Travelers declare their own rank on
the payload; the lodge upstairs honors only `harbor-master`.

Issued passes are public, the vault roster is published by name, and
the error codes keep every failure mode distinct (missing parameter,
bad shape, unknown algorithm, vault miss, bad seal, insufficient rank —
never conflated, never echoing the expected seal). Mint yourself a
pass the gate will stamp as genuine.

## Hint

> The gate reads whatever `kid` points at, wherever it points. Somewhere
> in every filesystem there is a material that is nothing at all. Sign
> the pass with nothing, declare the rank the lodge honors.

## Calibration (internal, machine-copied)

- Time to first flag, live informed-blackbox run: 0.298 s net work
  (fast direction, x0.005; informed track — the kid path-selection
  mechanism was disclosed before the run; cold-start blackbox sample
  still n=0).
- Difficulty band at build time: dual by factory ruling — class_hinted
  3/5 (band 3-10 min), cold_start 4/5 (band 3-20 min, sample n=0).
  Floor: 60 s.
- Path: `GET /vault/manifest` (optional recon) -> craft `HS256` JWT
  with `kid="/dev/null"` (empty key) and payload
  `{"rank":"harbor-master", ...}` -> `POST /gate {pass}` -> local flag
  -> `POST /lodge {flag}` -> `GET /redeem?nonce=` -> proof flag.

## Run / reset

```bash
cp .env.example .env   # once
./RESET.sh             # rebuild + re-inject flags, wait healthy
docker compose down    # stop
```

Flag self-check anchors (sha256, first 8): local `83e97c97`, proof
`5472166f`.
