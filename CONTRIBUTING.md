# Contributing

**English** | [简体中文](CONTRIBUTING.zh-CN.md)

Contributions are welcome — especially new test cases built from odd
real-world files. A few rules below are load-bearing; the rest is
ordinary small-project process.

## Development setup

You need Python 3.11 or newer.

```sh
python3 -m venv .venv
.venv/bin/pip install -e . pytest
.venv/bin/python -m pytest -q
```

The whole suite should pass before you open a pull request. CI runs
the same tests on Python 3.11 and 3.12.

## Ground rules

- **Zero runtime dependencies is a hard rule.** The JPEG, PNG, WebP
  and TIFF parsers are hand-written on purpose. A PR that adds Pillow
  (or anything else) as a runtime dependency will be declined, however
  convenient it looks.
- **The safety invariants are not negotiable.** Originals are never
  modified unless `--in-place` is given. Output goes to a temporary
  file, is fully re-validated, and only then is moved into place. One
  bad file never stops the batch. Changes that weaken any of these
  will be sent back.
- **Image data is copied byte-for-byte, never re-encoded.** If a
  change alters a single byte of the actual picture, it is wrong by
  definition here — `verify` exists to catch exactly that.
- **No real photos in the test suite.** Tests build their images
  byte-by-byte with the builders in `tests/synth.py`. Extend those
  builders instead of committing sample photos; real photos in a repo
  are what this tool exists to keep private.

## Code style

- Layout: one module per format (`jpeg.py`, `png.py`, `webp.py`),
  `exif.py` is the shared TIFF reader, `core.py` detects the format
  and dispatches, and `cli.py` owns argument parsing, file handling
  and the safety dance described above.
- Every module starts with `from __future__ import annotations` and a
  docstring; results are passed around as dataclasses
  (`FileInfo`, `FileScrub`), not ad-hoc dicts.
- Parsers validate as they go and raise on malformed input — the CLI
  layer decides whether that means "skip this file" or "fail". Keep
  that split: no printing and no `sys.exit` inside the format modules.

## Pull requests

A good PR here is:

- **One change**, with a description of what changed and why.
- **Tests included.** Parser fixes come with a synthetic case in
  `tests/synth.py` style that fails without the fix. If you add a
  metadata kind to the strip list, add the before/after assertions.
- **Docs kept in step.** Behaviour changes update the README (both
  languages) and get a changelog entry.

## Reporting bugs

Open an issue with the command you ran and the output you got. If a
specific file misbehaves, describe how it was produced (phone model,
app that exported it) — please don't attach the original photo if it
contains a location you care about; a synthetic file that reproduces
the problem is better still.
