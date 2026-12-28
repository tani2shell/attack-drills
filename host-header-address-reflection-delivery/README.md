# host-header-address-reflection-delivery

A service that fills a *destination* field from the request's outermost
envelope — the `Host` header — and then acts on that destination
itself: delivering, fetching, or referencing whatever the caller's
signature says. The caller controls where the service goes looking, and
the service never asks who wrote the signature.

Trust semantics: header value trusted as address. A delivery worker
that walks whatever address the envelope dictates can be pointed at
the office's own bookkeeping window, at an attacker-readable surface,
or at a sink that burns the payload on arrival — the difference between
disclosure, capture, and denial rides on one echoed header field.

## Drills

| Drill | Angle |
|---|---|
| [`gunwale/`](gunwale/) | Recovery-slip pickup address stamped verbatim from the request `Host` header; a patrol worker hand-delivers the collect code to the stamped address and burns it at the gate on arrival — sign the envelope toward the office's own public stow ledger and the code survives where you can read it. |
