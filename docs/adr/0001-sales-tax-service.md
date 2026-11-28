# 0001 — One standard-library web service on Cloud Run, rates in the code, nothing stored

**Date**: 2026-11-28
**Feature**: `sales-tax`
**Replaces**: none

## Context

The quote calculator, and any site that quotes prices in Canada, needs the sales tax of an amount for each of
the 13 province and territory codes, without keeping the rates itself. This is the project's first running
part. The project's rules ask for the standard library first and a dependency only when the spec asks for one;
the Amiral asked for Cloud Run through fleet's pipeline, with previews and the watch, and ruled out stored data.

## Options

- A small web service on Python's standard library (`http.server`, `decimal`), the rates written in
  `salestax.py` with the date they hold from, run on Cloud Run with at most 2 copies, scaled to zero: no
  dependency to audit, about nothing to run at trial use; a rate change is a code change and a release, and
  the count lives in the running copy only.
- The same service on a web framework: routing and request parsing come ready, at the cost of a dependency
  the spec does not ask for, and of the audits that go with it.
- A paid tax service (Avalara, TaxJar, Stripe Tax): far more coverage, behind an account and a cost per call,
  which a free, keyless, tiny service does not need.
- Rates kept in a database: rates could change without a release, but the Amiral ruled out stored data.

## Decision

`server.py` (the web layer) and `salestax.py` (the rates and the calculation), standard library only, in one
container that runs as `nobody` on Cloud Run through fleet's pipeline (`.github/workflows/`, settings in
`.github/pipeline.env`). Amounts are `Decimal`, each tax line rounded half a cent up, and sent back as strings.
The count of calculations is a number in the running copy's memory, shown only with the key `STATS_KEY`, read
from the environment (Secret Manager online). Nothing is stored.

## Why

The project's rules (standard library first), the Amiral's ask (Cloud Run, no database), and the cost: about
0 a month within Cloud Run's free tier at trial use, bounded by 2 copies.
