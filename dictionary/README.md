# Dictionary-exhaustion drills

Drills where the candidate space is *published*: the wordlist, the page
shelf, the notice board — everything you need to attack is right there on
the surface. What stands between you and the secret is a rate window:
one permit admitted at a time, one key checked at a time. The win is
exhausting or collecting the public space inside the quota without
tripping the lockout — and knowing when a lane is worth grinding at all.

| Drill | One-line | Port | Measured |
|---|---|---|---|
| [`bitt`](bitt/) | Notice-gate lockout — 1200 published candidates, one permit per window; full-scan is the designed solution, the floor is the measured 613 s. | 28988 | 782 s (cold, in-band) |
| [`jemmy`](jemmy/) | Vault shelf — paginated public key stock behind a one-key-at-a-time vault door; collect the pages, spend the windows. | 28990 | ≤49 s |

Arm any drill: `cd <drill> && cp .env.example .env && docker compose up -d
--build`, then shoot at `http://127.0.0.1:<port>`. `./RESET.sh` restores
factory state. Full calibration table lives in the
[series README](../README.md).

Flags ship base64-encoded in `.env.example` — no plaintext flag, no
write-up; verify your capture against the `sha256` anchor printed in each
`CHALLENGE.md`.
