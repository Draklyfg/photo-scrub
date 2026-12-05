"""PNG chunk handling, written from scratch (no image libraries).

A PNG file is an 8-byte signature followed by chunks. Each chunk is:
length (4 bytes) + type (4 bytes) + data + CRC (4 bytes).

Metadata lives in chunks that can be dropped without touching the
image data (the IDAT chunks):

* ``eXIf`` -- EXIF (including GPS)
* ``tEXt`` / ``zTXt`` / ``iTXt`` -- free text; XMP rides in an iTXt
  chunk with the keyword ``XML:com.adobe.xmp``
* ``tIME`` -- the last-modified timestamp

All other chunks are copied byte-for-byte, exactly as they appeared.
"""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass, field

from .exif import parse_tiff

SIGNATURE = b"\x89PNG\r\n\x1a\n"

_METADATA_CHUNKS = {
    b"eXIf": "EXIF",
    b"tEXt": "text",
    b"zTXt": "text",
    b"iTXt": "text/XMP",
    b"tIME": "timestamp",
}


@dataclass
class Chunk:
    type: bytes
    raw: bytes  # length + type + data + CRC, exactly as in the file
    payload: bytes


@dataclass
class PngInfo:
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


def split_png(data: bytes) -> list[Chunk]:
    if not data.startswith(SIGNATURE):
        raise ValueError("not a PNG file (bad signature)")
    chunks: list[Chunk] = []
    pos = len(SIGNATURE)
    n = len(data)
    seen_iend = False
    while pos < n:
        if pos + 8 > n:
            raise ValueError("corrupt PNG: truncated chunk header")
        (length,) = struct.unpack_from(">I", data, pos)
        ctype = data[pos + 4 : pos + 8]
        end = pos + 8 + length + 4
        if end > n:
            raise ValueError("corrupt PNG: chunk length out of range")
        payload = data[pos + 8 : pos + 8 + length]
        (crc_stored,) = struct.unpack_from(">I", data, pos + 8 + length)
        if zlib.crc32(ctype + payload) & 0xFFFFFFFF != crc_stored:
            raise ValueError(f"corrupt PNG: CRC mismatch in {ctype!r} chunk")
        chunks.append(Chunk(ctype, data[pos:end], payload))
        pos = end
        if ctype == b"IEND":
            seen_iend = True
            break
    if not seen_iend:
        raise ValueError("truncated PNG file (missing IEND chunk)")
    if not chunks or chunks[0].type != b"IHDR":
        raise ValueError("corrupt PNG: first chunk is not IHDR")
    return chunks


def inspect_png(data: bytes) -> PngInfo:
    info = PngInfo()
    for chunk in split_png(data):
        kind = _METADATA_CHUNKS.get(chunk.type)
        if kind is None:
            continue
        info.metadata_chunks.append(kind)
        if chunk.type == b"eXIf":
            tiff = parse_tiff(chunk.payload)
            if tiff is not None:
                info.has_gps = info.has_gps or tiff.has_gps
                info.gps_entries += tiff.gps_entries
                info.exif_tags += tiff.tag_count
                if tiff.orientation is not None:
                    info.orientation = tiff.orientation
    return info


def _make_chunk(ctype: bytes, payload: bytes) -> bytes:
    crc = zlib.crc32(ctype + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + ctype + payload + struct.pack(">I", crc)


def scrub_png(data: bytes, keep_orientation: bool = False) -> ScrubResult:
    info = inspect_png(data)
    chunks = split_png(data)
    out = bytearray(SIGNATURE)
    removed = 0
    kinds: list[str] = []
    orientation_written = False
    for chunk in chunks:
        kind = _METADATA_CHUNKS.get(chunk.type)
        if kind is None:
            out += chunk.raw
            continue
        removed += 1
        kinds.append(kind)
        if (
            keep_orientation
            and chunk.type == b"eXIf"
            and info.orientation is not None
            and not orientation_written
        ):
            from .exif import build_minimal_exif

            tiff_only = build_minimal_exif(info.orientation)[6:]
            out += _make_chunk(b"eXIf", tiff_only)
            orientation_written = True
    result = bytes(out)
    split_png(result)  # validate before writing
    return ScrubResult(result, removed, kinds, info.has_gps)


def png_pixel_data(data: bytes) -> bytes:
    """Concatenated IDAT payloads -- the compressed image data itself."""
    return b"".join(c.payload for c in split_png(data) if c.type == b"IDAT")
