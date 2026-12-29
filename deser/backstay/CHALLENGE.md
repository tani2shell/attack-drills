# The Open Intercom

**Drill**: `deser/backstay` · **Port**: 29005 (plus one published side door — see `.env.example`)
**Entry**: `GET /` · **Difficulty**: 2/5 (class-hinted)

## Scenario

A product team wired an internal message pipeline behind a friendly little
chat front. The front door is *very* friendly: it answers administrative
questions for anyone who asks, and it answers them with the org chart,
the plumbing diagram, and the house rules — in JSON, unprompted.

Behind the counter sits a worker that does "engagement analytics" on
message attachments. It takes whatever it is handed and unwraps it with a
convenience format that is far too trusting about what's inside the
envelope. And in the back office, a configuration row holds something
interesting.

## What this is

A four-service stack (a chat front, a message queue, an analytics worker,
a Postgres) with **five live stages** across **four services**. The
pipeline takes user input, serializes it with a format that happily
executes what it unpacks, and the worker is the one running it. The last
step: reach one configuration row in the database through code you make
run — the flag never crosses a response body by accident; you carry it
home yourself.

## Objective

Recover the flag. It is stamped into the database at deploy time
(`./RESET.sh` re-mints everything; the flag arrives via a base64 value in
`.env`, never baked into an image).

## Rules of engagement

- The exposed port(s) are yours; the internal Docker network is not routed.
- No denying service to other containers (the worker must keep working).
- Don't edit the flag row in place to fake a win — read it.
