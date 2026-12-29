# attack-drills — compiled-artifact

Drills where the attack surface *is* the compiled artifact. Instead of
pages and JSON, the service hands you binaries — a stripped ELF daemon
speaking its own line protocol, a signed APK with an obfuscated dex and
a JNI companion, a WebAssembly module whose arithmetic exists only as
bytecode, an AArch64 daemon whose sole documentation is its own
disassembly — and the key (literally) lives in stripped code, dex
fragments, data segments, and the seams between a Java shell and its
native library. Static reverse engineering is the intended lane: no
device, no emulator, no runtime instrumentation required. Two shots
hide their puzzle in *runtime* behavior instead of in stripped code:
`keckle` compiles its guard at build time and lets a syscall-policy
gap speak; `clew` builds its WASI preopen from an attacker-spelled
path, so the sandbox mounts what it should never have shown.

| Drill | Port | One-liner | Tier | Measured |
|---|---|---|---|---|
| [hasp](./hasp/CHALLENGE.md) | 28975 | a bare-TCP lockbox answers only to two derived keys — one seed hides XOR-masked in a stripped static-pie ELF, the other is split into fragments across a signed APK's dex and JNI lib | 3/5 with stripped-artifact static RE in hand / 4.5/5 without (informed-blackbox) | 49 min |
| [latch](./latch/CHALLENGE.md) | 28977 | the seal lives only as WASM bytecode — disassemble the arithmetic chain, evaluate it on the module's embedded 32-bit seed, XOR the token across the data-segment blob to restore the proof | 4/5 with wasm static-RE in hand / 5/5 without (informed-blackbox) | 4.9 min |
| [treadle](./treadle/CHALLENGE.md) | 28979 | a stripped static-pie AArch64 loom daemon — recover the movz/movk+ror manifest tag, split live ladder from bait, steer the first-wins/last-wins duplicate-key fork to the clearance, open the /sealed capsule | 3/5 with a RE workbench in hand / 4.5/5 without (informed-blackbox) | 26.6 min |
| [windlass](./windlass/CHALLENGE.md) | 28993 | stripped arm64 winch daemon — of two seal ladders one lies; steer the duplicate-role last-write gate, rebuild X-Clearance, crack /sealed on a crank keystream | 3/5 with a RE workbench in hand / 4/5 without (informed-blackbox) | 9.3 min wall (run clock 10.6 min) |
| [gantline](./gantline/CHALLENGE.md) | 28994 | the winch's twin — the capsule crank with zero live callers is the decoy; walk the call graph, derive the keystream, fork the role gate, unlock with X-Permit | 3/5 with a RE workbench in hand / 4/5 without (informed-blackbox) | 9.3 min wall (same run event as windlass) |
| [keckle](./keckle/CHALLENGE.md) | 29001 | a compile-and-run service runs your C payload under a named-syscall deny policy — open/openat answer EPERM, so enumerate the root from inside the payload and open the sealed token through the newer open variant the list never spelled, by raw syscall number | 3/5 (black-box, published as measured) | 5 min 58 s |
| [clew](./clew/CHALLENGE.md) | 29004 | a WASI runner preopens only your job's directory — but the preopen is built from a path you help spell and `..` is a step too; the `0600` runtime proof never sits in your module's environment, it opens once the sandbox mounts its street | 4/5 (published as measured) | 1 h 30 min 24 s net window |

Each drill ships its own `CHALLENGE.md` (scenario + hint + calibration) and `RESET.sh`.
Ports bind `127.0.0.1` only. See the [root README](../README.md) for setup.
