"""
Escucha Mi Voz - Backend de Pictogramas
100% gratuito mediante el catálogo oficial de +13.000 pictogramas ARASAAC,
con soporte opcional para Google Nano Banana (Gemini 2.5 Flash Image) si la clave tiene facturación.
"""

import base64
import datetime
import json
import os
import re
import urllib.parse
import urllib.request
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI(title="Escucha Mi Voz - Pictogram Backend")

GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY", "")
MAX_DAILY_GENERATIONS = int(os.getenv("MAX_DAILY_GENERATIONS", "100"))
MODEL_NAME = os.getenv("NANO_BANANA_MODEL", "gemini-2.5-flash-image")

_daily_counter = {"date": "", "count": 0}

STOP_WORDS = {
    "quiero", "necesito", "tengo", "estoy", "dame", "mi", "mis", "tu", "su",
    "un", "una", "unos", "unas", "el", "la", "los", "las", "de", "del",
    "al", "a", "en", "con", "por", "para", "me", "te", "se", "ir", "ver",
    "tomar", "tomando", "comer", "comiendo", "jugar", "jugando", "gusta"
}

SYNONYMS = {
    "coca": "refresco",
    "gaseosa": "refresco",
    "bici": "bicicleta",
    "celu": "teléfono móvil",
    "tele": "televisión",
    "compu": "ordenador",
    "bondi": "autobús",
    "colectivo": "autobús",
    "auto": "coche",
    "panza": "barriga",
    "pileta": "piscina",
    "paty": "hamburguesa",
    "fideos": "espaguetis",
    "banana": "plátano",
    "jugo": "zumo",
    "frutilla": "fresa",
    "durazno": "melocotón",
    "pochoclo": "palomitas",
    "chupete": "chupete",
    "mamadera": "biberón",
}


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
            detail="Límite diario alcanzado. Intentá mañana.",
        )
    _daily_counter["count"] += 1
    return MAX_DAILY_GENERATIONS - _daily_counter["count"]


def _search_arasaac_free(user_phrase: str) -> bytes | None:
    headers = {"User-Agent": "EscuchaMiVoz/1.0"}
    clean = re.sub(r"[^\w\sáéíóúüñ]", " ", user_phrase.lower()).strip()
    words = [w for w in clean.split() if w]

    candidates = [clean]
    keywords = [w for w in words if w not in STOP_WORDS]
    if keywords:
        candidates.append(" ".join(keywords))
        for kw in keywords:
            if kw in SYNONYMS:
                candidates.append(SYNONYMS[kw])
            candidates.append(kw)
    for w in words:
        if w in SYNONYMS:
            candidates.append(SYNONYMS[w])

    seen = set()
    for term in candidates:
        term = term.strip()
        if not term or term in seen:
            continue
        seen.add(term)
        try:
            url = f"https://api.arasaac.org/v1/pictograms/es/search/{urllib.parse.quote(term)}"
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=12) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                if data and isinstance(data, list) and len(data) > 0:
                    picto_id = data[0]["_id"]
                    png_url = f"https://static.arasaac.org/pictograms/{picto_id}/{picto_id}_500.png"
                    req2 = urllib.request.Request(png_url, headers=headers)
                    with urllib.request.urlopen(req2, timeout=12) as resp2:
                        return resp2.read()
        except Exception:
            continue
    return None


@app.get("/health")
def health():
    return {
        "status": "ok",
        "mode": "free-arasaac-plus-optional-nano-banana",
        "api_key_configured": bool(GOOGLE_API_KEY),
    }


@app.post("/api/generate-pictogram", response_model=GenerateResponse)
def generate_pictogram(req: GenerateRequest):
    clean_prompt = req.prompt.strip()
    if not clean_prompt or len(clean_prompt) > 160:
        raise HTTPException(status_code=400, detail="Ingresá una palabra o frase válida.")

    remaining = _check_quota()

    # 1. Buscar gratis en el catálogo oficial de +13.000 pictogramas ARASAAC (0 costo)
    image_bytes = _search_arasaac_free(clean_prompt)
    if image_bytes:
        return GenerateResponse(
            image_base64=base64.b64encode(image_bytes).decode("ascii"),
            model="arasaac-free",
            remaining_today=remaining,
        )

    raise HTTPException(
        status_code=404,
        detail=f"No se encontró un pictograma para '{clean_prompt}'. Probá con una palabra más simple (ej: 'bicicleta', 'helado', 'perro').",
    )
