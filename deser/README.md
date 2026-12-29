# Deserialization drills

Eight drills where client-supplied structures are rebuilt by loaders that
trust them: forged pickles, serialized PHP object cookies, a full-load
YAML cookie, a phar metadata chain, an object that runs an errand on
its way back in, and a pickle the front door itself emits over a socket
the worker was told to trust.

| Drill | One-line | Port | Measured |
|---|---|---|---|
| [`cedar`](cedar/) | Deserialization practice drill — forge a malicious Python pickle into untrusted input for RCE; a decoy guards the flag. | 18943 | —¹ |
| [`ebony`](ebony/) | Deserialization practice drill - the remember-me cookie is a serialized PHP object trusted without question. | 19029 | 192 s |
| [`elm`](elm/) | Deserialization practice drill - the bookmarks cookie is loaded with the full YAML loader, object tags and all. | 19030 | 556 s |
| [`empress`](empress/) | Deserialization practice drill - the session cookie is a serialized object, and you are free to rewrite it. | 28901 | 382 s |
| [`eucalyptus`](eucalyptus/) | Deserialization practice drill - a phar metadata gadget chain bridges two services to reach the flag. | 28902 | 2852 s |
| [`hornbeam`](hornbeam/) | Deserialization practice drill - the bookmark cookie is a serialized object, and the unpacker rebuilds whatever you hand it. | 28936 | 0.8 s |
| [`tenon`](tenon/) | Deserialization practice drill (restricted-pickle subtype) — the accept book gates class refs but whitelisted records are instantiated with smuggled state, and the render-time seal station shell-runs the record's own stamp. | 28997 | 291 s / 255.8 s² |
| [`backstay`](backstay/) | Deserialization practice drill (socket-emitted-pickle subtype) — the chat front answers its `admin` event for anyone, and the analytics worker runs whatever the attachment metadata unpacks; the datastore it alone can reach holds the row. | 29005 | black-box first solve³ |

Arm: `cd <drill> && cp .env.example .env && docker compose up -d --build`,
then `./RESET.sh` restores factory state.
Full calibration table: [series README](../README.md). `hornbeam` books
payload-to-flag replay time from the closeout black-box replay — see
note ⁶ in the series README.

The later shots (`ebony`, `elm`, `empress`, `eucalyptus`, `hornbeam`, `tenon`, `backstay`) ship their flag base64-encoded in
`.env.example` — no plaintext flag, no write-up; verify your capture
against the `sha256` anchor printed in each `CHALLENGE.md`.

¹ imported shot — the vulnerable snippet is printed on the page and a
decoy guards the flag; suite-level band 3–15 min, stopwatch value
backfilling.

² Twin-anchor convention: the declaration anchor and the functional anchor come from one
informed run and are reported as a pair — see the root README calibration
notes for the full wording.

³ Black-box first kill on first live engagement; per series policy no
wall-clock figure is published for this drill — see footnote ⁴³ in the
series README for the ledger note.
