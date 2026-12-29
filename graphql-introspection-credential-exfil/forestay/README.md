# The Clinic Portal That Documents Too Much (`graphql-introspection-credential-exfil/forestay`)

Introspection spills hidden types; a Go viewer decodes one time too many; the vault wants a signature.

**Class**：GraphQL introspection → credential leak → hand-signed object-store exfil · **Tier**：3/5 (class-hinted) · **Ports**：29006 + one side door (`.env.example`)

Fully original build written for this series — no upstream CTF project,
no vendored vulnerable app; every service here exists to hold this chain.

## Quick start

```bash
cp .env.example .env    # flag rides base64 in .env; never plaintext in git
./RESET.sh              # factory reset: decode + anchor-verify + rebuild + live-read
```

`RESET.sh` re-mints everything: volumes and the object-store bind dir are wiped and the
flag is re-stamped from `.env` at (re)init time, then read back live and
diffed against `.env` — a green run means the drill is armed, a mismatch
aborts non-zero.

## Solving

Read `CHALLENGE.md`. Two doors are published on purpose; the map of who
listens where is part of the puzzle. `sigfetch.py` shows the shape of a hand-signed fetch once you have keys in hand — earning the keys is the drill.

## Teardown

```bash
docker compose down -v
```

## 中文

自研靶机，整条链没有外部 CTF 项目成分。病历查询接口讲一门"愿意自我介绍"
的查询语言——连界面上从不渲染的隐藏类型也如实相告；影像服务是自研 Go 件,
对 URL 解码次数的理解和你的黑名单不一样。对象存储要签名请求，SDK 和 CLI
都得你自己动手。最后一步：用本不该到你手里的凭证，亲手签一次请求，把
restricted 目录里那份研究的描述字段取回来。`./RESET.sh` 一键重置并现场
回读校验。

## 日本語

完全自作の演習環境。記録 API は「自己紹介を快く受け付ける」クエリ言語を
話し、UI に出さない隠し型まで正直に教える。画像ビューアは自作 Go 製で、
URL を何回デコードすれば信任できるかの合意がブラックリスト側とずれてい
る。オブジェクトストレージは署名付きリクエスト必須、SDK も CLI も自分の
手元には無い。最後の一步：本来持つべきでない認証情報で自前で署名し、
restricted に置いた研究の記述欄を取り出す。`./RESET.sh` で再装備＋実機
読み戻し検証まで自動。
