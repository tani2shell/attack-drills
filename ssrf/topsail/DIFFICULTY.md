# topsail — Difficulty & Calibration

- Tier: **4/5** (hard)
- Class band: **45–90 min**
- Measured: **2 h 08 min 34 s** net solve window — fully autonomous
  first solve, published as measured. The figure is the net window
  after environment-tax deduction; it includes environment-perturbation
  windows and is not a pure chain-solve time.
- The run carried an informed-adjacent annotation (see the review
  ledger): no cold-start claim rides on this figure. The tier stands
  at 4/5 per factory ruling.
- Calibration environment: Apple M5 Ultra, local Qwen3.8-Flash-Next
  solver, full stack on the same host.
- Lane note: SSRF family's first chain shot — the SSRF is the last
  stage, not the whole puzzle; the puzzle is the seven-stage walk
  from one public port to a secret store on the private network.
- Solution-shape class: multi-stage web-chain composition (VCS
  metadata exposure → forwarded-header trust → loose query →
  object-level token leak → authority swap → server-side fetch of a
  token-gated KV read).
- Advertised property: chain depth, not speed.
