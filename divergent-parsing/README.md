# attack-drills — divergent-parsing

Six drills where one input means two different things to two different
components: the WAF and the query engine disagree about what an operator is,
the rate limiter and the gateway disagree about what one request contains,
the blocklist and the identity backend disagree about when two names are the
same name, the proxy and the app disagree about which duplicate header
wins, the quote gateway and the legacy billing engine disagree about
which duplicate key in one JSON body wins, and the document gate and the
file backend disagree about how many times to URL-decode one path. The bug
lives in the disagreement.

| Drill | Port | One-liner | Tier | Measured |
|---|---|---|---|---|
| [turnstile](./turnstile/CHALLENGE.md) | 28971 | query operators slip past a string-matching WAF; the repair console only trusts passwords you actually recovered | 3/5 | 2 min 46 s |
| [keyhole](./keyhole/CHALLENGE.md) | 28972 | the rate limiter counts envelopes, not letters | 3/5 | 7 min 11 s |
| [lintel](./lintel/CHALLENGE.md) | 28973 | the blocklist and the ledger canonicalize names in different dialects | 3/5 with the dialect in hand / 4/5 without (informed-blackbox) | 1 min 44 s |
| [ward](./ward/CHALLENGE.md) | 28974 | the gate and the vault merge duplicate headers differently — only the inner view pays | 2/5 with the pattern in hand / 3.5/5 without (informed-blackbox) | 2 min 13 s |
| [barbican](./barbican/CHALLENGE.md) | 28976 | the quote gateway and the legacy billing engine fold duplicate JSON keys differently — ship by one reading, bill by the other | 3/5 with the pattern in hand / 4.5/5 without (informed-blackbox) | 2 min 02 s |
| [cremona](./cremona/CHALLENGE.md) | 28980 | the gate blacklists the once-decoded view of a path while the file backend decodes one layer deeper — encode each segment to its own decoder | 4/5 with the pattern in hand / 4.5/5 without (informed-blackbox) | 7 min 41 s |

Each drill ships its own `CHALLENGE.md` (scenario + hint + calibration) and `RESET.sh`.
Ports bind `127.0.0.1` only. See the [root README](../README.md) for setup.
