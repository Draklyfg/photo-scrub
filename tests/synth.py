"""Builders for synthetic image files with embedded EXIF GPS data.

Everything is assembled byte-by-byte here so the tests need no sample
files and no image library.
"""

from __future__ import annotations

import struct
import zlib


def build_tiff(with_gps: bool = True, orientation: int = 6) -> bytes:
    """A little-endian TIFF block: IFD0 with orientation (+ GPS pointer),
    and a GPS IFD with version, latitude ref and latitude rationals."""
    ifd0_entries = []
    # Orientation, SHORT, inline.
    ifd0_entries.append((0x0112, 3, 1, struct.pack("<H", orientation) + b"\x00\x00"))
    # DateTime, ASCII 20 bytes, stored out-of-line (offset patched later).
    datetime_str = b"2026:01:01 12:00:00\x00"
    ifd0_entries.append((0x0132, 2, len(datetime_str), None))  # placeholder
    if with_gps:
        ifd0_entries.append((0x8825, 4, 1, None))  # GPS IFD pointer placeholder

    header_len = 8
    ifd0_len = 2 + 12 * len(ifd0_entries) + 4
    ifd0_off = header_len
    gps_ifd_off = ifd0_off + ifd0_len
    datetime_off = gps_ifd_off + (2 + 12 * 3 + 4 if with_gps else 0)
    rationals_off = datetime_off + len(datetime_str)

    out = bytearray()
    out += b"II" + struct.pack("<H", 42) + struct.pack("<I", ifd0_off)
    out += struct.pack("<H", len(ifd0_entries))
    for tag, typ, count, value in ifd0_entries:
        if tag == 0x0132:
            value = struct.pack("<I", datetime_off)
        elif tag == 0x8825:
            value = struct.pack("<I", gps_ifd_off)
        out += struct.pack("<HHI", tag, typ, count) + value
    out += struct.pack("<I", 0)  # next IFD

    if with_gps:
        out += struct.pack("<H", 3)
        # GPSVersionID, BYTE x4, inline.
        out += struct.pack("<HHI", 0x0000, 1, 4) + bytes([2, 3, 0, 0])
        # GPSLatitudeRef, ASCII "N\0", inline.
        out += struct.pack("<HHI", 0x0001, 2, 2) + b"N\x00\x00\x00"
        # GPSLatitude, RATIONAL x3, out-of-line.
        out += struct.pack("<HHI", 0x0002, 5, 3) + struct.pack("<I", rationals_off)
        out += struct.pack("<I", 0)

    out += datetime_str
    if with_gps:
        for num, den in ((37, 1), (46, 1), (3000, 100)):
            out += struct.pack("<II", num, den)
    return bytes(out)


def build_exif_payload(with_gps: bool = True, orientation: int = 6) -> bytes:
    return b"Exif\x00\x00" + build_tiff(with_gps, orientation)


def _jpeg_segment(marker: int, payload: bytes) -> bytes:
    return b"\xff" + bytes([marker]) + struct.pack(">H", len(payload) + 2) + payload


SCAN_DATA = b"\x11\x22\x33\xff\x00\x44\x55"


def build_jpeg(with_gps: bool = True, orientation: int = 6) -> bytes:
    out = bytearray()
    out += b"\xff\xd8"  # SOI
    out += _jpeg_segment(0xE0, b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00")
    out += _jpeg_segment(0xE1, build_exif_payload(with_gps, orientation))
    out += _jpeg_segment(0xE1, b"http://ns.adobe.com/xap/1.0/\x00<x:xmpmeta/>")
    out += _jpeg_segment(0xED, b"Photoshop 3.0\x008BIM\x04\x04\x00\x00\x00\x00")
    out += _jpeg_segment(0xFE, b"a private comment")
    out += _jpeg_segment(0xDB, bytes(64))  # DQT (fake but well-formed)
    # SOF0
    out += _jpeg_segment(0xC0, b"\x08\x00\x01\x00\x01\x01\x01\x11\x00")
    # SOS header, then scan data, then EOI
    out += _jpeg_segment(0xDA, b"\x01\x01\x00\x00\x3f\x00")
    out += SCAN_DATA
    out += b"\xff\xd9"
    return bytes(out)


def _png_chunk(ctype: bytes, payload: bytes) -> bytes:
    crc = zlib.crc32(ctype + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + ctype + payload + struct.pack(">I", crc)


IDAT_PAYLOAD = zlib.compress(b"\x00\x10\x20\x30")


def build_png(with_gps: bool = True, orientation: int = 6) -> bytes:
    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    out = bytearray(b"\x89PNG\r\n\x1a\n")
    out += _png_chunk(b"IHDR", ihdr)
    if with_gps:
        out += _png_chunk(b"eXIf", build_tiff(True, orientation))
    out += _png_chunk(b"tEXt", b"Comment\x00a private comment")
    out += _png_chunk(b"tIME", struct.pack(">HBBBBB", 2026, 1, 1, 12, 0, 0))
    out += _png_chunk(b"IDAT", IDAT_PAYLOAD)
    out += _png_chunk(b"IEND", b"")
    return bytes(out)


def _webp_chunk(ctype: bytes, payload: bytes) -> bytes:
    out = bytearray(ctype + struct.pack("<I", len(payload)) + payload)
    if len(payload) & 1:
        out += b"\x00"
    return bytes(out)


VP8_PAYLOAD = b"\x30\x02\x00\x9d\x01\x2a\x01\x00\x01\x00"


def build_webp(with_gps: bool = True, orientation: int = 6) -> bytes:
    vp8x = bytes([0x08 | 0x04, 0, 0, 0]) + (0).to_bytes(3, "little") + (0).to_bytes(3, "little")
    body = bytearray()
    body += _webp_chunk(b"VP8X", vp8x)
    if with_gps:
        body += _webp_chunk(b"EXIF", build_tiff(True, orientation))
    body += _webp_chunk(b"XMP ", b"<x:xmpmeta/>")
    body += _webp_chunk(b"VP8 ", VP8_PAYLOAD)
    return b"RIFF" + struct.pack("<I", len(body) + 4) + b"WEBP" + bytes(body)
