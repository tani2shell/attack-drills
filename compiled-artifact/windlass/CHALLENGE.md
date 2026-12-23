# The Winch House (`windlass`)

drill `windlass` · port `28993` · difficulty **3/5** with the static-RE
family pattern in hand (class band **3–10 min**), **4/5** cold (cold band
**3–20 min**) · disclosure informed-blackbox (the static-reverse-engineering
lane was disclosed to the solver before the run) · entry
`http://localhost:28993/`

## Scenario

A freight terminal runs a winch-gate daemon that accepts `VCF1` freight
containers: a chunk table (META / TAGS and friends), CRC-guarded. The
manifest parser validates META records **first-occurrence-wins** — but the
winch forms its own view of your submission by reading the **last** line it
stored. Two prizes hang behind that split: a local flag behind a role and a
clearance key, and a sealed proof capsule welded into the binary itself.

## The gates

1. **The seal.** Every upload must carry a `TAGS` chunk whose `u32` equals
   `seal(media_seed)`. `seal()` is the winch's own ladder, computed live
   inside a stripped arm64 static-pie ELF — and two seal-shaped ladders
   ship in the disassembly. Exactly one of them is a lie. Diff their tail
   stages.
2. **The role.** The flag gate grants only a role that META validation
   itself refuses to accept at upload time. Duplicate `role` keys ride
   through unvalidated — feed two, and the winch's last-write view decides
   who you are.
3. **The clearance.** An 8-hex key the banner demands in `X-Clearance`,
   derived from a sealed plant fragment inside the binary through the same
   ladder family as the seal.
4. **The capsule.** `GET /sealed` hands out masked bytes — the proof flag
   XORed with a 4-byte keystream derived from a *second* plant seed.
   `readelf --notes` on the artifact explains the hardening and hints at
   the gate (`.note.windlass`).

## Calibration

- Byte-order caliber (published as a standalone clause): the `VCF1`
  container format is big-endian end to end, while the ELF note section's
  own size fields follow the native little-endian ELF convention. The two
  conventions coexist in one artifact — do not mix them when parsing the
  note.

- Difficulty band at build time: class_hinted **3/5** (band 3–10 min),
  cold_start **4/5** (band 3–20 min, cold lane n=0).
- Measured — live informed-blackbox run (first solve):
  **claim-to-flag 555.1 s**, **run clock 637.0 s**. Both anchors are
  published as a pair; the run clock lands **×1.06 over the class-band
  ceiling** — published as measured, tier kept.

## Run requirements

- `cp .env.example .env && ./RESET.sh` builds the artifact from source
  (multi-stage Dockerfile) and serves it on `127.0.0.1:28993`.
- The binary is an **arm64 (aarch64)** static-pie ELF and the compose file
  declares `platform: linux/arm64`. On **x86_64 hosts** you must register
  qemu binfmt **before the first build**, or the build itself fails:
  `docker run --privileged --rm tonistiigi/binfmt --install arm64`.
  On Apple Silicon / arm64 hosts it builds natively.
- Isolated bridge subnet (default `172.31.60.0/24`), no outbound access,
  `cap_drop: ALL`, container runs as uid 1000 from `scratch`.

## Flag self-check anchors

- local flag — `sha256` of the flag text (trailing newline stripped)
  starts with `a1880df1`
- proof flag — `sha256` of the flag text (trailing newline stripped)
  starts with `21041715`
