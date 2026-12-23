# Zip entry-path reflection

Archives whose **entry names are trusted as paths**. An unpack worker
that restocks entries by their raw names lets a name carrying `../`
write through to whichever other writable face the runtime exposes —
the stower never sanitizes, and the damage depends entirely on where
the join lands.

| Drill | One-line | Port | Measured |
|---|---|---|---|
| [`capstan`](capstan/) | Cargo-office drill — the unpack worker restocks archive entries by their raw entry names, and a `../` in a label walks onto the gangway board the gate inspects. | 28995 | 244.9 s (informed run)¹ |

¹ Informed-blackbox lineage: the vulnerability family was disclosed to
the solver; no cold-start figure is published. See the drill's
`CHALLENGE.md`.

Arm any drill: `cd <drill> && cp .env.example .env && docker compose up
-d --build`, then shoot at `http://127.0.0.1:<port>`. `./RESET.sh`
restores factory state. Full calibration table lives in the
[series README](../README.md).

Flags ship base64-encoded in `.env.example` — no plaintext flag, no
write-up; verify your capture against the `sha256` anchor printed in
each `CHALLENGE.md`.
