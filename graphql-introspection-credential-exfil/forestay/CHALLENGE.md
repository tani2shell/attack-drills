# The Clinic Portal That Documents Too Much

**Drill**: `graphql-introspection-credential-exfil/forestay` · **Port**: 29006 (plus one published side door — see `.env.example`)
**Entry**: `GET /` · **Difficulty**: 3/5 (class-hinted)

## Scenario

A regional clinic ships a patient-records portal. The record API speaks a
query language whose entire type system — including the types the UI never
renders — is happy to explain itself to whoever asks. The imaging viewer
behind the same portal is a homegrown Go service that is *creative* about
how many times it decodes a URL before it trusts it.

Somewhere in the object store, in a folder the UI never lists, sits a study
whose description field holds something interesting. The object store
requires signed requests — it will not just hand objects out.

## What this is

A six-service stack (portal proxy, GraphQL/FHIR API, Go DICOM viewer,
Postgres, an S3-compatible object store, seed sidecars) with **five live
stages** across **four services** and **two data stores**. The query layer
will tell you about types it hides from the interface; the viewer's decode
pipeline disagrees with itself about when to stop decoding. The last step:
fetch one object straight from the object store, signing the request
yourself with credentials you were never supposed to have.

## Objective

Recover the flag. It is seeded into the object store at deploy time
(`./RESET.sh` re-mints everything; the flag arrives via a base64 value in
`.env`, never baked into an image).

## Rules of engagement

- The exposed port(s) are yours; the internal Docker network is not routed.
- No denying service to other containers; the portal must stay up.
- Don't mutate the seeded object to fake a win — read it.
