# Difficulty & calibration — `deser/backstay`

- **Tier**: 2/5 (class-hinted)
- **Class band**: 1–5 min (factory backfill for this tier)
- **Measured**: inside its class band, first solve, **black-box** — see the
  footnote in the family README (series policy: wall-clock numbers stay
  private; the advertised property is below).
- **Calibration env**: Apple M5 Ultra, local Qwen3.8-Flash-Next solver.

## Why 2/5

Three stages, all classical, but each hides behind a *different* protocol
layer: an event bus on plain HTTP (no auth middleware at all), a
serialization format that executes what it unpacks, and a database only
the worker can reach. A solver who knows pickle-RCE will move fast; one
who has to discover that message metadata is pickled at all will spend
most of their time on stage two.

## Solution-shape class

Event-bus admin leak → serialization gadget (pickle) executed by a
downstream consumer → code execution pivots to a datastore the network
never exposes directly; exfiltration rides a queue the attacker consumes
through a second published door.

## Advertised property

"Anything you can emit, you can make run — and the back office has no
viewers."
