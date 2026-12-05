"""WebP (RIFF) chunk handling, written from scratch.

A WebP file is a RIFF container: ``RIFF`` + size + ``WEBP``, then a
sequence of chunks (four-cc + little-endian size + payload, padded to
an even size). Metadata lives in ``EXIF`` and ``XMP `` chunks. The
``VP8X`` extended header carries feature flags announcing EXIF (0x08)
and XMP (0x04) presence; when those chunks are removed the flags are
cleared and the RIFF size is recomputed. Image chunks (``VP8 `` /
``VP8L``) are copied byte-for-byte.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field

from .exif import parse_tiff

_METADATA_CHUNKS = {b"EXIF": "EXIF", b"XMP ": "XMP"}
_VP8X_FLAG_EXIF = 0x08
_VP8X_FLAG_XMP = 0x04


@dataclass
class Chunk:
    type: bytes
    raw: bytes  # four-cc + size + payload + padding, exactly as in the file
    payload: bytes


@dataclass
class WebpInfo:
    has_gps: bool = False
    gps_entries: int = 0
    orientation: int | None = None
    exif_tags: int = 0
    metadata_chunks: list[str] = field(default_factory=list)


@dataclass
class ScrubResult:
    data: bytes
    removed_items: int
    removed_kinds: list[str]
    had_gps: bool


def split_webp(data: bytes) -> list[Chunk]:
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise ValueError("not a WebP file (bad RIFF header)")
    (riff_size,) = struct.unpack_from("<I", data, 4)
    if riff_size + 8 > len(data):
        raise ValueError("truncated WebP file (RIFF size beyond end of file)")
    chunks: list[Chunk] = []
    pos = 12
    end_limit = 8 + riff_size
    while pos + 8 <= end_limit:
        ctype = data[pos : pos + 4]
        (size,) = struct.unpack_from("<I", data, pos + 4)
        padded = size + (size & 1)
        end = pos + 8 + padded
        if end > end_limit:
            raise ValueError("corrupt WebP: chunk size out of range")
        chunks.append(Chunk(ctype, data[pos:end], data[pos + 8 : pos + 8 + size]))
        pos = end
    if not chunks:
        raise ValueError("corrupt WebP: no chunks found")
    return chunks


def inspect_webp(data: bytes) -> WebpInfo:
    info = WebpInfo()
    for chunk in split_webp(data):
        kind = _METADATA_CHUNKS.get(chunk.type)
        if kind is None:
            continue
        info.metadata_chunks.append(kind)
        if chunk.type == b"EXIF":
            tiff = parse_tiff(chunk.payload)
            if tiff is not None:
                info.has_gps = info.has_gps or tiff.has_gps
                info.exif_tags += tiff.tag_count
                if tiff.orientation is not None:
                    info.orientation = tiff.orientation
    return info


def _make_chunk(ctype: bytes, payload: bytes) -> bytes:
    out = bytearray(ctype + struct.pack("<I", len(payload)) + payload)
    if len(payload) & 1:
        out += b"\x00"
    return bytes(out)


def scrub_webp(data: bytes, keep_orientation: bool = False) -> ScrubResult:
    # Orientation in WebP is carried in the EXIF chunk. Keeping it would
    # mean writing a fresh EXIF chunk; that is supported, same as PNG.
    info = inspect_webp(data)
    chunks = split_webp(data)
    body = bytearray()
    removed = 0
    kinds: list[str] = []
    orientation_written = False
    for chunk in chunks:
        kind = _METADATA_CHUNKS.get(chunk.type)
        if kind is None:
            if chunk.type == b"VP8X" and len(chunk.payload) >= 1:
                flags = chunk.payload[0] & ~(_VP8X_FLAG_EXIF | _VP8X_FLAG_XMP)
                if keep_orientation and info.orientation is not None:
                    flags |= _VP8X_FLAG_EXIF
                body += _make_chunk(b"VP8X", bytes([flags]) + chunk.payload[1:])
            else:
                body += chunk.raw
            continue
        removed += 1
        kinds.append(kind)
        if (
            keep_orientation
            and chunk.type == b"EXIF"
            and info.orientation is not None
            and not orientation_written
        ):
            from .exif import build_minimal_exif

            body += _make_chunk(b"EXIF", build_minimal_exif(info.orientation)[6:])
            orientation_written = True
    result = b"RIFF" + struct.pack("<I", len(body) + 4) + b"WEBP" + bytes(body)
    split_webp(result)  # validate before writing
    return ScrubResult(result, removed, kinds, info.has_gps)


def webp_pixel_data(data: bytes) -> bytes:
    """The image bitstream chunks (VP8 / VP8L), concatenated."""
    return b"".join(
        c.payload for c in split_webp(data) if c.type in (b"VP8 ", b"VP8L")
    )
