import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from synth import build_jpeg, build_png, build_tiff, build_webp  # noqa: E402

from photo_scrub import core  # noqa: E402
from photo_scrub.cli import main  # noqa: E402
from photo_scrub.exif import parse_tiff  # noqa: E402
from photo_scrub.jpeg import jpeg_pixel_data, scrub_jpeg, split_jpeg  # noqa: E402
from photo_scrub.png import png_pixel_data, scrub_png  # noqa: E402
from photo_scrub.webp import scrub_webp, webp_pixel_data  # noqa: E402


# ---------- EXIF / TIFF ----------

def test_tiff_gps_detected():
    info = parse_tiff(build_tiff(with_gps=True, orientation=6))
    assert info is not None
    assert info.has_gps is True
    assert info.gps_entries == 3
    assert info.orientation == 6


def test_tiff_no_gps():
    info = parse_tiff(build_tiff(with_gps=False))
    assert info is not None
    assert info.has_gps is False
    assert info.orientation == 6


def test_tiff_garbage_rejected():
    assert parse_tiff(b"not a tiff at all") is None


# ---------- JPEG ----------

def test_jpeg_gps_present_before_absent_after():
    data = build_jpeg(with_gps=True)
    before = core.inspect(data)
    assert before.has_gps is True
    result = scrub_jpeg(data)
    after = core.inspect(result.data)
    assert after.has_gps is False
    assert after.metadata_items == []
    assert result.had_gps is True
    assert result.removed_items == 4  # EXIF, XMP, IPTC/Photoshop, comment


def test_jpeg_pixel_data_identical():
    data = build_jpeg(with_gps=True)
    result = scrub_jpeg(data)
    assert jpeg_pixel_data(result.data) == jpeg_pixel_data(data)


def test_jpeg_orientation_dropped_by_default():
    result = scrub_jpeg(build_jpeg(orientation=6))
    assert core.inspect(result.data).orientation is None


def test_jpeg_keep_orientation():
    result = scrub_jpeg(build_jpeg(orientation=6), keep_orientation=True)
    info = core.inspect(result.data)
    assert info.orientation == 6
    assert info.has_gps is False
    # The only tag left is orientation: exactly 1 EXIF tag.
    assert info.exif_tags == 1
    assert jpeg_pixel_data(result.data) == jpeg_pixel_data(build_jpeg(orientation=6))


def test_jpeg_no_gps_clean_input():
    data = build_jpeg(with_gps=False)
    assert core.inspect(data).has_gps is False
    result = scrub_jpeg(data)
    assert result.had_gps is False
    split_jpeg(result.data)  # still valid


def test_jpeg_truncated_rejected():
    with pytest.raises(ValueError):
        split_jpeg(b"\xff\xd8\xff\xe1\x00\x10short")


def test_jpeg_not_a_jpeg_rejected():
    with pytest.raises(ValueError):
        core.inspect(b"\x00\x01\x02\x03")


# ---------- PNG ----------

def test_png_gps_present_before_absent_after():
    data = build_png(with_gps=True)
    assert core.inspect(data).has_gps is True
    result = scrub_png(data)
    after = core.inspect(result.data)
    assert after.has_gps is False
    assert after.metadata_items == []
    assert result.removed_items == 3  # eXIf, tEXt, tIME


def test_png_pixel_data_identical():
    data = build_png(with_gps=True)
    result = scrub_png(data)
    assert png_pixel_data(result.data) == png_pixel_data(data)
    assert png_pixel_data(result.data) != b""


def test_png_keep_orientation():
    result = scrub_png(build_png(orientation=3), keep_orientation=True)
    info = core.inspect(result.data)
    assert info.orientation == 3
    assert info.has_gps is False
    assert info.exif_tags == 1


def test_png_bad_crc_rejected():
    data = bytearray(build_png())
    # Corrupt a byte inside the IDAT payload.
    idx = data.find(b"IDAT") + 6
    data[idx] ^= 0xFF
    with pytest.raises(ValueError):
        core.inspect(bytes(data))


# ---------- WebP ----------

def test_webp_gps_present_before_absent_after():
    data = build_webp(with_gps=True)
    assert core.inspect(data).has_gps is True
    result = scrub_webp(data)
    after = core.inspect(result.data)
    assert after.has_gps is False
    assert after.metadata_items == []
    assert result.removed_items == 2  # EXIF, XMP


def test_webp_pixel_data_identical_and_flags_cleared():
    data = build_webp(with_gps=True)
    result = scrub_webp(data)
    assert webp_pixel_data(result.data) == webp_pixel_data(data)
    # VP8X flags: EXIF (0x08) and XMP (0x04) bits cleared.
    idx = result.data.find(b"VP8X")
    assert result.data[idx + 8] & 0x0C == 0
    # RIFF size consistent with actual length.
    (riff_size,) = struct.unpack_from("<I", result.data, 4)
    assert riff_size + 8 == len(result.data)


def test_webp_keep_orientation():
    result = scrub_webp(build_webp(orientation=8), keep_orientation=True)
    info = core.inspect(result.data)
    assert info.orientation == 8
    assert info.has_gps is False


# ---------- CLI ----------

def test_cli_check_exit_codes(tmp_path):
    photo = tmp_path / "photo.jpg"
    photo.write_bytes(build_jpeg(with_gps=True))
    assert main(["check", str(photo)]) == 1  # GPS found

    assert main(["scrub", str(photo)]) == 0
    cleaned = tmp_path / "photo.scrubbed.jpg"
    assert cleaned.exists()
    # Original untouched.
    assert core.inspect(photo.read_bytes()).has_gps is True
    assert main(["check", str(cleaned)]) == 0


def test_cli_scrub_and_verify(tmp_path):
    photo = tmp_path / "img.png"
    photo.write_bytes(build_png(with_gps=True))
    assert main(["scrub", str(photo)]) == 0
    cleaned = tmp_path / "img.scrubbed.png"
    assert main(["verify", str(photo), str(cleaned)]) == 0
    # Verify must fail when the "cleaned" file still has GPS.
    assert main(["verify", str(photo), str(photo)]) == 1


def test_cli_batch_directory_and_corrupt_skip(tmp_path):
    (tmp_path / "a.jpg").write_bytes(build_jpeg(with_gps=True))
    (tmp_path / "b.png").write_bytes(build_png(with_gps=True))
    (tmp_path / "broken.jpg").write_bytes(b"\xff\xd8garbage-no-eoi")
    (tmp_path / "notes.txt").write_text("not an image")
    sub = tmp_path / "sub"
    sub.mkdir()
    (sub / "c.webp").write_bytes(build_webp(with_gps=True))

    assert main(["scrub", str(tmp_path)]) == 0
    assert (tmp_path / "a.scrubbed.jpg").exists()
    assert (tmp_path / "b.scrubbed.png").exists()
    assert (sub / "c.scrubbed.webp").exists()
    assert not (tmp_path / "broken.scrubbed.jpg").exists()
    for cleaned in ("a.scrubbed.jpg", "b.scrubbed.png"):
        assert core.inspect((tmp_path / cleaned).read_bytes()).has_gps is False
    assert core.inspect((sub / "c.scrubbed.webp").read_bytes()).has_gps is False


def test_cli_in_place(tmp_path):
    photo = tmp_path / "p.jpg"
    photo.write_bytes(build_jpeg(with_gps=True))
    assert main(["scrub", "--in-place", str(photo)]) == 0
    assert not (tmp_path / "p.scrubbed.jpg").exists()
    assert core.inspect(photo.read_bytes()).has_gps is False


def test_cli_keep_orientation_flag(tmp_path):
    photo = tmp_path / "p.jpg"
    photo.write_bytes(build_jpeg(orientation=6))
    assert main(["scrub", "--keep-orientation", str(photo)]) == 0
    info = core.inspect((tmp_path / "p.scrubbed.jpg").read_bytes())
    assert info.orientation == 6
    assert info.has_gps is False


def test_cli_cleaned_copy_keeps_source_permissions(tmp_path):
    import os
    import stat

    photo = tmp_path / "p.jpg"
    photo.write_bytes(build_jpeg(with_gps=True))
    os.chmod(photo, 0o640)
    assert main(["scrub", str(photo)]) == 0
    mode = stat.S_IMODE((tmp_path / "p.scrubbed.jpg").stat().st_mode)
    assert mode == 0o640


def test_cli_unsupported_file_skipped_not_crash(tmp_path):
    weird = tmp_path / "x.jpg"
    weird.write_bytes(b"this is not really a jpeg")
    assert main(["scrub", str(weird)]) == 0
    assert not (tmp_path / "x.scrubbed.jpg").exists()
    assert main(["check", str(weird)]) == 0


# ---------- symlinks ----------

def test_cli_in_place_through_symlink_cleans_the_real_file(tmp_path):
    import os

    real = tmp_path / "real.jpg"
    real.write_bytes(build_jpeg(with_gps=True))
    link = tmp_path / "link.jpg"
    os.symlink(real, link)
    assert main(["scrub", "--in-place", str(link)]) == 0
    # The link survives as a link, and the photo it points at is the
    # one that got cleaned.
    assert link.is_symlink()
    assert core.inspect(real.read_bytes()).has_gps is False


def test_cli_in_place_through_symlink_in_scanned_directory(tmp_path):
    import os

    real = tmp_path / "real.jpg"
    real.write_bytes(build_jpeg(with_gps=True))
    os.symlink(real, tmp_path / "alias.jpg")
    assert main(["scrub", "--in-place", str(tmp_path)]) == 0
    assert (tmp_path / "alias.jpg").is_symlink()
    assert core.inspect(real.read_bytes()).has_gps is False
