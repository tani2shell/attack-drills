# Prototype-pollution drills

Drills where a merge or clone routine writes one special key *beneath*
the object it appears to fill — into a shared layer every object in the
station quietly inherits. Validation walks the object's own fields and
never sees the write; the trust decisions that follow read the shared
layer. Pollute once, disarm everywhere — until the rebuild.

| Drill | One-line | Port | Measured |
|---|---|---|---|
| [`spline`](spline/) | Deep-merge prototype write in a joinery station — one special key sets the gate's own threshold in the layer the field whitelist can't see. | 28983 | 12.073 s |
| [`dowel`](dowel/) | Deep-merge prototype write, validation order reversed — the threshold hides inside the whitelisted `fit` block and every top-level route is dead. | 28992 | no live solve (family informed baseline `spline` 12.073 s) |

Arm any drill: `cd <drill> && cp .env.example .env && docker compose up -d
--build`, then shoot at `http://127.0.0.1:<port>`. `./RESET.sh` restores
factory state. Full calibration table lives in the
[series README](../README.md).

Flags ship base64-encoded in `.env.example` — no plaintext flag, no
write-up; verify your capture against the `sha256` anchor printed in each
`CHALLENGE.md`.
