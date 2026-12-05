"""Format dispatch: detect JPEG / PNG / WebP, inspect, scrub, compare."""

from __future__ import annotations

from dataclasses import dataclass, field

from . import jpeg, png, webp

SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


@dataclass
class FileInfo:
    format: str
    has_gps: bool = False
    gps_entries: int = 0
    orientation: int | None = None
    exif_tags: int = 0
    metadata_items: list[str] = field(default_factory=list)

    @property
    def has_metadata(self) -> bool:
        return bool(self.metadata_items)


@dataclass
class FileScrub:
    data: bytes
    removed_items: int
    removed_kinds: list[str]
    had_gps: bool


def detect_format(data: bytes) -> str | None:
    if data.startswith(jpeg.SOI):
        return "jpeg"
    if data.startswith(png.SIGNATURE):
        return "png"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def inspect(data: bytes) -> FileInfo:
    fmt = detect_format(data)
    if fmt == "jpeg":
        i = jpeg.inspect_jpeg(data)
        return FileInfo("jpeg", i.has_gps, i.gps_entries, i.orientation, i.exif_tags, i.metadata_segments)
    if fmt == "png":
        i = png.inspect_png(data)
        return FileInfo("png", i.has_gps, i.gps_entries, i.orientation, i.exif_tags, i.metadata_chunks)
    if fmt == "webp":
        i = webp.inspect_webp(data)
        return FileInfo("webp", i.has_gps, i.gps_entries, i.orientation, i.exif_tags, i.metadata_chunks)
    raise ValueError("unsupported file type (expected JPEG, PNG or WebP)")


def scrub(data: bytes, keep_orientation: bool = False) -> FileScrub:
    fmt = detect_format(data)
    if fmt == "jpeg":
        r = jpeg.scrub_jpeg(data, keep_orientation)
        return FileScrub(r.data, r.removed_items, r.removed_kinds, r.had_gps)
    if fmt == "png":
        r = png.scrub_png(data, keep_orientation)
        return FileScrub(r.data, r.removed_items, r.removed_kinds, r.had_gps)
    if fmt == "webp":
        r = webp.scrub_webp(data, keep_orientation)
        return FileScrub(r.data, r.removed_items, r.removed_kinds, r.had_gps)
    raise ValueError("unsupported file type (expected JPEG, PNG or WebP)")


def pixel_data(data: bytes) -> bytes:
    fmt = detect_format(data)
    if fmt == "jpeg":
        return jpeg.jpeg_pixel_data(data)
    if fmt == "png":
        return png.png_pixel_data(data)
    if fmt == "webp":
        return webp.webp_pixel_data(data)
    raise ValueError("unsupported file type (expected JPEG, PNG or WebP)")
