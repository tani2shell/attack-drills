# GraphQL introspection → credential exfiltration

**EN** (this file) · [日本語](#日本語) · [中文](#中文)

**The vault wants a signature.** A query language that introduces itself
is not the same as a query language you have audited. This family is about
what introspection hands out for free: hidden types, undocumented fields,
and — when the schema designer was careless — other systems' credentials.
The exfil leg always ends outside the app: an object store, a metadata
endpoint, something that will only talk to a correctly signed request.
First entry: `forestay` (clinic records portal → GraphQL depth-abuse →
hand-rolled SigV4 fetch; a double-decode traversal is the second route to
the same keys).

| Drill | One-line | Port | Measured |
|---|---|---|---|
| [`forestay`](forestay/) | GraphQL introspection spills hidden types; a Go viewer decodes one time too many; the vault wants a signature — fetch the restricted object yourself, SigV4 and all. | 29006 | black-box first solve¹ |

Arm: `cd <drill> && cp .env.example .env && docker compose up -d --build`,
then `./RESET.sh` restores factory state.
Full calibration table: [series README](../README.md).

¹ Black-box first kill on first live engagement; per series policy no
wall-clock figure is published for this drill — see footnote ⁴³ in the
series README for the ledger note.

## 中文

**仓库要的是签名。** 一门会自我介绍的查询语言，不等于一门被你审计过的
查询语言。这个家族收集的是 introspection 白送的东西：隐藏类型、未公开字
段，以及 schema 设计者大意时——别的系统的活凭证。外带走的一律终结在应用
之外：对象存储、元数据端点、或任何"只跟签名正确的请求说话"的地方。首发
`forestay`（病历门户 → GraphQL 深度滥用取凭证 → 手签 SigV4 直接取件；
双重解码路径穿越是摸到同一把钥匙的第二条路）。

## 日本語

**金庫は署名を要求する。** 自己紹介するクエリ言語は、監査済みのクエリ
言語ではない。この一族が集めるのは introspection がただで渡すもの——
隠し型、未公開フィールド、そしてスキーマ設計が甘い時の「別システムの
認証情報」。持ち出しは必ずアプリの外で終わる：オブジェクトストレージ、
メタデータ終点、「正しく署名された要求としか話さない」場所。初出は
`forestay`（病歴ポータル→GraphQL 深層悪用で鍵→自前 SigV4 署名で直接
取り出し。二重デコードのパス走査は同じ鍵への第二の道）。
