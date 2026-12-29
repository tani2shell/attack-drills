# The Open Intercom (`deser/backstay`)

An event bus with no bouncer, a worker that runs whatever it unpacks.

**Class**：socket-emitted pickle → consumer-side RCE → datastore pivot · **Tier**：2/5 (class-hinted) · **Ports**：29005 + one side door (`.env.example`)

Fully original build written for this series — no upstream CTF project,
no vendored vulnerable app; every service here exists to hold this chain.

## Quick start

```bash
cp .env.example .env    # flag rides base64 in .env; never plaintext in git
./RESET.sh              # factory reset: decode + anchor-verify + rebuild + live-read
```

`RESET.sh` re-mints everything: volumes and the database volume are wiped and the
flag is re-stamped from `.env` at (re)init time, then read back live and
diffed against `.env` — a green run means the drill is armed, a mismatch
aborts non-zero.

## Solving

Read `CHALLENGE.md`. Two doors are published on purpose; the map of who
listens where is part of the puzzle. The queue's HTTP API has its own published port — the worker is not the only one allowed to consume.

## Teardown

```bash
docker compose down -v
```

## 中文

自研靶机，整条链没有外部 CTF 项目成分。聊天前台的"admin"事件没有任何角色
校验，问什么答什么——连内部拓扑和消息格式都和盘托出；后台分析 worker 用
一种"反序列化即执行"的格式拆你投递的消息附件；数据库只有 worker 够得着。
最后一步：让代码替你跑，把配置行里的旗亲手取回来（队列侧门是留给你的运旗
通道）。`./RESET.sh` 一键重置并现场回读校验。

## 日本語

完全自作の演習環境。フロントのチャットは "admin" イベントに役割検証がゼロ
で、内部トポロジもメッセージ形式もそのまま漏らす。裏方のワーカーは
「デシリアライズ即実行」の形式で添付を開封する。データベースに到達できる
のはワーカーだけ。最後の一步：コードを走らせて設定行のフラグを自分の手で
回収する（キューの横丁はフラグ持ち帰り用の通路）。`./RESET.sh` で再装備
＋実機読み戻し検証まで自動。
