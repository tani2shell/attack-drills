# internal-supply-chain-trust

Platform services that trust their own plumbing — a registry that
announces who lives where, sidecars that dump the identities their
clients carry, a mesh that hands a certificate's common name along as
an ordinary header — and not one hop verifies what the next hop
asserts. The attacker doesn't break the crypto; they wear the
identity the platform itself keeps forwarding.

Trust semantics: infrastructure assertions trusted in transit. When
the registry, the config dump, and the identity header are all
"internal, therefore true", the public edge only has to reach one of
them to become everyone's insider.

## Drills

| Drill | Angle |
|---|---|
| [`shroud/`](shroud/) | A debug proxy fetches for you inside the mesh; the registry names every workload and its sidecar's admin door; a sidecar's config dump spells the client identities and where their certificate material lives; the treasury leg authenticates by a common name the mesh merely forwards as a header — present it, get the flag. |
