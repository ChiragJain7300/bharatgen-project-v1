"""Deterministic band cropper for targeted 1x re-read retry (header, line_items, totals)."""

from __future__ import annotations

from typing import Literal

from PIL import Image

BandName = Literal["header", "line_items", "totals"]

# Normalized (left, top, right, bottom) ratios for standard A4 Indian procurement docs
DEFAULT_BANDS: dict[BandName, tuple[float, float, float, float]] = {
    "header": (0.0, 0.0, 1.0, 0.28),
    "line_items": (0.0, 0.25, 1.0, 0.75),
    "totals": (0.35, 0.65, 1.0, 1.0),
}


def crop_band(img: Image.Image, band: BandName) -> tuple[Image.Image, tuple[int, int, int, int]]:
    """Crop a named horizontal/totals band and return (cropped_image, pixel_bbox)."""
    w, h = img.size
    left_r, top_r, right_r, bottom_r = DEFAULT_BANDS[band]
    bbox = (
        int(w * left_r),
        int(h * top_r),
        int(w * right_r),
        int(h * bottom_r),
    )
    return img.crop(bbox), bbox


def crop_all_bands(img: Image.Image) -> dict[BandName, tuple[Image.Image, tuple[int, int, int, int]]]:
    """Return cropped images and pixel bounding boxes for all three bands."""
    return {band: crop_band(img, band) for band in ("header", "line_items", "totals")}
