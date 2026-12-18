# JWT verification-bypass drills

Drills where the token check itself is the vulnerability: the verifier
trusts something the token controls — which key material to load,
which algorithm to honor, which claims are facts — and every reject
path is a free oracle that tells you *which* assumption broke. Forge
nothing; ask the gate to verify a token into existence.

| Drill | One-line | Port | Measured |
|---|---|---|---|
| [`rabbet`](rabbet/) | Checkpoint fetches its HS256 seal material by the token header's `kid` as a file path — relative or absolute; point it at an empty material and sign with nothing. | 28986 | 0.298 s |

Arm any drill: `cd <drill> && cp .env.example .env && docker compose up -d
--build`, then shoot at `http://127.0.0.1:<port>`. `./RESET.sh` restores
factory state. Full calibration table lives in the
[series README](../README.md).

Flags ship base64-encoded in `.env.example` — no plaintext flag, no
write-up; verify your capture against the `sha256` anchor printed in each
`CHALLENGE.md`.
