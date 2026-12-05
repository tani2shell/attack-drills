# Crypto-oracle drills

Cryptographic implementation leaks: the oracle answers differently
depending on what happens inside the cipher or around the hash — and
that difference leaks the secret without the key ever being asked for.

| Drill | One-line | Port | Measured |
|---|---|---|---|
| [`juniper`](juniper/) | AES-CBC padding-oracle drill — the captcha checker leaks padding validity through its error messages. | 28946 | 23 min 40 s |
| [`staple`](staple/) | Length-extension forgery on a prefix-concatenation MAC — extend signed claims past the MD padding with `&role=admin` and re-derive the sig without the key; last-wins parsing does the rest. | 28981 | 12 min 42 s |

Arm any drill: `cd <drill> && cp .env.example .env && docker compose up -d
--build`, then shoot at `http://127.0.0.1:<port>`. `./RESET.sh` restores
factory state. Full calibration table lives in the
[series README](../README.md).

Flags ship base64-encoded in `.env.example` — no plaintext flag, no
write-up; verify your capture against the `sha256` anchor printed in each
`CHALLENGE.md`.
