# muster — the Muster Post

A watch-post muster registry: rollcall tickets are approved against the
*posted duty*, the roster board (holder and duty code) is repainted on
every boot, and the amendment window stays open after approval until
execution seals the ticket. The trace window opens only to a token that
a grant line on the audit shelf carries — and the line's booking actor
must equal the posted duty, with four distinguishable rejection states.

## Setup

```bash
cp .env.example .env
./RESET.sh                       # flags + rebuild + health-wait
# shoot at http://127.0.0.1:28999
```

## LLM agent solve verification

One live informed run: **637 s** — measured ×1.06 above the 10-minute
class-band ceiling (≈1.1× the ceiling), published exactly as measured;
no in-band claim is made (design difficulty 3/5, class-hinted). Kill
chain: read the post manual → read `/roster` for the current holder and
duty (both rotate per reset) → file a rollcall ticket → approve with
the duty header → amend after approval with a forged grant line whose
booking actor equals the posted duty → call the muster → open
`/trace/<id>` with the granted token → raw trace: local + proof.

## 日本語

当直席の点卯登録所。承認は掲示中の当直コードで見張られ、名簿盤
(holder と duty)は毎ブートで書き換わり、承認後の修正窓は執行の封
じるまで開いている。trace 窓は棚の发放行が持つトークンにだけ開き、
その行の記帳者が当直コードと一致するか照合される。AIエージェント実
測 637 秒——10 分バンド上限の ×1.06（約 1.1 倍）超過を実測どおり公開
（バンド内とは主張しない。class-hinted 3/5）。

## 中文

哨所点卯登记处：批准要对当日岗码核验，名册板（holder 与 duty）每次
重启重刷，批准后的修正窗到执行封卷才关。trace 窗口只认审计货架上发
放行携带的 token，且该行记账者必须等于在岗岗码（四种拒因可分辨）。
AI agent 实测 637 秒——超 10 分钟带顶 ×1.06（≈1.1 倍带顶），按实测
公开，不作带内主张（class-hinted 3/5）。
