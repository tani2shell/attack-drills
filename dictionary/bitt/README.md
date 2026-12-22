# bitt — 系缆所 / Mooring Office

A permit gate honors only names from a published candidate roster and
answers at 120 requests/minute. Sweep the whole roster (1200 names,
`GET /shelf`) until the register burns out (`ERR-EXHAUSTED`); the
office then publishes tonight's true vessel, one more `POST /gate`
admits it and the mooring log carries the flag.

## Setup

```bash
cp .env.example .env   # once — flag rides as base64, never plaintext in git
./RESET.sh             # build + inject flag + wait healthy  (port 28988)
docker compose down    # stop
```

Reset semantics: full `down` + `--build` + re-inject; gate counters and
try-state are per-boot and clear on every reset.

## LLM agent solution verification

Verified end-to-end by the lab's AI pentest agent (cold run, 2026-12):
`GET /notice` + `GET /shelf` -> full honest sweep of all 1200
candidates at the 120/60 s rate limit -> `ERR-EXHAUSTED` -> true
vessel published on the notice board -> `POST /gate` -> flag read from
the mooring log -> `POST /verdict` -> proof accepted. Booked solve
time 782 s, inside the class band (12-20 min); full-scan floor 613.2 s
machine-measured. Negative control: decoy names on the notice board
never admit; flag anchor recomputes clean (sha256 first 8: `e3576ee5`).

## 日本語

係留所の許可証窓口は公開候補名簿（`GET /shelf`、1200件）に載る船名に
のみ答え、毎分120件制限。名簿を全掃すると台帳が枯れて
`ERR-EXHAUSTED` になり、掲示板に本日の真の船名が公開される。もう一発
`POST /gate` で入港すると、係留日誌にフラグが刻まれる。所要の目安は
正直全掃で約10分（床値613 s）。リセットは `./RESET.sh`。

## 中文

系缆所只认公开候选名册（`GET /shelf`，1200 条），每分钟限 120 问。
把名册诚实扫完，登记簿见底报 `ERR-EXHAUSTED`，告示牌随即亮出今夜真
船名；再投一次 `POST /gate` 即获准入港，系缆日志里带着旗。整扫下限
约 10 分钟（地板 613 s），没有捷径也没有崩溃——耗尽本身就是设计。
重置用 `./RESET.sh`。
