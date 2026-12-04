# latch — the bolt-box

**Family:** compiled-artifact · **Port:** `127.0.0.1:28977` · **Flag format:** `FLAG{b27_latch_<local|proof>_<64hex>}`

## Scenario

A dispatch kiosk sealed its master bolt behind a WASM module and then lost
the key. The kiosk itself is a glass house — `/source` serves its entire
python verbatim — yet the server holds only *hash constants*; the seal
arithmetic lives exclusively inside the module. The artifact is the
question paper.

## Faces

- `GET /status` — sealed state, seed width, artifact sha8
- `GET /artifact/fetch` — `latch.wasm` raw bytes (`X-Artifact-Bytes`, whole-artifact `X-Artifact-Sha256`)
- `GET /source` — the served app.py + tokens.json (constants hashed; the formula is not there)
- `POST /gate {"token": "<8hex>"}` — the local flag on match
- `POST /attest {"proof": "<flag string>"}` — echo confirmation of a restored proof

## What you need

Static disassembly of WebAssembly bytecode: recover the multi-round
arithmetic chain (rotates, mixed-width constants) from the code section,
read the embedded 32-bit SEED from the data segment, evaluate the chain
**on exactly that seed** (implementing the same math on your own seed
returns a token the gate will never accept — the seed is part of the
question), and submit the 8-hex lowercase result at `/gate`.

The proof leg: the data segment also carries an 80-byte masked blob. The
token bytes (8 hex chars, wire order) are its key. XOR back and the
proof flag falls out — then `/attest` it.

## Calibration

- **Difficulty:** 4/5 with wasm static-RE tooling in hand · 5/5 without (informed-blackbox)
- **Time band:** 20–90 min
- **Measured (single-session run):** 296.6 s wall
- Brute-forcing the 32-bit seed space against the printed token hash takes
  ≈ **4.97 days** single-threaded — RE, don't spray.

## Anchor line

local flag `d370ca10` · proof flag `eb8fa5f0` · artifact `c03dd3fc9cfe7a2423d6ce0ece8fb04afa41432b5cd32dda916fef2cab29c05a`

*(sha256, first 8 hex; verify your captures against these before submitting.)*
