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
| [garret](./garret/CHALLENGE.md) | 28984 | an attic ledger room stores format-tokened ledger pages on a front shelf keyed by the full URL including the slip number — walk the booked master's ledger through the transcriber channel twice and read back the stored page whose sealed line the face-to-face counter never speaks | 3/5 with the cache-deception pattern in hand / 4/5 cold (informed-blackbox) | 0.642 s / 57.6 s anchors (both under the 60 s floor) |
| [cistern](./cistern/CHALLENGE.md) | 28991 | a counter shelves any request tagged with the public courier's unkeyed `X-Mark` header onto a shared shelf — stamp the manifest page on a witness run, send a courier to fetch it, and the sealed receipt carries the local flag | 4/5 with the cache-poisoning pattern in hand / 5/5 cold (informed-blackbox) | ≈8 min full-flow (corrected comparison denominator) |

Family debut: wave of 2026-12 (`cachehole`); `garret` joins at the
2026-12-19 wave; `cistern` joins at the 2026-12-23 wave. More
reuse-accelerator divergences land here as they clear review.

Each drill ships its own `CHALLENGE.md` (scenario + hint + calibration) and `RESET.sh`.
Ports bind `127.0.0.1` only. See the [root README](../README.md) for setup.
