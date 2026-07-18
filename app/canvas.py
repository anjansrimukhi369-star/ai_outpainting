from __future__ import annotations

from typing import Literal

from PIL import Image, ImageDraw, ImageFilter, ImageOps

Position = Literal[
    "center",
    "left",
    "right",
    "top",
    "bottom",
    "top-left",
    "top-right",
    "bottom-left",
    "bottom-right",
]


def normalize_dimension(value: int) -> int:
    """Keep dimensions valid and divisible by 8."""
    value = max(64, int(value))
    return (value // 8) * 8


def calculate_position(
    canvas_width: int,
    canvas_height: int,
    image_width: int,
    image_height: int,
    position: Position,
) -> tuple[int, int]:
    horizontal = {
        "left": 0,
        "center": (canvas_width - image_width) // 2,
        "right": canvas_width - image_width,
    }
    vertical = {
        "top": 0,
        "center": (canvas_height - image_height) // 2,
        "bottom": canvas_height - image_height,
    }

    if position == "center":
        return horizontal["center"], vertical["center"]
    if position in {"left", "right"}:
        return horizontal[position], vertical["center"]
    if position in {"top", "bottom"}:
        return horizontal["center"], vertical[position]

    vertical_name, horizontal_name = position.split("-")
    return horizontal[horizontal_name], vertical[vertical_name]


def prepare_canvas(
    source: Image.Image,
    target_width: int,
    target_height: int,
    position: Position = "center",
) -> tuple[Image.Image, tuple[int, int, int, int]]:
    """
    Create an expanded guide canvas.

    The original image is placed on a larger canvas. The added region is filled
    with a softly blurred continuation and a subtle guide overlay so Gemini can
    understand which area should be regenerated.
    """
    source = ImageOps.exif_transpose(source).convert("RGB")
    target_width = normalize_dimension(target_width)
    target_height = normalize_dimension(target_height)

    if target_width < source.width or target_height < source.height:
        raise ValueError(
            f"The target canvas must be at least {source.width} × {source.height}."
        )

    x, y = calculate_position(
        target_width,
        target_height,
        source.width,
        source.height,
        position,
    )

    # Blurred extension gives Gemini useful scene context.
    background = ImageOps.fit(
        source,
        (target_width, target_height),
        method=Image.Resampling.LANCZOS,
    ).filter(ImageFilter.GaussianBlur(radius=24))

    canvas = background.copy()
    canvas.paste(source, (x, y))

    # Add a light guide over only the region Gemini should replace.
    guide = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(guide)

    original_box = (x, y, x + source.width, y + source.height)

    # Shade all expanded areas lightly while preserving the source area.
    if y > 0:
        draw.rectangle((0, 0, target_width, y), fill=(255, 255, 255, 48))
    if y + source.height < target_height:
        draw.rectangle(
            (0, y + source.height, target_width, target_height),
            fill=(255, 255, 255, 48),
        )
    if x > 0:
        draw.rectangle((0, y, x, y + source.height), fill=(255, 255, 255, 48))
    if x + source.width < target_width:
        draw.rectangle(
            (x + source.width, y, target_width, y + source.height),
            fill=(255, 255, 255, 48),
        )

    canvas = Image.alpha_composite(canvas.convert("RGBA"), guide).convert("RGB")
    return canvas, original_box


def nearest_supported_aspect_ratio(width: int, height: int) -> str:
    """Return a Gemini-supported aspect ratio nearest to the requested canvas."""
    supported = {
        "1:1": 1.0,
        "2:3": 2 / 3,
        "3:2": 3 / 2,
        "3:4": 3 / 4,
        "4:3": 4 / 3,
        "4:5": 4 / 5,
        "5:4": 5 / 4,
        "9:16": 9 / 16,
        "16:9": 16 / 9,
        "21:9": 21 / 9,
    }
    requested = width / height
    return min(supported, key=lambda key: abs(supported[key] - requested))
