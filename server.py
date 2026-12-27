"""
MI VOZ - Secure Backend Proxy for Google Nano Banana (Gemini 2.5 Flash Image)
Keeps GOOGLE_API_KEY strictly on the server (never inside the Android APK).
"""

import base64
import datetime
import os
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from google import genai
from google.genai import types

app = FastAPI(title="MI VOZ - Nano Banana Pictogram Backend")

GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")
MAX_DAILY_GENERATIONS = int(os.getenv("MAX_DAILY_GENERATIONS", "50"))
MODEL_NAME = os.getenv("NANO_BANANA_MODEL", "gemini-2.5-flash-image")

_daily_counter = {"date": "", "count": 0}


class GenerateRequest(BaseModel):
    prompt: str


class GenerateResponse(BaseModel):
    image_base64: str
    model: str
    remaining_today: int


def _check_quota() -> int:
    today = datetime.date.today().isoformat()
    if _daily_counter["date"] != today:
        _daily_counter["date"] = today
        _daily_counter["count"] = 0
    if _daily_counter["count"] >= MAX_DAILY_GENERATIONS:
        raise HTTPException(
            status_code=429,
            detail="Límite diario de generaciones alcanzado. Intentá mañana.",
        )
    _daily_counter["count"] += 1
    return MAX_DAILY_GENERATIONS - _daily_counter["count"]


def _build_aac_prompt(user_phrase: str) -> str:
    return (
        "Create a single Augmentative and Alternative Communication (AAC) pictogram illustration "
        f"representing the concept: '{user_phrase.strip()}'. "
        "STRICT VISUAL RULES: "
        "- Uniform flat vector pictogram style similar to ARASAAC, clean dark outlines, clear cheerful colors. "
        "- Pure solid white background. "
        "- Show ONLY ONE simple object or clear action, centered with generous margin. "
        "- ABSOLUTELY NO TEXT, NO LETTERS, NO NUMBERS, NO WORDS inside the image. "
        "- No complex backgrounds, no photorealism, no decorative clutter. "
        "- Easily recognizable and friendly for children."
    )


@app.get("/health")
def health():
    return {
        "status": "ok",
        "model": MODEL_NAME,
        "api_key_configured": bool(GOOGLE_API_KEY),
    }


@app.post("/api/generate-pictogram", response_model=GenerateResponse)
def generate_pictogram(req: GenerateRequest):
    if not GOOGLE_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="El servidor no tiene configurada la variable GOOGLE_API_KEY.",
        )
    clean_prompt = req.prompt.strip()
    if not clean_prompt or len(clean_prompt) > 160:
        raise HTTPException(status_code=400, detail="Ingresá una palabra o frase válida.")

    remaining = _check_quota()

    try:
        client = genai.Client(api_key=GOOGLE_API_KEY)
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=_build_aac_prompt(clean_prompt),
            config=types.GenerateContentConfig(
                response_modalities=["IMAGE"],
            ),
        )
        image_bytes = None
        for part in response.candidates[0].content.parts:
            if part.inline_data and part.inline_data.data:
                image_bytes = part.inline_data.data
                break

        if not image_bytes:
            raise HTTPException(status_code=502, detail="Nano Banana no devolvió una imagen.")

        b64 = base64.b64encode(image_bytes).decode("ascii")
        return GenerateResponse(
            image_base64=b64,
            model=MODEL_NAME,
            remaining_today=remaining,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Error al generar pictograma: {exc}")
