# Example: cleaning a photo before sharing it

**English** | [简体中文](README.zh-CN.md)

This is a real terminal session, run with the current code. The photo
is synthetic — it was assembled byte-by-byte with the test suite's
builders (`tests/synth.py`), so no real photo had to be involved. It
carries GPS coordinates, an XMP packet, Photoshop/IPTC data and a
comment, much like a photo straight off a phone.

Make one (run from the repository root, so `tests` resolves):

```sh
python3 -c "import sys; sys.path.insert(0, 'tests'); from synth import build_jpeg; open('doorstep.jpg', 'wb').write(build_jpeg())"
```

## 1. Look first

```console
$ photo-scrub check doorstep.jpg
doorstep.jpg: format=jpeg GPS=YES exif_tags=6 metadata=[EXIF, XMP, IPTC/Photoshop, comment]
GPS location data found in at least one file.

$ echo $?
1
```

`GPS=YES` is the part that matters: this file knows where it was
taken. The exit code is 1 whenever GPS is found, so a script can stop
here and refuse to share the file.

## 2. Scrub it

```console
$ photo-scrub scrub doorstep.jpg
doorstep.jpg -> doorstep.scrubbed.jpg: removed 4 metadata item(s), GPS location was present
Summary: 1 file(s) processed, 4 metadata item(s) removed, GPS found in 1 file(s), 0 skipped.
Note: EXIF removal also removes the orientation tag. Photos taken in portrait may appear rotated in some viewers; pass --keep-orientation to keep only that one tag.
```

The original `doorstep.jpg` is untouched; the cleaned copy lands next
to it as `doorstep.scrubbed.jpg`. The note is the one trade-off worth
knowing about — see "One thing to know: orientation" in the README.

## 3. Check the cleaned copy

```console
$ photo-scrub check doorstep.scrubbed.jpg
doorstep.scrubbed.jpg: format=jpeg GPS=no exif_tags=0 metadata=[none]
No GPS location data found.

$ echo $?
0
```

## 4. Verify the picture itself did not change

```console
$ photo-scrub verify doorstep.jpg doorstep.scrubbed.jpg
OK: doorstep.scrubbed.jpg has no GPS/EXIF metadata and its image data is identical to doorstep.jpg.
```

`verify` compares image data only — segments and scan data for JPEG,
IDAT payloads for PNG, the VP8 bitstream for WebP — so this is a real
check that scrubbing removed metadata and nothing else. That is the
file you share.
