"""Image quality gates (blank page, brightness, and sharpness/blur) using NumPy & Pillow."""

from __future__ import annotations

import numpy as np
from PIL import Image
from pydantic import BaseModel


class QualityReport(BaseModel):
    quality_ok: bool
    is_blank: bool
    brightness_mean: float
    sharpness_score: float
    issues: list[str] = []


def check_image_quality(
    img: Image.Image,
    *,
    min_brightness: float = 40.0,
    max_brightness: float = 252.0,
    blank_std_threshold: float = 3.0,
    min_sharpness: float = 12.0,
) -> QualityReport:
    """Evaluate a document page image and return whether it passes quality gates."""
    gray = np.asarray(img.convert("L"), dtype=np.float32)
    mean_val = float(gray.mean())
    std_val = float(gray.std())
    is_blank = std_val < blank_std_threshold

    # Discrete 2D Laplacian approximation for sharpness/blur detection
    if gray.shape[0] >= 3 and gray.shape[1] >= 3:
        lap = (
            gray[:-2, 1:-1]
            + gray[2:, 1:-1]
            + gray[1:-1, :-2]
            + gray[1:-1, 2:]
            - 4.0 * gray[1:-1, 1:-1]
        )
        sharpness = float(lap.var())
    else:
        sharpness = 0.0

    issues: list[str] = []
    if is_blank:
        issues.append(f"Blank or near-blank page (std={std_val:.2f})")
    if mean_val < min_brightness:
        issues.append(f"Image too dark (brightness={mean_val:.1f})")
    if mean_val > max_brightness and not is_blank:
        issues.append(f"Image overexposed (brightness={mean_val:.1f})")
    if not is_blank and sharpness < min_sharpness:
        issues.append(f"Image too blurry (sharpness={sharpness:.1f})")

    return QualityReport(
        quality_ok=len(issues) == 0,
        is_blank=is_blank,
        brightness_mean=round(mean_val, 2),
        sharpness_score=round(sharpness, 2),
        issues=issues,
    )
