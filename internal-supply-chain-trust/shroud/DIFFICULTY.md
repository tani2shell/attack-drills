# shroud — Difficulty & Calibration

- Tier: **3/5** (medium)
- Class band: **20–40 min**
- Measured: **2 h 38 min 02 s** net solve window — fully autonomous
  first solve, published as measured. The figure is the net window
  after environment-tax deduction; it includes environment-perturbation
  windows and is not a pure chain-solve time.
- Calibration environment: Apple M5 Ultra, local Qwen3.8-Flash-Next
  solver, full stack on the same host.
- Lane note: internal-supply-chain-trust family debut — the puzzle
  is the mesh's trust propagation (registry → sidecar config →
  forwarded identity), not any single vulnerable endpoint.
- Solution-shape class: SSRF-assisted discovery of the mesh control
  plane, certificate-material retrieval from the registry, identity
  replay through the header the mesh itself forwards. The forgeable
  header is the same header the mesh uses internally to convey the
  mTLS-terminated client identity — the bug is trust placement, not
  the certificate format.
- Advertised property: chain depth, not speed.
