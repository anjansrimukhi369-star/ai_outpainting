# AI Canvas Expander using Gemini

A GitHub-ready image outpainting project built with:

- Gradio
- FastAPI
- Pillow
- Google GenAI SDK
- Gemini image generation/editing

No NVIDIA GPU is required. Image generation runs through the Gemini API.

## Project flow

1. Upload an image.
2. Choose a larger width and height.
3. Pillow creates an expanded guide canvas.
4. The app sends the guide image and prompt to Gemini.
5. Gemini generates the expanded scene.
6. The exact original pixels are pasted back into the output.
7. Download the result as PNG.

## Project structure

```text
ai_canvas_expander_gemini/
├── app/
│   ├── __init__.py
│   ├── canvas.py
│   ├── gemini_service.py
│   └── main.py
├── outputs/
│   └── .gitkeep
├── .env.example
├── .gitignore
├── README.md
└── requirements.txt
```

## Setup on Windows

### 1. Open the folder in VS Code

Extract the ZIP and open the `ai_canvas_expander_gemini` folder.

### 2. Create a virtual environment

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

If activation is blocked:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\venv\Scripts\Activate.ps1
```

### 3. Add your Gemini API key

Copy `.env.example` and rename the copy to:

```text
.env
```

Inside `.env`:

```env
GEMINI_API_KEY=AIza_paste_your_actual_key_here
GEMINI_IMAGE_MODEL=gemini-3.1-flash-image
```

Do not add quotation marks around the key.

Do not upload `.env` to GitHub.

### 4. Start the application

```powershell
uvicorn app.main:app --reload
```

Open:

- Gradio UI: http://127.0.0.1:8000/ui
- FastAPI docs: http://127.0.0.1:8000/docs
- Health check: http://127.0.0.1:8000/health

## Suggested first test

Use a landscape image around 600 × 400.

Set:

- Width: 1024
- Height: 768
- Position: center
- Quality: 1K

Prompt:

```text
Continue the beach, ocean and sky naturally. Match the original sunlight,
perspective, colors and realistic photographic appearance.
```

## FastAPI endpoint

```text
POST /api/outpaint
```

PowerShell example:

```powershell
curl.exe -X POST "http://127.0.0.1:8000/api/outpaint" `
  -F "file=@beach.jpg" `
  -F "width=1024" `
  -F "height=768" `
  -F "prompt=Continue the beach and sky naturally" `
  -F "position=center" `
  -F "image_size=1K" `
  --output expanded.png
```

## Model fallback

The application tries these image models:

1. `gemini-3.1-flash-image`
2. `gemini-3.1-flash-lite-image`
3. `gemini-2.5-flash-image`

You can change the preferred model in `.env`.

## Important limitations

Gemini image models accept supported aspect ratios rather than every exact pixel
size. The application requests the closest supported ratio, fits the generated
result to your selected canvas, and then restores the original pixels.

Access to image generation can be different from access to normal Gemini text
models. A working Gemini text API key does not always guarantee image-model
quota or availability.

## Uploading to GitHub

After testing:

```powershell
git init
git add .
git commit -m "Initial commit: Gemini AI Canvas Expander"
git branch -M main
git remote add origin YOUR_GITHUB_REPOSITORY_URL
git push -u origin main
```

Before pushing, confirm that `.env` is not included:

```powershell
git status
```

Only `.env.example` should be uploaded.

## Gemini output format

The Gemini Interactions API currently returns generated images as JPEG for this
response format. The app reads that JPEG result, restores the exact uploaded
pixels, and then saves the final downloadable image as PNG.

## Important SDK update

This version uses the official `client.models.generate_content()` image-editing
flow. After replacing an older project folder, upgrade the Google SDK:

```powershell
pip install --upgrade google-genai
```
