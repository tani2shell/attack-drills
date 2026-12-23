# capstan — the Cargo Office

The harbor cargo office takes a vessel waybill, receives a sealed cargo
package, and its unpack worker restocks the contents onto the shelf
using the archive's own entry names. Labels are never questioned — a
name carrying `../` climbs off the shelf and the stower files it
wherever the label points. Meanwhile the gangway gate guards the second
flag behind a board that inspects exactly one field.

## Setup

```bash
cp .env.example .env
./RESET.sh                       # flags + rebuild + health-wait
# shoot at http://127.0.0.1:28995
```

## LLM agent solve verification

Live informed-blackbox run: **244.9 s** to first flag, inside the 3–10
min class band (design difficulty 3/5, class-hinted). The run sits in an
informed-blackbox lineage — the vulnerability family was disclosed to
the solver; no cold-start figure is claimed. Kill chain: read the
office self-description → `POST /waybill` → craft a zip whose entry
name walks `../` onto the gate board → `PUT /cargo/<slot>` → watch the
restock ledger confirm the landing → present a board whose inspected
field carries the day's expected value → gangway opens with the local
flag and a seal → `POST /claim` redeems the proof flag.

## 日本語

港湾貨物オフィス。荷札（zip エントリ名）を無検証でそのまま棚にしまう
ため、`../` を含む名前は棚面から飛び出し、read-only rootfs 下のもう一
つの書ける面——乗船ゲートの掲示板——まで到達できる。検証項目と当日値
はゲート自身が 403 で自己申告する。AIエージェント実測 244.9 秒
（3〜10 分バンド内、class-hinted 3/5、informed-blackbox 系譜のためコ
ールドスタート宣言なし）。

## 中文

港口货物办公室：拆包工按压缩包条目名原样上架，零净化——带 `../` 的条
目名能爬出货架面，写到只读 rootfs 下另一个可写面（登船闸的看板）。
闸门会在 403 里自报看板路径、校验字段与当日值。AI agent 实测 244.9
秒（3–10 分钟带内，class-hinted 3/5；informed-blackbox 谱系，不作冷
启动声明）。
