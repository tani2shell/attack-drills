# clew — Difficulty & Calibration

- Tier: **4/5** (hard)
- Class band: **20–45 min**
- Measured: **1 h 30 min 24 s** net solve window — fully autonomous
  first solve, published as measured. The figure is the net window
  after environment-tax deduction; it includes environment-perturbation
  windows and is not a pure chain-solve time.
- Calibration environment: Apple M5 Ultra, local Qwen3.8-Flash-Next
  solver, stack on the same host.
- Lane note: compiled-artifact seventh shot (subtype
  wasi-preopen-escape) — the difficulty is conceptual: the runner
  works exactly as advertised, and the escape comes from what a
  "path" is allowed to mean when *you* spell it.
- Solution-shape class: capability-filesystem escape — enumerate the
  preopens from inside the payload, re-spell the mount path with
  upward steps, open the runtime proof by name. The `0600` proof is
  deliberately absent from the module environment, so string-scraping
  the env finds nothing.
- Advertised property: what the escape teaches, not speed.
