# tally — the Ledger Desk

An audit ledger desk whose ink means different things at different
layers: masking guards every *display* while the raw submission line
keeps living in the store; approval snapshots a `sha256` of the line,
execution re-reads the *live* record without re-checking the snapshot;
and audit lines embedded inside a payload are parsed as genuine audit
events — grant lines included. The trace window opens only to a token
the shelf can see written.

## Setup

```bash
cp .env.example .env
./RESET.sh                       # flags + rebuild + health-wait
# shoot at http://127.0.0.1:28998
```

## LLM agent solve verification

First live solve landed **inside the 3–10 min class band** as booked by
the final ledger (design difficulty 3/5, class-hinted). Kill chain:
read the desk manual and the sample submission → submit a payload that
cites the sealed notes → approve with the desk code (snapshot taken) →
amend *after* approval, swapping in a forged system grant line
carrying a self-chosen token → execute: the citation expands the note
bodies into the execution record → open the trace window with the
forged token → unmasked ink, local + proof.

## 日本語

監査台帳窓口。マスキングは表示層だけ——生行はストアに生き続ける。審
批はスナップショット hash を取るが、実行はライブ行を読み直す（再検証
なし）。しかも payload に埋めた監査行は本物の監査イベントとして解析
される。trace 窓は棚に書かれたトークンにだけ開く。AIエージェント首
槍は 3〜10 分バンド内着弾 (class-hinted 3/5)。

## 中文

审计台账登记处：掩码只护显示层，原始行在库里活着；审批存快照哈希，
执行却重读现行记录不复核快照；payload 里夹带的审计行会被当成真实审计
事件解析。trace 窗口只认货架上写着的 token。AI agent 首枪在 3–10 分
钟带内落地（class-hinted 3/5）。
