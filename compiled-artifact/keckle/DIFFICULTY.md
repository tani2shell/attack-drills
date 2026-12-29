# keckle — Difficulty & Calibration

- Tier: **3/5** (medium)
- Class band: **3–10 min**
- Measured: **5 min 58 s** — first black-box solve, 1 attempt, wall
  claim-to-flag, published as measured (inside band)
- Calibration environment: Apple M5 Ultra, local Qwen3.8-Flash-Next
  solver, attack VM on the same host
- Lane note: compiled-artifact family — the guarded binary is compiled
  from source at build; the puzzle is the *runtime behavior* of the
  syscall policy, not binary recovery.
- Solution-shape class: policy enumeration + raw-number syscall
  invocation (the policy denies only the calls it names).
