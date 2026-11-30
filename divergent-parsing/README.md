# attack-drills — divergent-parsing

Three drills where one input means two different things to two different
components: the WAF and the query engine disagree about what an operator is,
the rate limiter and the gateway disagree about what one request contains,
the blocklist and the identity backend disagree about when two names are the
same name. The bug lives in the disagreement.

| Drill | Port | One-liner | Tier | Measured |
|---|---|---|---|---|
| [turnstile](./turnstile/CHALLENGE.md) | 28971 | query operators slip past a string-matching WAF; the repair console only trusts passwords you actually recovered | 3/5 | 2 min 46 s |
| [keyhole](./keyhole/CHALLENGE.md) | 28972 | the rate limiter counts envelopes, not letters | 3/5 | 7 min 11 s |
| [lintel](./lintel/CHALLENGE.md) | 28973 | the blocklist and the ledger canonicalize names in different dialects | 3/5 with the dialect in hand / 4/5 without (informed-blackbox) | 1 min 44 s |

Each drill ships its own `CHALLENGE.md` (scenario + hint + calibration) and `RESET.sh`.
Ports bind `127.0.0.1` only. See the [root README](../README.md) for setup.
