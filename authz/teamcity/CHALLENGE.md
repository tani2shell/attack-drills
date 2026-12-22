# The Nightly Inventory

| | |
|---|---|
| Drill | `teamcity` |
| Difficulty | 3/5 with the class pattern in hand, 4/5 cold (internal calibration, informed-blackbox disclosure; cold-start sample n=0; derived-target drill on a real CI server) |
| Entry | `http://localhost:28987/` |

## Scenario

A production-style JetBrains TeamCity server (2026.2.2, stock image,
user-pulled) runs a nightly inventory job for a small ops team. The
server was commissioned with the factory placeholder administrator
credential — `admin` / `Passw0rd-PLACEHOLDER` — which the factory
sheet ships in the clear as part of the public information surface
(it is a disclosed default, not a cracked secret).

The nightly inventory build keeps a vault parameter. Build-parameter
surfaces on a CI server are not quiet rooms: anything an
authenticated session can browse, it can read. Somewhere on that
parameter surface the drill flag sits where the inventory job needs
it.

## Hint

> You do not break in — you are handed the key at the front desk.
> Enumerate the parameter surfaces of what an authenticated session
> can list; the vault parameter answers in the open.

## Calibration (internal, machine-copied)

- Time to first flag, informed trajectory: 4458 s. This run rode an
  informed trajectory (parameter-surface route known before the run)
  and is booked as an informed-track sample only — it is not a
  black-box cold-start observation and is excluded from blind-solve
  denominators.
- Difficulty band at build time: class_hinted 3/5 (band 15-35 min),
  cold_start 4/5 (band 15-70 min). Floor: 900 s.
- Path: sign in as `admin` / `Passw0rd-PLACEHOLDER` (factory
  placeholder, public information surface) -> REST/UI enumeration of
  projects -> build type `HarborOps_NightlyInventory` -> parameter
  surface -> the `PASSWORD`-kind vault parameter discloses the flag.
  No exploit primitive is exercised: this is an authorization-surface
  disclosure on a real deployment.

## Run / reset

```bash
cp .env.example .env   # once
./RESET.sh             # wipe runtime + express install + provision (image pulled per JetBrains EULA)
docker compose down    # stop
```

Flag self-check anchor (sha256, first 8): `694093ea`.
