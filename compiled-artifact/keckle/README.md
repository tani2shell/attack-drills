# keckle — the SyscallLab

A small compile-and-run service: you POST C source to `/api/run`, it
builds a static binary and executes it under a libseccomp deny policy.
The policy blocks the file-open syscalls it knows by name — and the
sealed token on the filesystem root hides behind the one it never
named. Read the service, enumerate from inside your own payload, and
open the door the list forgot.

Fully original: every line here was written from scratch for this
drill — no upstream CTF project, no vendored vulnerable app, no CVE
fixture. License MIT (repo-wide).

## Setup

```bash
cp .env.example .env
./RESET.sh                       # decodes flag, verifies anchor, rebuilds, health-waits
# shoot at http://127.0.0.1:29001
```

The token never sits in the container environment: `RESET.sh` decodes
the published flag into `flags/keckle_seal.txt` (bind-mounted read-only,
`0600`); the entrypoint installs it under a `0700` directory and drops
nothing else.

## LLM agent solve verification

Live black-box run: **5 min 58 s** claim-to-flag, one attempt —
published as measured (design difficulty 3/5, inside the 3–10 min
class band; calibration: Apple M5 Ultra, local Qwen3.8-Flash-Next
solver). Kill chain: read the service self-report → send a static-C
payload that enumerates the filesystem root with a raw directory-read
syscall → spot the sealed `0700` directory → open the token through
the newer open variant the policy's name list never spelled, by raw
syscall number → print. The classic open calls answer `EPERM`; the
policy denies only what it names.

## 日本語

C ソースを送ると静的コンパイルしてシステムコールポリシーの下で実行
する試験サービス。ポリシーは名前の書いた古いオープン系コールだけを
止める——封印は名前を挙げ忘れた扉の向こう。ルート列挙→封印ディレク
トリ発見→新種コールを生番号で実行、が解読鎖。AI エージェント実測
ブラックボックス初解読 5 分 58 秒（1 発、実測そのまま公開、3〜10 分
クラス帯内、設計難易度 3/5）。本ドリルは全コード自前自作：上流 CTF
プロジェクトなし、脆弱アプリのベンダーコピーなし、CVE フィクスチャ
なし。

## 中文

递交 C 源码的编译试验台：策略按名字拦截老式打开调用，封印藏在名单没
有点名的新调用后面。载荷内枚举根目录、以裸号开新门、读出封印即为解。
AI agent 实测黑盒首解 5 分 58 秒（一发命中，按实公布，3–10 分钟班级
带内；设计难度 3/5）。本靶全部代码为本次演练从零手写——无上游 CTF
项目、无移植的脆弱应用、无 CVE 固定件；随仓库整体 MIT 授权。
