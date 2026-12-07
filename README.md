# photo-scrub

**English** | [简体中文](README.zh-CN.md)

[![CI](https://github.com/Draklyfg/photo-scrub/actions/workflows/ci.yml/badge.svg)](https://github.com/Draklyfg/photo-scrub/actions/workflows/ci.yml)

**Remove the hidden location data from your photos before you share them.**

## Why this exists

Every photo taken with a phone quietly carries extra information inside
the file. It is called **EXIF metadata**, and it can include:

- the exact **GPS coordinates** of where the photo was taken — often
  your home,
- the date and time the photo was taken,
- your phone model and, on some cameras, the device serial number.

When you post a photo online, send it in a chat, or attach it to a
listing, that information can go with it. Anyone who downloads the
photo can read it with free tools. A photo of something you are selling,
taken on your doorstep, can reveal where you live.

`photo-scrub` removes that hidden data. It runs **entirely on your own
computer**: no uploads, no account, no network. Your photos never leave
the machine.

## Install

You need Python 3.11 or newer. From this directory:

```sh
python3 -m venv .venv
.venv/bin/pip install .
```

That gives you a `photo-scrub` command (inside the `.venv` folder, or
anywhere on your PATH if you install it into your usual Python).

## Use it

Clean one photo (the original is kept; a cleaned copy is written next
to it):

```sh
photo-scrub scrub holiday.jpg
# writes holiday.scrubbed.jpg
```

Clean a whole folder, including sub-folders:

```sh
photo-scrub scrub ~/Pictures/to-share/
```

Just look at what is hiding in a photo, without changing anything:

```sh
photo-scrub check holiday.jpg
# photo.jpg: format=jpeg GPS=YES exif_tags=7 metadata=[EXIF, XMP, comment]
```

`check` exits with status 1 when GPS data is found, so scripts can use
it as a gate before sharing.

Double-check that a cleaned file is really clean and that the picture
itself was not altered:

```sh
photo-scrub verify holiday.jpg holiday.scrubbed.jpg
# OK: ... has no GPS/EXIF metadata and its image data is identical ...
```

### Options

- `--in-place` — overwrite the original files instead of writing
  `.scrubbed` copies. Off by default, so your originals stay safe.
- `--keep-orientation` — keep **only** the orientation tag (see below).

## One thing to know: orientation

Phones store "this photo was taken sideways" as an EXIF tag called
*orientation*, instead of rotating the actual pixels. Removing all
EXIF data removes that tag too, so a portrait photo can appear rotated
in some (mostly older) viewers. Modern phones, browsers and chat apps
usually handle the common cases, but if you want to be safe:

```sh
photo-scrub scrub --keep-orientation holiday.jpg
```

That removes everything — GPS, timestamps, device info — and keeps
only the single orientation tag, so the photo still displays upright.

## What exactly is removed

- **JPEG:** EXIF and XMP (APP1), Photoshop/IPTC (APP13) and comment
  (COM) segments.
- **PNG:** `eXIf`, all text chunks (`tEXt`, `zTXt`, `iTXt`, which is
  where XMP lives), and the `tIME` timestamp chunk.
- **WebP:** `EXIF` and `XMP ` chunks; the `VP8X` feature flags are
  updated and the RIFF size recomputed.

Everything else — the actual image data — is copied **byte-for-byte**.
`photo-scrub` never re-encodes your photos, so there is no quality loss.

## Safety guarantees

- Originals are never touched unless you pass `--in-place`. With
  `--in-place`, a symbolic link is followed to the real photo: the
  file the link points at is the one that gets cleaned, and the link
  itself stays a link.
- Each cleaned file is written to a temporary file, fully re-validated,
  and only then moved into place. A file that fails validation after
  scrubbing is never written.
- A file that is not a supported image, or is corrupt, is skipped with
  a clear message — it never stops the rest of the batch.
- No network access, ever. There is no telemetry and no upload.

## Technical details

The JPEG segment parser, PNG chunk parser, WebP/RIFF parser and the
TIFF/EXIF reader are all implemented from scratch in pure Python — the
tool has **zero runtime dependencies**. Validation on input and output
checks the JPEG SOI/EOI markers and segment lengths, the PNG signature,
chunk CRCs and IEND chunk, and the WebP RIFF header and chunk bounds.

`verify` compares image data, not whole files: for JPEG it compares
all non-metadata segments plus the scan data; for PNG the concatenated
`IDAT` payloads; for WebP the `VP8 `/`VP8L` bitstream chunks.

### Limitations

- JPEG, PNG and WebP only. HEIC/HEIF and TIFF files are not supported
  and are skipped with a message.
- Metadata embedded in unusual places (for example, a location written
  into the visible pixels, or a JPEG APP segment type not listed above)
  is out of scope.
- With `--keep-orientation`, the cleaned file still contains a minimal
  EXIF block holding that one tag, so `verify` will report it as
  containing EXIF. Run without the flag for a fully empty result.

## Development

```sh
.venv/bin/pip install -e . pytest
.venv/bin/python -m pytest -q
```

The test suite builds its own synthetic GPS-tagged JPEG, PNG and WebP
files byte-by-byte and checks that GPS is present before scrubbing,
absent after, and that the image data is byte-identical.

## License

MIT
