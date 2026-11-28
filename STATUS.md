# Status

**Goal:** none set. This is a throwaway project for the trial of fleet.

## Now
- Sales tax 0.1.0 merged to main on 2026-11-28 (pull request 1, 3cb540d); 40 tests pass on main.
  Calculations take the amount in the body, never the address. Online for visitors since 2026-11-28 at
  https://fleet-trial-api-kilk5q2ieq-ew.a.run.app (3cb540d), proved from outside: 100.00 in QC gives 114.98,
  the count without the key is refused. The way back is one step, to the setup's placeholder page; it has not
  been run on purpose yet (left for later, at the Amiral's word). The release check and the watch read only
  `/version`.
- Pipeline brought to fleet's current standard (the tests and a key scan on every pull request, the corrected
  watch): built on `fleet/2026-11-28-build-pipeline-standard` (2904bdf), checked on this machine, in review.
  Not pushed. Nothing a visitor sees changes, and no release follows.

## Later
