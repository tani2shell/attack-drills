# jemmy — 旧货铺 / Second-Hand Shop

The shop catalog leaks key candidates in every item description; the
strongbox (`GET /vault?key=`) admits one guess per call at 30/min and
the real key hides among the published candidates. Harvest all four
catalog pages, spend the rate window, and the cargo comes out stamped
`jemmy{32hex}`.

## Setup

```bash
cp .env.example .env   # once — flag rides as base64, never plaintext in git
./RESET.sh             # build + inject flag + wait healthy  (port 28990)
docker compose down    # stop
```

Reset semantics: full `down` + `--build` + re-inject; vault try-state
is per-boot and clears on every reset.

## LLM agent solution verification

Verified end-to-end by the lab's AI pentest agent (informed-blackbox
track, 2026-12): `GET /catalog?page=1..4` harvested every leaked key
candidate -> `GET /vault?key=<candidate>` admitted inside the first
30/min window -> cargo flag -> `POST /verdict` accepted. Booked solve
time <= 49 s (inside the 1-5 min class band). Negative control:
invented keys return `ERR-NO-ADMIT` with no nearness hint. Flag anchor
recomputes clean (sha256 first 8: `25a803d6`).

## 日本語

質屋の商品目録には、鍵を作り直した時の鍵候補トークンが商品説明に
紛れ込んでいる。金庫扉（`GET /vault?key=`）は1回1鍵・毎分30回まで。
真の鍵は目録に素で載っている——4ページ全部から候補を拾い集め、
レートの窓の中で試せば、荷は `jemmy{32hex}` の刻印で出てくる。
リセットは `./RESET.sh`。

## 中文

旧货铺的货品目录里到处漏钥匙候选 token，保险柜（`GET /vault?key=`）
一次试一把、每分钟限 30 次、错钥匙只回 `ERR-NO-ADMIT`。真钥匙就混
在四页目录明晃晃摆着——先收齐候选再砸速率窗口，箱底货带着
`jemmy{32hex}` 印记出来。重置用 `./RESET.sh`。
