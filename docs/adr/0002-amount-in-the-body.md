# 0002 — A calculation is asked with the amount in a form body, never in the address

**Date**: 2026-11-28
**Feature**: `sales-tax`
**Replaces**: none

## Context

The spec (FR8) says amounts asked must not be written to the log. The service's own log holds no amount, but
the first build took the amount in the address (`GET /tax?amount=…`), and Cloud Run writes every request,
full address included, to the service's request log in Google Cloud Logging. Once online, every amount asked
would have been there.

## Options

- `POST /tax` with a form body (`amount=…&province=…`): no address holds an amount, proved by tests in the
  repository; a form body is a simple cross-origin request, so browsers still read the answer from any site
  with no preflight. The release check and the watch, which visit a page with GET, then visit `/version` only.
- Keep `GET /tax`, and add a Cloud Logging exclusion for this service's request log: a step by hand in Google
  Cloud, outside the repository, that no test proves.
- Read FR8 as "the service's own log" only, and accept the amounts in Cloud Run's request log: no change, but
  FR8's words change.

## Decision

`POST /tax` with a form body. `GET /tax` and `HEAD /tax` are refused with 405 and say to send the amount in the
body; a `POST /tax` with anything after `?` is refused with 400. Neither is calculated or counted.
`CHECK_PATHS=/version` in `.github/pipeline.env`.

## Why

The Amiral chose it (answer A to the review's card, `framing.md` D12): it keeps FR8 true inside the
repository, with a test, and needs nothing set by hand in Google Cloud. Its cost: the release check and the
watch prove that `/version` answers, not that a calculation is right.
