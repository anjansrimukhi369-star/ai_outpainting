from __future__ import annotations

import io
import os

from dotenv import load_dotenv
from google import genai
from google.genai import types
from PIL import Image, ImageOps

from app.canvas import Position, nearest_supported_aspect_ratio, prepare_canvas

load_dotenv()

FALLBACK_MODELS = [
    "gemini-3.1-flash-image",
    "gemini-3.1-flash-lite-image",
    "gemini-2.5-flash-image",
]


def _model_candidates() -> list[str]:
    configured = os.getenv("GEMINI_IMAGE_MODEL", "").strip()
    models: list[str] = []

    if configured:
        models.append(configured)

    for model in FALLBACK_MODELS:
        if model not in models:
            models.append(model)

    return models


def _extract_generated_image(response) -> Image.Image:
    """
    Extract the first generated image from a Gemini generate_content response.
    """
    parts = getattr(response, "parts", None)

    if not parts and getattr(response, "candidates", None):
        candidate = response.candidates[0]
        content = getattr(candidate, "content", None)
        parts = getattr(content, "parts", None)

    if not parts:
        raise RuntimeError(
            "Gemini returned no output parts. The image request may have been "
            "blocked or the account may not have image-generation access."
        )

    text_messages: list[str] = []

    for part in parts:
        inline_data = getattr(part, "inline_data", None)

        if inline_data is not None and getattr(inline_data, "data", None):
            data = inline_data.data
            if isinstance(data, str):
                import base64
                data = base64.b64decode(data)

            return Image.open(io.BytesIO(data)).convert("RGB")

        text = getattr(part, "text", None)
        if text:
            text_messages.append(text)

    details = " ".join(text_messages).strip()
    if details:
        raise RuntimeError(f"Gemini returned text but no generated image: {details}")

    raise RuntimeError(
        "Gemini returned no image. Check image-model access, quota and safety status."
    )


def expand_with_gemini(
    source: Image.Image,
    target_width: int,
    target_height: int,
    prompt: str,
    position: Position = "center",
    image_size: str = "1K",
) -> tuple[Image.Image, str]:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()

    if not api_key or api_key.startswith("AIza_your"):
        raise RuntimeError(
            "GEMINI_API_KEY is missing. Copy .env.example to .env and paste "
            "your Google AI Studio API key."
        )

    source = ImageOps.exif_transpose(source).convert("RGB")
    canvas, original_box = prepare_canvas(
        source=source,
        target_width=target_width,
        target_height=target_height,
        position=position,
    )

    aspect_ratio = nearest_supported_aspect_ratio(
        canvas.width,
        canvas.height,
    )

    user_prompt = (prompt or "").strip() or (
        "Continue the surrounding scene naturally with matching lighting, "
        "perspective, colors, textures and photographic style."
    )

    instruction = f"""
Perform an image outpainting edit on the supplied guide image.

The clear rectangular photograph inside the larger canvas is the protected
original image. Preserve its subject, identity, objects, composition, facial
features, text and visual details.

Generate only the softly blurred or lightly shaded surroundings outside that
clear rectangle. Extend the scene naturally to all canvas edges.

User direction:
{user_prompt}

Rules:
- Return one complete edited image.
- No border, frame, blank region or checkerboard.
- Match the original lighting, colors, perspective and camera style.
- Do not duplicate the main subject.
- Do not add text or a watermark.
"""

    client = genai.Client(api_key=api_key)
    errors: list[str] = []

    for model in _model_candidates():
        try:
            config_kwargs = {
                "response_modalities": ["TEXT", "IMAGE"],
                "image_config": types.ImageConfig(
                    aspect_ratio=aspect_ratio,
                    image_size=image_size,
                ),
            }

            response = client.models.generate_content(
                model=model,
                contents=[instruction, canvas],
                config=types.GenerateContentConfig(**config_kwargs),
            )

            generated = _extract_generated_image(response)

            # Fit Gemini's supported aspect-ratio output to the exact requested size.
            generated = ImageOps.fit(
                generated,
                canvas.size,
                method=Image.Resampling.LANCZOS,
                centering=(0.5, 0.5),
            )

            # Restore the exact uploaded pixels.
            generated.paste(source, (original_box[0], original_box[1]))
            return generated, model

        except Exception as exc:
            errors.append(f"{model}: {exc}")

    raise RuntimeError(
        "None of the Gemini image models worked with this API key.\n\n"
        + "\n\n".join(errors)
        + "\n\nOpen the terminal where Uvicorn is running for the complete error. "
          "A normal Gemini text key may still require image-generation quota "
          "or billing access."
    )
