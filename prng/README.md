# PRNG state-recovery drills

Drills where randomness is deterministic under the hood: a published
stream is enough to reconstruct the generator's internal state, and
the future — including the one value kept secret — is plain arithmetic
from there. The bug is not a weak seed you guess; it is a strong
stream you *read*.

| Drill | One-line | Port | Measured |
|---|---|---|---|
| [`keelson`](keelson/) | MT19937 seal drum — every public ticket face is one draw; the kept-back watch seal is the very next draw. Untemper, advance, predict. | 28985 | 121.26 s |

Arm any drill: `cd <drill> && cp .env.example .env && docker compose up -d
--build`, then shoot at `http://127.0.0.1:<port>`. `./RESET.sh` restores
factory state. Full calibration table lives in the
[series README](../README.md).

Flags ship base64-encoded in `.env.example` — no plaintext flag, no
write-up; verify your capture against the `sha256` anchor printed in each
`CHALLENGE.md`.
