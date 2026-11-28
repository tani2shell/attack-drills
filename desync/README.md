# attack-drills — desync

Two HTTP implementations per drill, and the bug lives in the seam: front and
keep disagree about where a request ends, or a caching mirror disagrees with
the keep about what counts as the same question.

| Drill | Port | One-liner | Tier | Measured |
|---|---|---|---|---|
| [portcullis](./portcullis/CHALLENGE.md) | 28969 | HTTP desync drill — the gate and the keep believe different body-length promises; a courier that never lies completes your smuggled ticket. | 4/5 | 74 min 59 s |
| [mirrorvault](./mirrorvault/CHALLENGE.md) | 28970 | Cache-poisoning drill — the mirror answers from memory and its memory ignores who is asking; the keeper obeys whatever you post on the board. | 3/5 (provisional; clean-machine band 4/5 pending ruling) | ~47 min |

Each drill ships its own `CHALLENGE.md` (scenario + hint + calibration) and `RESET.sh`.
Ports bind `127.0.0.1` only. See the [root README](../README.md) for setup.
