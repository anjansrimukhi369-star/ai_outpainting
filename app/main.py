from __future__ import annotations

import io
import time
from pathlib import Path

import gradio as gr
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from PIL import Image, UnidentifiedImageError

from app.gemini_service import expand_with_gemini

MAX_FILE_SIZE = 15 * 1024 * 1024
MAX_SIDE = 2048
OUTPUT_DIR = Path("outputs")
OUTPUT_DIR.mkdir(exist_ok=True)

POSITIONS = [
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


def validate_request(
    image: Image.Image | None,
    width: int,
    height: int,
) -> None:
    if image is None:
        raise ValueError("Please upload an image.")

    if width < 64 or height < 64:
        raise ValueError("Width and height must each be at least 64 pixels.")

    if width > MAX_SIDE or height > MAX_SIDE:
        raise ValueError(f"Each side must be at most {MAX_SIDE} pixels.")

    if width < image.width or height < image.height:
        raise ValueError(
            f"Choose a canvas of at least {image.width} × {image.height} "
            "for this uploaded image."
        )

    if width == image.width and height == image.height:
        raise ValueError(
            "The target canvas is the same size as the uploaded image. "
            "Increase the width, height, or both."
        )


def generate_for_ui(
    image: Image.Image,
    width: int,
    height: int,
    prompt: str,
    position: str,
    image_size: str,
    progress=gr.Progress(track_tqdm=False),
):
    try:
        width = int(width)
        height = int(height)
        validate_request(image, width, height)

        progress(0.15, desc="Preparing expanded canvas")
        progress(0.35, desc="Sending image to Gemini")

        result, model_used = expand_with_gemini(
            source=image,
            target_width=width,
            target_height=height,
            prompt=prompt,
            position=position,
            image_size=image_size,
        )

        progress(0.9, desc="Restoring original image pixels")

        output_path = OUTPUT_DIR / f"expanded_{int(time.time())}.png"
        result.save(output_path)

        progress(1.0, desc="Complete")
        return result, str(output_path), f"Generated using `{model_used}`"

    except Exception as exc:
        raise gr.Error(str(exc)) from exc


def use_uploaded_size(image: Image.Image | None):
    if image is None:
        raise gr.Error("Upload an image first.")

    # Add 25% space on every dimension as a useful starting point.
    width = int(image.width * 1.5)
    height = int(image.height * 1.5)
    return width, height


def build_ui() -> gr.Blocks:
    css = """
    .title {text-align:center; margin-bottom:0}
    .subtitle {text-align:center; opacity:0.75; margin-top:0.3rem}
    """

    with gr.Blocks(title="AI Canvas Expander", css=css) as demo:
        gr.Markdown("# AI Canvas Expander", elem_classes=["title"])
        gr.Markdown(
            "Expand images using Gemini image editing — no NVIDIA GPU required.",
            elem_classes=["subtitle"],
        )

        with gr.Row():
            source = gr.Image(
                type="pil",
                label="1. Upload image",
                sources=["upload", "clipboard"],
            )
            result = gr.Image(
                type="pil",
                format="png",
                label="3. Expanded result",
            )

        with gr.Row():
            width = gr.Number(
                value=1024,
                precision=0,
                label="Target width",
            )
            height = gr.Number(
                value=1024,
                precision=0,
                label="Target height",
            )
            position = gr.Dropdown(
                choices=POSITIONS,
                value="center",
                label="Original image position",
            )

        suggest_size = gr.Button(
            "Suggest canvas size from uploaded image",
            variant="secondary",
        )
        suggest_size.click(
            fn=use_uploaded_size,
            inputs=source,
            outputs=[width, height],
        )

        prompt = gr.Textbox(
            label="2. Describe how the scene should continue",
            lines=3,
            placeholder=(
                "Example: Continue the tropical beach and blue sky naturally, "
                "matching the original lighting and realistic photography."
            ),
        )

        with gr.Accordion("Advanced settings", open=False):
            image_size = gr.Radio(
                choices=["1K", "2K"],
                value="1K",
                label="Gemini output quality",
                info="2K may use more API quota and may not be available on every model.",
            )

        generate = gr.Button("Expand Image", variant="primary")
        model_status = gr.Markdown()

        download_file = gr.File(
            label="Download expanded PNG",
            interactive=False,
        )

        generate.click(
            fn=generate_for_ui,
            inputs=[
                source,
                width,
                height,
                prompt,
                position,
                image_size,
            ],
            outputs=[
                result,
                download_file,
                model_status,
            ],
        )

        gr.Markdown(
            """
            **Important:** Gemini image generation/editing can have separate
            availability, quotas, or billing from normal Gemini text models.
            Keep your `.env` file private and never push it to GitHub.
            """
        )

    return demo


app = FastAPI(
    title="AI Canvas Expander with Gemini",
    version="1.0.0",
    description=(
        "A FastAPI and Gradio application for AI image canvas expansion "
        "using Gemini image editing."
    ),
)


@app.get("/")
def root():
    return {
        "status": "running",
        "gradio_ui": "/ui",
        "api_docs": "/docs",
        "health": "/health",
    }


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post(
    "/api/outpaint",
    responses={200: {"content": {"image/png": {}}}},
)
async def outpaint_api(
    file: UploadFile = File(...),
    width: int = Form(...),
    height: int = Form(...),
    prompt: str = Form(""),
    position: str = Form("center"),
    image_size: str = Form("1K"),
):
    if position not in POSITIONS:
        raise HTTPException(status_code=400, detail="Invalid image position.")

    if image_size not in {"1K", "2K"}:
        raise HTTPException(status_code=400, detail="image_size must be 1K or 2K.")

    if file.content_type not in {"image/png", "image/jpeg", "image/webp"}:
        raise HTTPException(
            status_code=415,
            detail="Upload a PNG, JPEG or WebP image.",
        )

    raw = await file.read()

    if len(raw) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail="Maximum upload size is 15 MB.",
        )

    try:
        source = Image.open(io.BytesIO(raw))
        validate_request(source, width, height)

        result, model_used = expand_with_gemini(
            source=source,
            target_width=width,
            target_height=height,
            prompt=prompt,
            position=position,
            image_size=image_size,
        )

        output = io.BytesIO()
        result.save(output, format="PNG")
        output.seek(0)

        return StreamingResponse(
            output,
            media_type="image/png",
            headers={
                "Content-Disposition": (
                    'attachment; filename="expanded-image.png"'
                ),
                "X-Gemini-Model": model_used,
            },
        )

    except HTTPException:
        raise
    except (ValueError, UnidentifiedImageError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


demo = build_ui()
app = gr.mount_gradio_app(app, demo, path="/ui")
