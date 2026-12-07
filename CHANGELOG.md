# Changelog

**English** | [简体中文](CHANGELOG.zh-CN.md)

All notable changes to this project are documented in this file. The
format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic
Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.1] - 2026-12-07

### Fixed

- `--in-place` scrubbing through a symbolic link replaced the link
  itself with a regular file and left the actual photo untouched —
  still carrying its GPS data — while reporting success. In-place
  writes now resolve symlinks and clean the real file; the link
  itself is preserved.

## [0.1.0] - 2026-12-05

First release.

### Added

- `scrub` command that removes metadata from JPEG, PNG and WebP
  photos: EXIF and XMP (APP1), Photoshop/IPTC (APP13) and comment
  segments in JPEG; `eXIf`, text (`tEXt`/`zTXt`/`iTXt`) and `tIME`
  chunks in PNG; `EXIF` and `XMP ` chunks in WebP, with the VP8X
  feature flags and RIFF size fixed up. Cleaned copies are written as
  `<name>.scrubbed.<ext>`; originals are only overwritten when
  `--in-place` is passed.
- `check` command that reports whether a photo carries GPS data, how
  many EXIF tags it has, and what kinds of metadata are present. It
  exits with status 1 when GPS is found, so it can be used as a gate
  before sharing or uploading.
- `verify` command that confirms a cleaned file has no GPS/EXIF
  metadata left and that its image data is byte-for-byte identical to
  the original — the picture itself is never re-encoded.
- `--keep-orientation` flag that keeps only the EXIF orientation tag
  (a minimal one-tag EXIF block), so portrait photos still display
  upright in viewers that rely on the tag.
- Directories are processed recursively. Files that are not supported
  images, or are corrupt, are skipped with a clear message instead of
  stopping the rest of the batch.
- Format parsers written from scratch in pure Python: JPEG segments,
  PNG chunks with CRC validation, WebP RIFF chunks, and a TIFF/EXIF
  reader. Zero runtime dependencies, and no network access of any
  kind.
- Safety behaviour: each cleaned file is written to a temporary file,
  fully re-validated (JPEG SOI/EOI and segment lengths, PNG signature,
  chunk CRCs and IEND, WebP RIFF bounds), and only then moved into
  place — a file that fails validation after scrubbing is never
  written. Cleaned copies keep the original file's permission bits.
