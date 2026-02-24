from __future__ import annotations

import logging
import os
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

import speech_recognition as sr
from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

try:
    from .ai_service import AIService, AIServiceError
    from .validators import (
        BrandRequest,
        ChatRequest,
        ColorRequest,
        ContentRequest,
        LogoImageRequest,
        LogoPromptRequest,
        SentimentRequest,
        sanitize_text,
    )
except ImportError:
    from ai_service import AIService, AIServiceError
    from validators import (
        BrandRequest,
        ChatRequest,
        ColorRequest,
        ContentRequest,
        LogoImageRequest,
        LogoPromptRequest,
        SentimentRequest,
        sanitize_text,
    )

load_dotenv()

BACKEND_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BACKEND_DIR.parent
FRONTEND_DIR = PROJECT_ROOT / "frontend"
STATIC_DIR = BACKEND_DIR / "static"
GENERATED_DIR = STATIC_DIR / "generated_logos"
GENERATED_DIR.mkdir(parents=True, exist_ok=True)

MAX_AUDIO_BYTES = int(os.getenv("MAX_AUDIO_MB", "10")) * 1024 * 1024
MAX_BODY_BYTES = int(os.getenv("MAX_REQUEST_MB", "12")) * 1024 * 1024
ALLOWED_AUDIO_EXTENSIONS = {".wav", ".flac", ".aif", ".aiff"}
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("bizforge.api")

app = FastAPI(
    title="BizForge API",
    description="GenAI-powered branding suite backend",
    version="1.0.0",
)

origins = [origin.strip() for origin in os.getenv("CORS_ORIGINS", "*").split(",")]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
ai_service = AIService(output_dir=GENERATED_DIR)


def response_payload(*, success: bool, data: Any = None, error: str | None = None) -> dict[str, Any]:
    return {"success": success, "data": data, "error": error}


@app.middleware("http")
async def request_context_middleware(request: Request, call_next):  # type: ignore[no-untyped-def]
    request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
    request.state.request_id = request_id

    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > MAX_BODY_BYTES:
                response = JSONResponse(
                    status_code=413,
                    content=response_payload(
                        success=False,
                        error=f"Request payload too large. Max allowed is {MAX_BODY_BYTES // (1024 * 1024)}MB.",
                    ),
                )
                response.headers["X-Request-ID"] = request_id
                return response
        except ValueError:
            logger.warning("Invalid Content-Length header for request_id=%s", request_id)

    started_at = time.perf_counter()
    response = await call_next(request)
    duration_ms = round((time.perf_counter() - started_at) * 1000, 2)
    response.headers["X-Request-ID"] = request_id
    logger.info(
        "request_id=%s method=%s path=%s status=%s duration_ms=%s",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )
    return response


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    logger.warning(
        "request_id=%s http_error status=%s detail=%s",
        getattr(request.state, "request_id", "-"),
        exc.status_code,
        exc.detail,
    )
    response = JSONResponse(
        status_code=exc.status_code,
        content=response_payload(success=False, error=str(exc.detail)),
    )
    request_id = getattr(request.state, "request_id", None)
    if request_id:
        response.headers["X-Request-ID"] = request_id
    return response


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    details = exc.errors()
    message = "Validation error."
    if details:
        message = str(details[0].get("msg", details[0]))
    logger.warning(
        "request_id=%s validation_error detail=%s",
        getattr(request.state, "request_id", "-"),
        message,
    )
    response = JSONResponse(
        status_code=422,
        content=response_payload(success=False, error=message),
    )
    request_id = getattr(request.state, "request_id", None)
    if request_id:
        response.headers["X-Request-ID"] = request_id
    return response


@app.exception_handler(RuntimeError)
async def runtime_exception_handler(request: Request, exc: RuntimeError) -> JSONResponse:
    logger.exception(
        "request_id=%s runtime_error detail=%s",
        getattr(request.state, "request_id", "-"),
        exc,
    )
    response = JSONResponse(
        status_code=500,
        content=response_payload(success=False, error=f"Unexpected server error: {exc}"),
    )
    request_id = getattr(request.state, "request_id", None)
    if request_id:
        response.headers["X-Request-ID"] = request_id
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception(
        "request_id=%s unhandled_error detail=%s",
        getattr(request.state, "request_id", "-"),
        exc,
    )
    response = JSONResponse(
        status_code=500,
        content=response_payload(success=False, error="Unexpected server error."),
    )
    request_id = getattr(request.state, "request_id", None)
    if request_id:
        response.headers["X-Request-ID"] = request_id
    return response


@app.get("/health")
async def health() -> dict[str, Any]:
    return response_payload(success=True, data={"status": "ok"})


@app.get("/", include_in_schema=False)
async def home() -> FileResponse:
    index_file = FRONTEND_DIR / "index.html"
    if not index_file.exists():
        raise HTTPException(status_code=404, detail="frontend/index.html was not found.")
    return FileResponse(index_file)


@app.get("/branding", include_in_schema=False)
async def branding_page() -> FileResponse:
    branding_file = FRONTEND_DIR / "branding.html"
    if not branding_file.exists():
        raise HTTPException(status_code=404, detail="frontend/branding.html was not found.")
    return FileResponse(branding_file)


@app.get("/styles.css", include_in_schema=False)
async def styles_file() -> FileResponse:
    css_file = FRONTEND_DIR / "styles.css"
    if not css_file.exists():
        raise HTTPException(status_code=404, detail="frontend/styles.css was not found.")
    return FileResponse(css_file, media_type="text/css")


@app.get("/app.js", include_in_schema=False)
async def js_file() -> FileResponse:
    js_path = FRONTEND_DIR / "app.js"
    if not js_path.exists():
        raise HTTPException(status_code=404, detail="frontend/app.js was not found.")
    return FileResponse(js_path, media_type="application/javascript")


@app.post("/api/generate-brand")
async def generate_brand(request_data: BrandRequest) -> dict[str, Any]:
    try:
        names = await ai_service.generate_brand_names(
            industry=request_data.industry,
            keywords=request_data.keywords,
            tone=request_data.tone,
            language=request_data.language,
        )
    except AIServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return response_payload(
        success=True,
        data={
            "names": names,
            "context": {
                "industry": request_data.industry,
                "tone": request_data.tone,
                "language": request_data.language,
            },
        },
    )


@app.post("/api/generate-content")
async def generate_content(request_data: ContentRequest) -> dict[str, Any]:
    try:
        content = await ai_service.generate_marketing_content(
            brand_description=request_data.brand_description,
            tone=request_data.tone,
            content_type=request_data.content_type,
            language=request_data.language,
        )
    except AIServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return response_payload(success=True, data={"content": content})


@app.post("/api/analyze-sentiment")
async def analyze_sentiment(request_data: SentimentRequest) -> dict[str, Any]:
    try:
        result = await ai_service.analyze_sentiment(
            text=request_data.text,
            brand_tone=request_data.brand_tone,
        )
    except AIServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return response_payload(success=True, data=result)


@app.post("/api/get-colors")
async def get_colors(request_data: ColorRequest) -> dict[str, Any]:
    try:
        result = await ai_service.get_color_palette(
            tone=request_data.tone,
            industry=request_data.industry,
        )
    except AIServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return response_payload(success=True, data=result)


@app.post("/api/chat")
async def chat(request_data: ChatRequest) -> dict[str, Any]:
    try:
        reply = await ai_service.chat_with_ai(request_data.message)
    except AIServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return response_payload(success=True, data={"reply": reply})


@app.post("/api/generate-logo")
async def generate_logo(request_data: LogoPromptRequest) -> dict[str, Any]:
    try:
        prompt = await ai_service.generate_logo_prompt(
            brand_name=request_data.brand_name,
            industry=request_data.industry,
            keywords=request_data.keywords,
        )
    except AIServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return response_payload(success=True, data={"logo_prompt": prompt})


@app.post("/api/generate-logo-image")
async def generate_logo_image(request_data: LogoImageRequest) -> dict[str, Any]:
    logo_prompt = request_data.logo_prompt
    if not logo_prompt:
        try:
            logo_prompt = await ai_service.generate_logo_prompt(
                brand_name=request_data.brand_name or "",
                industry=request_data.industry or "",
                keywords=request_data.keywords or "",
            )
        except AIServiceError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    try:
        result = await ai_service.generate_logo_image(logo_prompt)
    except AIServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return response_payload(
        success=True,
        data={
            "logo_prompt": logo_prompt,
            "filename": result["filename"],
            "url": result["url"],
        },
    )


@app.post("/api/transcribe-voice")
async def transcribe_voice(
    audio_file: UploadFile = File(...),
    language: str = Form("en-US"),
) -> dict[str, Any]:
    if not audio_file.filename:
        raise HTTPException(status_code=400, detail="Audio filename is required.")

    extension = Path(audio_file.filename).suffix.lower()
    if extension not in ALLOWED_AUDIO_EXTENSIONS:
        supported = ", ".join(sorted(ALLOWED_AUDIO_EXTENSIONS))
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported audio format. Use one of: {supported}.",
        )

    raw_audio = await audio_file.read()
    if len(raw_audio) == 0:
        raise HTTPException(status_code=400, detail="Uploaded audio file is empty.")
    if len(raw_audio) > MAX_AUDIO_BYTES:
        raise HTTPException(
            status_code=400,
            detail=f"Audio file is too large. Max allowed is {MAX_AUDIO_BYTES // (1024 * 1024)}MB.",
        )

    recognizer = sr.Recognizer()
    temp_file_path: Path | None = None

    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=extension) as temp_file:
            temp_file.write(raw_audio)
            temp_file_path = Path(temp_file.name)

        with sr.AudioFile(str(temp_file_path)) as source:
            audio_data = recognizer.record(source)

        transcript = recognizer.recognize_google(audio_data, language=language)
        transcript = sanitize_text(transcript, max_length=2000)
    except sr.UnknownValueError as exc:
        raise HTTPException(
            status_code=422,
            detail="Could not understand the audio. Try clearer speech or a cleaner recording.",
        ) from exc
    except sr.RequestError as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Speech recognition service unavailable: {exc}",
        ) from exc
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=500,
            detail=f"Voice transcription failed: {exc}",
        ) from exc
    finally:
        if temp_file_path and temp_file_path.exists():
            temp_file_path.unlink(missing_ok=True)

    return response_payload(success=True, data={"transcript": transcript})
