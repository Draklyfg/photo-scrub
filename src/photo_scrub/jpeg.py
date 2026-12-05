"""JPEG segment handling, written from scratch (no image libraries).

A JPEG file is a stream of markers. Most markers are followed by a
two-byte length and a payload; the SOS marker (0xDA) is followed by
entropy-coded scan data that runs to the EOI marker (0xD9).

Metadata lives in marker segments that can be dropped without touching
the image data at all:

* APP1 (0xE1) -- EXIF and XMP
* APP13 (0xED) -- Photoshop IRB, which carries IPTC
* COM (0xFE) -- free-text comment

Everything else -- including the scan data -- is copied byte-for-byte.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .exif import build_minimal_exif, parse_tiff

SOI = b"\xff\xd8"
EOI = b"\xff\xd9"

# Markers with no length field and no payload.
_STANDALONE = {0x01, 0xD8, 0xD9} | set(range(0xD0, 0xD8))

# Markers whose segments photo-scrub removes.
def _is_metadata_marker(marker: int, payload: bytes) -> str | None:
    if marker == 0xE1:
        if payload.startswith(b"Exif\x00\x00"):
            return "EXIF"
        if payload.startswith(b"http://ns.adobe.com/xap/1.0/\x00"):
            return "XMP"
        return "APP1"
    if marker == 0xED:
        return "IPTC/Photoshop"
    if marker == 0xFE:
        return "comment"
    return None


@dataclass
class Segment:
    marker: int
    raw: bytes  # marker bytes + length + payload, exactly as in the file
    payload: bytes = b""


@dataclass
class JpegInfo:
    has_gps: bool = False
    gps_entries: int = 0
    orientation: int | None = None
    exif_tags: int = 0
    metadata_segments: list[str] = field(default_factory=list)


@dataclass
class ScrubResult:
    data: bytes
    removed_items: int
    removed_kinds: list[str]
    had_gps: bool


def split_jpeg(data: bytes) -> tuple[list[Segment], bytes]:
    """Split into (segments before/including SOS header, scan data).

    The scan data is everything from just after the SOS segment to the
    end of the file (it ends with EOI). Raises ValueError on malformed
    input.
    """
    if not data.startswith(SOI):
        raise ValueError("not a JPEG file (missing SOI marker)")
    if not data.endswith(EOI):
        raise ValueError("truncated JPEG file (missing EOI marker)")
    segments: list[Segment] = []
    pos = 0
    n = len(data)
    while pos < n:
        if data[pos] != 0xFF:
            raise ValueError(f"corrupt JPEG: expected marker at offset {pos}")
        # Skip padding 0xFF bytes.
        start = pos
        while pos < n and data[pos] == 0xFF:
            pos += 1
        if pos >= n:
            raise ValueError("corrupt JPEG: dangling marker padding")
        marker = data[pos]
        pos += 1
        if marker == 0x00:
            raise ValueError("corrupt JPEG: stuffed byte outside scan data")
        if marker in _STANDALONE:
            segments.append(Segment(marker, data[start:pos]))
            if marker == 0xD9:  # EOI reached without SOS (marker-only file)
                return segments, b""
            continue
        if pos + 2 > n:
            raise ValueError("corrupt JPEG: truncated segment header")
        length = int.from_bytes(data[pos : pos + 2], "big")
        if length < 2 or pos + length > n:
            raise ValueError("corrupt JPEG: segment length out of range")
        seg = Segment(marker, data[start : pos + length], data[pos + 2 : pos + length])
        segments.append(seg)
        pos += length
        if marker == 0xDA:  # SOS: the rest of the file is scan data + EOI
            return segments, data[pos:]
    raise ValueError("corrupt JPEG: no SOS or EOI found")


def inspect_jpeg(data: bytes) -> JpegInfo:
    segments, _scan = split_jpeg(data)
    info = JpegInfo()
    for seg in segments:
        kind = _is_metadata_marker(seg.marker, seg.payload)
        if kind is None:
            continue
        info.metadata_segments.append(kind)
        if kind == "EXIF":
            tiff = parse_tiff(seg.payload[6:])
            if tiff is not None:
                info.has_gps = info.has_gps or tiff.has_gps
                info.gps_entries += tiff.gps_entries
                info.exif_tags += tiff.tag_count
                if tiff.orientation is not None:
                    info.orientation = tiff.orientation
    return info


def scrub_jpeg(data: bytes, keep_orientation: bool = False) -> ScrubResult:
    info = inspect_jpeg(data)
    segments, scan = split_jpeg(data)
    out = bytearray()
    removed = 0
    kinds: list[str] = []
    orientation_written = False
    for seg in segments:
        kind = _is_metadata_marker(seg.marker, seg.payload)
        if kind is None:
            out += seg.raw
            continue
        removed += 1
        kinds.append(kind)
        if (
            keep_orientation
            and kind == "EXIF"
            and info.orientation is not None
            and not orientation_written
        ):
            payload = build_minimal_exif(info.orientation)
            out += b"\xff\xe1" + (len(payload) + 2).to_bytes(2, "big") + payload
            orientation_written = True
    out += scan
    result = bytes(out)
    # Validate the result before anyone writes it anywhere.
    split_jpeg(result)
    return ScrubResult(result, removed, kinds, info.has_gps)


def jpeg_pixel_data(data: bytes) -> bytes:
    """The non-metadata content of a JPEG: every segment that is not a
    metadata segment, plus the scan data. Two files with equal pixel
    data render the same image."""
    segments, scan = split_jpeg(data)
    out = bytearray()
    for seg in segments:
        if _is_metadata_marker(seg.marker, seg.payload) is None:
            out += seg.raw
    out += scan
    return bytes(out)
