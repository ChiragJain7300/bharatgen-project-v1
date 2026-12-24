"""Image degradation suite for stress testing (blur, rotation, JPEG artifacts, stamps)."""

from __future__ import annotations

import io
import random

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter


def apply_blur(img: Image.Image, radius: float = 1.6) -> Image.Image:
    return img.filter(ImageFilter.GaussianBlur(radius=radius))


def apply_rotation(img: Image.Image, angle_deg: float = 3.5) -> Image.Image:
    return img.rotate(angle_deg, resample=Image.Resampling.BICUBIC, expand=True, fillcolor="white")


def apply_jpeg_compression(img: Image.Image, quality: int = 25) -> Image.Image:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=quality)
    buf.seek(0)
    return Image.open(buf).convert("RGB")


def apply_brightness(img: Image.Image, factor: float = 0.72) -> Image.Image:
    return ImageEnhance.Brightness(img).enhance(factor)


def apply_stamp_overlay(
    img: Image.Image,
    text: str = "RECEIVED",
    *,
    position: tuple[float, float] = (0.58, 0.74),
    color: tuple[int, int, int, int] = (180, 30, 30, 120),
    angle_deg: float = -18.0,
) -> Image.Image:
    """Overlay a semi-transparent rubber stamp at normalized (x, y) coordinates."""
    base = img.convert("RGBA")
    w, h = base.size
    stamp_w, stamp_h = max(160, w // 3), max(54, h // 14)
    overlay = Image.new("RGBA", (stamp_w, stamp_h), (255, 255, 255, 0))
    draw = ImageDraw.Draw(overlay)
    draw.rectangle((4, 4, stamp_w - 4, stamp_h - 4), outline=color, width=4)
    draw.text((stamp_w // 4, stamp_h // 3), text, fill=color)
    rotated = overlay.rotate(angle_deg, resample=Image.Resampling.BICUBIC, expand=True)
    x = max(0, min(w - rotated.width, int(w * position[0])))
    y = max(0, min(h - rotated.height, int(h * position[1])))
    base.alpha_composite(rotated, dest=(x, y))
    return base.convert("RGB")


def degrade_image(img: Image.Image, profile: str = "mild", seed: int = 42) -> Image.Image:
    """Apply a named degradation profile ('none', 'mild', 'heavy', 'stamp', 'skew')."""
    rng = random.Random(seed)
    out = img.convert("RGB")
    if profile == "none":
        return out
    if profile == "mild":
        out = apply_rotation(out, rng.uniform(-2.0, 2.0))
        out = apply_blur(out, radius=0.9)
        return apply_jpeg_compression(out, quality=45)
    if profile == "heavy":
        out = apply_rotation(out, rng.uniform(-5.0, 5.0))
        out = apply_blur(out, radius=1.8)
        out = apply_brightness(out, 0.72)
        return apply_jpeg_compression(out, quality=22)
    if profile == "stamp":
        return apply_stamp_overlay(out, text="APPROVED / PAID")
    if profile == "skew":
        return apply_rotation(out, rng.choice([-4.5, 4.5]))
    raise ValueError(f"Unknown degradation profile: {profile}")
