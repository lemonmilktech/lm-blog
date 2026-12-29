#!/usr/bin/env python3
"""Preprocess blog images before publishing.

Operations performed on supported images in the target directory:
  1. Convert HEIC/HEIF images to JPG.
  2. Apply EXIF orientation and strip ALL Exif/GPS/XMP/IPTC metadata completely.
  3. Resize proportionally if the longest edge exceeds --max-edge (default: 2000px).

Usage:
  python scripts/prep_images.py src/assets/images/001
  python scripts/prep_images.py src/assets/images/001 --max-edge 2000 --quality 88
"""

from __future__ import annotations

import argparse
import io
import os
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageCms, ImageOps

try:
    import pillow_heif

    pillow_heif.register_heif_opener()
    HEIF_ENABLED = True
except ImportError:
    HEIF_ENABLED = False

SUPPORTED_EXTENSIONS = {".heic", ".heif", ".jpg", ".jpeg", ".png", ".webp"}
HEIC_EXTENSIONS = {".heic", ".heif"}
JPG_EXTENSIONS = {".jpg", ".jpeg"}


def convert_to_srgb(img: Image.Image) -> Image.Image:
    """Convert embedded ICC color profile (e.g., Display P3) to sRGB if present."""
    icc_bytes = img.info.get("icc_profile")
    if not icc_bytes:
        return img
    try:
        src_profile = ImageCms.ImageCmsProfile(io.BytesIO(icc_bytes))
        dst_profile = ImageCms.createProfile("sRGB")
        target_mode = "RGBA" if img.mode == "RGBA" else "RGB"
        if img.mode not in ("RGB", "RGBA"):
            img = img.convert(target_mode)
        converted = ImageCms.profileToProfile(img, src_profile, dst_profile, outputMode=img.mode)
        return converted if converted is not None else img
    except Exception:
        return img


def strip_all_metadata(img: Image.Image) -> Image.Image:
    """Recreate the image strictly from raw pixel bytes so no metadata survives."""
    clean = Image.frombytes(img.mode, img.size, img.tobytes())
    return clean


def flatten_to_rgb(img: Image.Image) -> Image.Image:
    """Convert image to RGB, compositing transparency onto pure white."""
    if img.mode == "RGB":
        return img
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.split()[3])
        return bg
    return img.convert("RGB")


def resize_if_needed(img: Image.Image, max_edge: int) -> tuple[Image.Image, bool]:
    width, height = img.size
    longest = max(width, height)
    if longest <= max_edge:
        return img, False
    scale = max_edge / float(longest)
    new_size = (max(1, round(width * scale)), max(1, round(height * scale)))
    return img.resize(new_size, Image.Resampling.LANCZOS), True


def format_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.2f} MB"


def process_image(
    src_path: Path,
    max_edge: int,
    quality: int,
    keep_heic: bool,
) -> tuple[Path, str]:
    ext = src_path.suffix.lower()
    is_heic = ext in HEIC_EXTENSIONS
    if is_heic and not HEIF_ENABLED:
        raise RuntimeError(
            "pillow-heif is required to process HEIC/HEIF files. "
            "Install it with: python -m pip install -r scripts/requirements.txt"
        )

    before_bytes = src_path.stat().st_size

    with Image.open(src_path) as raw_img:
        before_exif_count = len(raw_img.getexif())
        # 1. Apply EXIF orientation BEFORE stripping metadata.
        img = ImageOps.exif_transpose(raw_img)
        # 2. Convert Display P3 / wide-gamut ICC profile to sRGB safely.
        img = convert_to_srgb(img)
        before_size = img.size

        # 3. Determine output path and mode.
        if is_heic:
            dst_path = src_path.with_suffix(".jpg")
            img = flatten_to_rgb(img)
            save_format = "JPEG"
        elif ext in JPG_EXTENSIONS:
            dst_path = src_path
            img = flatten_to_rgb(img)
            save_format = "JPEG"
        elif ext == ".png":
            dst_path = src_path
            if img.mode not in ("RGB", "RGBA", "L", "LA"):
                img = img.convert("RGBA" if "transparency" in img.info else "RGB")
            save_format = "PNG"
        elif ext == ".webp":
            dst_path = src_path
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGBA" if "transparency" in img.info else "RGB")
            save_format = "WEBP"
        else:
            raise ValueError(f"Unsupported extension: {ext}")

        # 4. Resize proportionally if longest edge exceeds max_edge.
        img, resized = resize_if_needed(img, max_edge)
        after_size = img.size

        # 5. Strip ALL metadata (Exif, GPS, XMP, IPTC, ICC, comments, MakerNote).
        clean_img = strip_all_metadata(img)

    # 6. Write atomically to destination.
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=dst_path.parent, suffix=dst_path.suffix)
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        if save_format == "JPEG":
            clean_img.save(
                tmp_path,
                format="JPEG",
                quality=quality,
                optimize=True,
                progressive=True,
            )
        elif save_format == "PNG":
            clean_img.save(tmp_path, format="PNG", optimize=True)
        elif save_format == "WEBP":
            clean_img.save(tmp_path, format="WEBP", quality=quality, method=6)
        os.replace(tmp_path, dst_path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise

    # 7. Verify zero EXIF tags remain.
    with Image.open(dst_path) as check_img:
        after_exif_count = len(check_img.getexif())
        if after_exif_count != 0:
            raise RuntimeError(
                f"Metadata strip verification failed for {dst_path}: "
                f"{after_exif_count} EXIF tag(s) remained."
            )

    # 8. Remove source HEIC/HEIF unless --keep-heic was explicitly passed.
    removed_heic = False
    if is_heic and not keep_heic and src_path.exists() and src_path != dst_path:
        src_path.unlink()
        removed_heic = True

    after_bytes = dst_path.stat().st_size
    flags = []
    if is_heic:
        flags.append("HEIC->JPG" + (" (src removed)" if removed_heic else " (src kept)"))
    if resized:
        flags.append("RESIZED")
    flags.append(f"EXIF {before_exif_count}->0")

    summary = (
        f"[OK] {src_path.name} -> {dst_path.name} | "
        f"{before_size[0]}x{before_size[1]} -> {after_size[0]}x{after_size[1]} | "
        f"{format_size(before_bytes)} -> {format_size(after_bytes)} | "
        + ", ".join(flags)
    )
    return dst_path, summary


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Convert HEIC to JPG, strip all Exif/GPS metadata, and resize images."
    )
    parser.add_argument("target_dir", type=Path, help="Folder containing images to preprocess")
    parser.add_argument(
        "--max-edge",
        type=int,
        default=2000,
        help="Maximum length in pixels for the longest edge (default: 2000)",
    )
    parser.add_argument(
        "--quality",
        type=int,
        default=88,
        help="JPEG/WebP quality 1-100 (default: 88)",
    )
    parser.add_argument(
        "--keep-heic",
        action="store_true",
        help="Keep original HEIC/HEIF files after JPG conversion",
    )
    args = parser.parse_args()

    target_dir = args.target_dir.resolve()
    if not target_dir.exists() or not target_dir.is_dir():
        print(f"[ERROR] Directory not found: {target_dir}", file=sys.stderr)
        return 1

    if args.max_edge <= 0:
        print("[ERROR] --max-edge must be a positive integer.", file=sys.stderr)
        return 1

    if not (1 <= args.quality <= 100):
        print("[ERROR] --quality must be between 1 and 100.", file=sys.stderr)
        return 1

    files = sorted(
        p
        for p in target_dir.iterdir()
        if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
    )

    if not files:
        print(f"[INFO] No supported images found in: {target_dir}")
        return 0

    print(
        f"Processing {len(files)} image(s) in {target_dir} "
        f"(max_edge={args.max_edge}px, quality={args.quality}, heif={HEIF_ENABLED})..."
    )

    produced_paths: set[Path] = set()
    processed_count = 0

    for file_path in files:
        if file_path.resolve() in produced_paths:
            continue
        dst_path, summary = process_image(
            file_path,
            max_edge=args.max_edge,
            quality=args.quality,
            keep_heic=args.keep_heic,
        )
        produced_paths.add(dst_path.resolve())
        processed_count += 1
        print(summary)

    print(f"Done. Processed {processed_count} image(s) with EXIF metadata completely removed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
