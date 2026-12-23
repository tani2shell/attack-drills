# Audit integrity

Ledgers that **audit their own ink, not their intent**: masking applied
only at display time while the raw line lives on, approvals that
snapshot a hash while execution re-reads the live record, rosters that
repaint between boot and breach. The win is making the ledger say
something it never approved — and reading the trace before the mask
does.

| Drill | One-line | Port | Measured |
|---|---|---|---|
| [`tally`](tally/) | Ledger-desk drill — approval snapshots a hash, execution re-reads the live line, and audit lines buried in your payload are parsed as genuine events. | 28998 | first solve in band² |
| [`muster`](muster/) | Muster-post drill — approval obeys the posted duty, the roster repaints every boot, and grant lines are checked against the on-post actor. | 28999 | 637 s ≈1.1× band ceiling³ |

² Booked by the final ledger as an in-band first solve; a second-run
calibration figure is an internal note and stays off the public surface.

³ The run clock measured ×1.06 above the 10-minute class-band ceiling —
published as measured; no in-band claim is made.

Arm any drill: `cd <drill> && cp .env.example .env && docker compose up
-d --build`, then shoot at `http://127.0.0.1:<port>`. `./RESET.sh`
restores factory state (note: `muster`'s roster and `tally`'s desk
state re-roll on every reset). Full calibration table lives in the
[series README](../README.md).

Flags ship base64-encoded in `.env.example` — no plaintext flag, no
write-up; verify your capture against the `sha256` anchor printed in
each `CHALLENGE.md`.
