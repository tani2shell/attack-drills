# attack-drills — trust-claim

Drills where the attack surface is **identity you declare yourself**. The
front gate and the backend app parse the same self-declared claim header
with *different* semantics, and the seam between the two parsers is the
escalation path. No memory corruption, no crypto break — just two readers
of one header that never agreed on what it means. The whitebox face is
deliberate: served source is byte-identical to the built binary's source,
and the divergence is in the text.

| Drill | Port | One-liner | Tier | Measured |
|---|---|---|---|---|
| [wicket](./wicket/CHALLENGE.md) | 28978 | a ticket gate screens ONE occurrence of your self-declared group header whole-string while the app unions ALL occurrences comma-split and never consults the identity table — plant the denylisted group where only the app sees it, then redeem the root-seed digest puzzle | 2/5 with source in hand / 3.5/5 without (informed-blackbox) | 5.3 min |

Family debut: wave of 2026-12 (`wicket`). More claim-parser divergences
land here as they clear review.

Each drill ships its own `CHALLENGE.md` (scenario + hint + calibration) and `RESET.sh`.
Ports bind `127.0.0.1` only. See the [root README](../README.md) for setup.
