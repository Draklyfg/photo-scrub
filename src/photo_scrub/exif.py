"""Minimal TIFF/EXIF parsing, written from scratch.

Only what photo-scrub needs is implemented:

* find the orientation tag (0x0112) in IFD0,
* detect a GPS IFD (tag 0x8825 in IFD0) and count its entries,
* count entries in IFD0 / the EXIF sub-IFD / the GPS IFD,
* build a minimal EXIF block that contains *only* an orientation tag.

A TIFF block is the payload of a JPEG APP1 segment after the
``Exif\\0\\0`` header, the whole payload of a PNG ``eXIf`` chunk, or the
payload of a WebP ``EXIF`` chunk.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

ORIENTATION_TAG = 0x0112
GPS_IFD_TAG = 0x8825
EXIF_IFD_TAG = 0x8769

_TYPE_SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8}


@dataclass
class TiffInfo:
    orientation: int | None = None
    has_gps: bool = False
    gps_entries: int = 0
    tag_count: int = 0
    ifd0: dict[int, tuple[int, int, bytes]] = field(default_factory=dict)


def _read_ifd(data: bytes, offset: int, endian: str) -> dict[int, tuple[int, int, bytes]] | None:
    """Return {tag: (type, count, raw_value_bytes)} for one IFD, or None."""
    if offset < 0 or offset + 2 > len(data):
        return None
    (count,) = struct.unpack_from(endian + "H", data, offset)
    entries: dict[int, tuple[int, int, bytes]] = {}
    pos = offset + 2
    for _ in range(count):
        if pos + 12 > len(data):
            return entries
        tag, typ, num = struct.unpack_from(endian + "HHI", data, pos)
        size = _TYPE_SIZES.get(typ, 1) * num
        raw_field = data[pos + 8 : pos + 12]
        if size <= 4:
            value = raw_field[:size]
        else:
            (voff,) = struct.unpack(endian + "I", raw_field)
            if voff + size > len(data):
                value = b""
            else:
                value = data[voff : voff + size]
        entries[tag] = (typ, num, value)
        pos += 12
    return entries


def _ifd_offset(entry: tuple[int, int, bytes] | None, endian: str) -> int | None:
    if entry is None:
        return None
    typ, num, value = entry
    if typ == 4 and num >= 1 and len(value) >= 4:
        return struct.unpack(endian + "I", value[:4])[0]
    if typ == 3 and num >= 1 and len(value) >= 2:
        return struct.unpack(endian + "H", value[:2])[0]
    return None


def parse_tiff(data: bytes) -> TiffInfo | None:
    """Parse a TIFF block. Returns None if it is not a recognisable TIFF."""
    if len(data) < 8:
        return None
    if data[:2] == b"II":
        endian = "<"
    elif data[:2] == b"MM":
        endian = ">"
    else:
        return None
    (magic,) = struct.unpack_from(endian + "H", data, 2)
    if magic != 42:
        return None
    (ifd0_off,) = struct.unpack_from(endian + "I", data, 4)
    ifd0 = _read_ifd(data, ifd0_off, endian)
    if ifd0 is None:
        return None

    info = TiffInfo(ifd0=ifd0)
    info.tag_count += len(ifd0)

    orient = ifd0.get(ORIENTATION_TAG)
    if orient is not None:
        typ, num, value = orient
        if typ == 3 and num >= 1 and len(value) >= 2:
            (info.orientation,) = struct.unpack(endian + "H", value[:2])
        elif typ == 4 and num >= 1 and len(value) >= 4:
            (info.orientation,) = struct.unpack(endian + "I", value[:4])

    exif_off = _ifd_offset(ifd0.get(EXIF_IFD_TAG), endian)
    if exif_off:
        sub = _read_ifd(data, exif_off, endian)
        if sub:
            info.tag_count += len(sub)

    gps_off = _ifd_offset(ifd0.get(GPS_IFD_TAG), endian)
    if gps_off:
        gps = _read_ifd(data, gps_off, endian)
        if gps is not None:
            info.gps_entries = len(gps)
            info.has_gps = len(gps) > 0
            info.tag_count += len(gps)
    return info


def build_minimal_exif(orientation: int) -> bytes:
    """Build a complete EXIF APP1 payload holding only the orientation tag.

    Layout (little-endian TIFF)::

        "Exif\\0\\0" + TIFF header (8) + IFD0 (2 + 12 + 4) = 32 bytes total
    """
    if orientation < 1 or orientation > 8:
        orientation = 1
    tiff = bytearray()
    tiff += b"II"
    tiff += struct.pack("<H", 42)
    tiff += struct.pack("<I", 8)  # IFD0 right after the header
    tiff += struct.pack("<H", 1)  # one entry
    tiff += struct.pack("<HHI", ORIENTATION_TAG, 3, 1)  # SHORT, count 1
    tiff += struct.pack("<H", orientation) + b"\x00\x00"  # inline value
    tiff += struct.pack("<I", 0)  # no next IFD
    return b"Exif\x00\x00" + bytes(tiff)
