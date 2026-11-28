# Architecture

## The service

One small web service, Python's standard library only ([0001](adr/0001-sales-tax-service.md)).

| Part | What it holds |
|---|---|
| `salestax.py` | The rates of the 13 codes and the date they hold from, how an amount is read, and the calculation (`Decimal`, each line rounded half a cent up) |
| `server.py` | The addresses: `POST /tax`, `GET /count`, `GET /version`; the checks at the edge (2 000 characters at most for the address and the body), the key, the count of this running copy, the log |
| `tests/test_service.py` | Each test starts its own copy with a made-up key; the same tests run against a copy already running |

- A calculation is `POST /tax` with a form body; the amount is never in the address
  ([0002](adr/0002-amount-in-the-body.md)).
- Every answer carries `Access-Control-Allow-Origin: *` and `Cache-Control: no-store`.
- The count is kept in the running copy's memory only, and shown only with the key `STATS_KEY`, read from the
  environment; the service does not start without it.
- The log holds the method, the path without its query, and the status: never an amount or the key.
- Nothing is stored.

## Going online

A container (`Dockerfile`, runs as `nobody`, built with the commit it comes from) on Cloud Run, at most 2
copies, through fleet's pipeline: `.github/workflows/` (checks, release, preview, cleanup, watch), settings in
`.github/pipeline.env`. Every pull request and every change of main runs "Checks": the tests
(`CHECK_COMMAND`) and a key scan of the new commits (`.github/secrets.py`); a scan that cannot read the
commits fails. Online, `STATS_KEY` comes from Secret Manager, by name. The release check, the
previews' check and the watch read `/version` only.
