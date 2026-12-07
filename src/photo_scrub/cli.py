"""Command-line interface: scrub / check / verify.

Design rules baked in here:

* originals are never modified unless ``--in-place`` is given,
* a scrubbed file is written to a temporary file, re-validated, and
  only then moved into place -- a file that fails validation after
  scrubbing is never written,
* one bad file never stops the batch; it is reported and skipped.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

from . import core


def _collect_files(paths: list[str], recursive_dirs: bool = True) -> list[Path]:
    files: list[Path] = []
    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            pattern = "**/*" if recursive_dirs else "*"
            for child in sorted(p.glob(pattern)):
                if child.is_file() and child.suffix.lower() in core.SUPPORTED_EXTENSIONS:
                    # Do not re-process our own output.
                    if ".scrubbed" not in child.stem:
                        files.append(child)
        elif p.is_file():
            files.append(p)
        else:
            print(f"warning: {p}: no such file or directory", file=sys.stderr)
    return files


def _output_path(src: Path, in_place: bool) -> Path:
    if in_place:
        # Write through symlinks: replacing the link itself would leave
        # the actual photo untouched (still carrying its metadata) and
        # silently destroy the link, so resolve to the real file.
        return Path(os.path.realpath(src))
    return src.with_name(f"{src.stem}.scrubbed{src.suffix}")


def _write_atomic(dest: Path, data: bytes, mode: int = 0o644) -> None:
    """Write via a temp file in the same directory, then rename.

    mkstemp creates files with 0600 permissions; the cleaned copy gets
    the source file's permissions instead, so it stays as shareable as
    the original was.
    """
    fd, tmp = tempfile.mkstemp(dir=str(dest.parent), prefix=dest.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.chmod(tmp, mode)
        os.replace(tmp, dest)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def cmd_scrub(args: argparse.Namespace) -> int:
    files = _collect_files(args.paths)
    if not files:
        print("No supported image files found.")
        return 0
    processed = 0
    total_removed = 0
    gps_files = 0
    skipped = 0
    for path in files:
        try:
            original = path.read_bytes()
            info = core.inspect(original)
            result = core.scrub(original, keep_orientation=args.keep_orientation)
            # Validate the cleaned bytes end-to-end before writing.
            cleaned_info = core.inspect(result.data)
            if cleaned_info.has_gps:
                raise ValueError("internal error: GPS still present after scrub")
            dest = _output_path(path, args.in_place)
            _write_atomic(dest, result.data, mode=path.stat().st_mode & 0o777)
        except (ValueError, OSError) as exc:
            print(f"skipped: {path}: {exc}")
            skipped += 1
            continue
        processed += 1
        total_removed += result.removed_items
        if result.had_gps:
            gps_files += 1
        note = f"removed {result.removed_items} metadata item(s)"
        if result.had_gps:
            note += ", GPS location was present"
        if args.keep_orientation and info.orientation is not None and result.removed_items:
            note += f", kept orientation ({info.orientation})"
        print(f"{path} -> {dest}: {note}")
    print(
        f"Summary: {processed} file(s) processed, "
        f"{total_removed} metadata item(s) removed, "
        f"GPS found in {gps_files} file(s), {skipped} skipped."
    )
    if not args.keep_orientation:
        print(
            "Note: EXIF removal also removes the orientation tag. Photos taken "
            "in portrait may appear rotated in some viewers; pass "
            "--keep-orientation to keep only that one tag."
        )
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    files = _collect_files(args.paths)
    if not files:
        print("No supported image files found.")
        return 0
    gps_found = False
    for path in files:
        try:
            info = core.inspect(path.read_bytes())
        except (ValueError, OSError) as exc:
            print(f"{path}: could not be read ({exc})")
            continue
        if info.has_gps:
            gps_found = True
        gps_text = "YES" if info.has_gps else "no"
        kinds = ", ".join(info.metadata_items) if info.metadata_items else "none"
        print(
            f"{path}: format={info.format} GPS={gps_text} "
            f"exif_tags={info.exif_tags} metadata=[{kinds}]"
        )
    if gps_found:
        print("GPS location data found in at least one file.")
        return 1
    print("No GPS location data found.")
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    original_path = Path(args.original)
    cleaned_path = Path(args.cleaned)
    try:
        original = original_path.read_bytes()
        cleaned = cleaned_path.read_bytes()
        cleaned_info = core.inspect(cleaned)
        same_pixels = core.pixel_data(original) == core.pixel_data(cleaned)
    except (ValueError, OSError) as exc:
        print(f"verify failed: {exc}")
        return 1
    problems = []
    if cleaned_info.has_gps:
        problems.append("cleaned file still contains GPS data")
    if cleaned_info.metadata_items:
        problems.append(
            "cleaned file still contains metadata: " + ", ".join(cleaned_info.metadata_items)
        )
    if not same_pixels:
        problems.append("image (pixel) data differs between original and cleaned file")
    if problems:
        for problem in problems:
            print(f"FAIL: {problem}")
        return 1
    print(
        f"OK: {cleaned_path} has no GPS/EXIF metadata and its image data is "
        f"identical to {original_path}."
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="photo-scrub",
        description=(
            "Remove location and device metadata from photos before sharing "
            "them. Works locally and offline; photos never leave this machine."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_scrub = sub.add_parser("scrub", help="Write cleaned copies of photos.")
    p_scrub.add_argument("paths", nargs="+", help="Image files or directories.")
    p_scrub.add_argument(
        "--in-place",
        action="store_true",
        help="Overwrite the original files instead of writing .scrubbed copies.",
    )
    p_scrub.add_argument(
        "--keep-orientation",
        action="store_true",
        help="Keep only the EXIF orientation tag so portrait photos stay upright.",
    )
    p_scrub.set_defaults(func=cmd_scrub)

    p_check = sub.add_parser("check", help="Report metadata without changing anything.")
    p_check.add_argument("paths", nargs="+", help="Image files or directories.")
    p_check.set_defaults(func=cmd_check)

    p_verify = sub.add_parser("verify", help="Confirm a cleaned file is metadata-free and pixel-identical.")
    p_verify.add_argument("original")
    p_verify.add_argument("cleaned")
    p_verify.set_defaults(func=cmd_verify)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
