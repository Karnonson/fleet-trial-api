# Changelog

All notable changes to this project are written here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [0.1.1] - 2026-11-28

### Changed

- Nothing a visitor or a caller of the service sees changes. Behind it, every change is tested and read for
  keys before it is merged: each pull request and each change of main runs the 40 tests and reads the new
  commits for keys, and fails when a test fails, a key of a known shape is found, or the commits cannot be
  read.

### Fixed

- The watch of the site is the corrected one: it reads the site as fleet's standard now does.

## [0.1.0] - 2026-11-28

### Added

- The sales tax of an amount, for a province: send an amount before tax and one of the 13 Canadian province
  and territory codes to `POST /tax` (a form body), and get back each tax line (GST, PST, QST or HST, with its
  rate and amount) and the total, with the rates in force from 2026-11-28. A wrong amount or code is refused
  with a plain message that says what is wrong.
- Calling it from a visitor's browser: a page on any other address can ask the service directly and read the
  answer.
- How many calculations were made: holding the key, read at `GET /count` how many calculations this running
  copy answered and when it started. It starts again at zero each time the copy starts.
