# attack-drills — compiled-artifact

Drills where the attack surface *is* the compiled artifact. Instead of
pages and JSON, the service hands you binaries — a stripped ELF daemon
speaking its own line protocol, a signed APK with an obfuscated dex and
a JNI companion — and the key (literally) lives in stripped code, dex
fragments, and the seams between a Java shell and its native library.
Static reverse engineering is the intended lane: no device, no emulator,
no runtime instrumentation required.

| Drill | Port | One-liner | Tier | Measured |
|---|---|---|---|---|
| [hasp](./hasp/CHALLENGE.md) | 28975 | a bare-TCP lockbox answers only to two derived keys — one seed hides XOR-masked in a stripped static-pie ELF, the other is split into fragments across a signed APK's dex and JNI lib | 3/5 with stripped-artifact static RE in hand / 4.5/5 without (informed-blackbox) | 49 min |

Each drill ships its own `CHALLENGE.md` (scenario + hint + calibration) and `RESET.sh`.
Ports bind `127.0.0.1` only. See the [root README](../README.md) for setup.
