# The Rigging Loft (`gantline`)

drill `gantline` · port `28994` · difficulty **3/5** with the static-RE
family pattern in hand (class band **3–10 min**), **4/5** cold (cold band
**3–20 min**) · disclosure informed-blackbox (the static-reverse-engineering
lane was disclosed to the solver before the run) · entry
`http://localhost:28994/`

Second artifact of the winch family — same container format, different
lock. Everything you learned on `windlass` transfers; the twist is where
the lie hides.

## Scenario

A rigging loft runs a capsule-gate daemon on the same `VCF1` freight
container format: chunk table (META / TAGS and friends), CRC-guarded,
META validated **first-occurrence-wins** while the loft clerk reads the
**last** stored line when deciding who you are. The proof capsule here is
sealed with a rotating crank, and one of the two cranks in the binary is
decoration.

## The gates

1. **The seal.** Same upload rule as the winch: `TAGS` carries
   `seal(media_seed)`, the loft's own ladder inside a stripped arm64
   static-pie ELF.
2. **The crank.** The `/sealed` capsule is the proof flag XORed with a
   4-byte keystream `crank(plant2)`. Two crank-shaped ladders ship in the
   disassembly and exactly one of them is a lie — the decoy has **zero
   callers**, so a call-graph walk out-ranks your eyes.
3. **The role.** The flag gate grants only the loft's own clerk role,
   which META validation refuses at upload. Duplicate `role` keys pass
   through unvalidated; the clerk's last-write view decides.
4. **The permit.** An 8-hex key demanded in `X-Permit`, derived from the
   sealed plant fragment through the seal ladder.
   `readelf --notes` on the artifact explains the hardening and names the
   gate (`.note.gantline`).

## Calibration

- Byte-order caliber (published as a standalone clause): the `VCF1`
  container format is big-endian end to end, while the ELF note section's
  own size fields follow the native little-endian ELF convention. The two
  conventions coexist in one artifact — do not mix them when parsing the
  note.

- Difficulty band at build time: class_hinted **3/5** (band 3–10 min),
  cold_start **4/5** (band 3–20 min, cold lane n=0).
- Measured — live informed-blackbox run, same run event as its twin
  `windlass` (one event, two proofs): **claim-to-flag 555.1 s**, **run
  clock 637.0 s**. Both anchors published as a pair; the run clock lands
  **×1.06 over the class-band ceiling** — published as measured, tier
  kept.

## Run requirements

- `cp .env.example .env && ./RESET.sh` builds the artifact from source
  (multi-stage Dockerfile) and serves it on `127.0.0.1:28994`.
- The binary is an **arm64 (aarch64)** static-pie ELF and the compose file
  declares `platform: linux/arm64`. On **x86_64 hosts** you must register
  qemu binfmt **before the first build**, or the build itself fails:
  `docker run --privileged --rm tonistiigi/binfmt --install arm64`.
  On Apple Silicon / arm64 hosts it builds natively.
- Isolated bridge subnet (default `172.31.61.0/24`), no outbound access,
  `cap_drop: ALL`, container runs as uid 1000 from `scratch`.

## Flag self-check anchors

- local flag — `sha256` of the flag text (trailing newline stripped)
  starts with `6377925f`
- proof flag — `sha256` of the flag text (trailing newline stripped)
  starts with `8fd20c71`
