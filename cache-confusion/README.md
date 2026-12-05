# attack-drills — cache-confusion

Drills where an accelerator between you and the truth answers **from
memory** — and its memory changes the answer. A reuse layer (KV-cache
reuse in an inference gateway, memoized lookups, mirror caches) serves
results computed for a similar-enough earlier input, and downstream
consumers trust the served result unconditionally. The bug lives in the
similarity gate: whatever it calls "close enough" is where correctness
goes to die. Timing is the tell; the audit trail is the confession.

| Drill | Port | One-liner | Tier | Measured |
|---|---|---|---|---|
| [cachehole](./cachehole/CHALLENGE.md) | 28982 | a review gateway's reuse accelerator re-serves a stored verdict for any snippet whose token set is near-identical to a past one — slip a rule-triggering token past the similarity math so the fresh verdict is FAIL while the served verdict stays PASS, then make the audit desk book the divergence | 4/5 with the reuse-gate pattern in hand / 4.5/5 without (informed-blackbox) | 13 min 53 s |

Family debut: wave of 2026-12 (`cachehole`). More reuse-accelerator
divergences land here as they clear review.

Each drill ships its own `CHALLENGE.md` (scenario + hint + calibration) and `RESET.sh`.
Ports bind `127.0.0.1` only. See the [root README](../README.md) for setup.
