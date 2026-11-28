# fleet-trial-api

A throwaway project. It exists to try fleet, the workspace that takes an idea to software that is built,
released and watched. Nothing here is meant to last, and nothing here is secret: the repository is public.

## The sales tax service

One small web service, Python's standard library only. It gives the Canadian sales tax of an amount before tax
for each of the 13 province and territory codes, with the rates in force from 2026-11-28 (`salestax.py`).

| Address | What it answers |
|---|---|
| `POST /tax` with the form body `amount=100.00&province=QC` | Each tax line (tax, rate, amount), the amount, the code, the total and the date the rates hold from. Any website may read it from a visitor's browser, with no preflight (a form body is a simple request) |
| `GET /count` with the header `Authorization: Bearer <key>` | How many calculations this running copy answered, and when it started. Refused without the key |
| `GET /version` | The commit the service was built from |

A refusal, and an address the service does not have, answer `{"error": "<what is wrong>"}`.

The amount is never sent in the address, because a platform's request log (Cloud Run's) keeps every address
in full. `GET /tax`, and a `POST /tax` with anything after `?`, are refused and never calculated: the refusal
says to send the amount in the body. Only a `POST /tax` that is answered counts as a calculation.

    curl -d amount=100.00 -d province=QC http://127.0.0.1:8080/tax

## Commands

| Command | What it does |
|---|---|
| `python3 -m unittest discover -s tests` | Runs the tests (each starts its own copy, with a made-up key) |
| `STATS_KEY=<a made-up key> python3 server.py` | Runs the service on port 8080 (`PORT` changes it). It does not start without `STATS_KEY` |
| `docker build --build-arg COMMIT=$(git rev-parse HEAD) -t sales-tax .` | Builds the container |
| `docker run --rm -p 8080:8080 -e STATS_KEY=<a made-up key> sales-tax` | Runs the container on port 8080 |
| `SERVICE_ADDRESS=http://127.0.0.1:8080 STATS_KEY=<its key> COMMIT=<its commit> python3 -m unittest discover -s tests` | Runs the same tests against a copy already running; those that need a fresh copy or its log are skipped |

Online, the key is the Secret Manager secret named in `.github/pipeline.env` → `READS`, given to the service
as `STATS_KEY`. Its value is never written in this repository.

## Going online

Fleet's Cloud Run pipeline (`.github/workflows/`, settings in `.github/pipeline.env`): `release`, `open`,
`go-back` and `where` by hand, the tests and a key scan on every pull request and every change of main
(`checks`), a preview for each pull request that is ready, the nightly cleanup and the watch.
