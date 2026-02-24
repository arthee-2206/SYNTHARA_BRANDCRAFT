from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

import backend.main as app_module
from backend.ai_service import AIServiceError


def _mock_async_return(value: Any):
    async def _inner(*args, **kwargs):  # noqa: ANN002, ANN003
        return value

    return _inner


def _mock_async_raise(error: Exception):
    async def _inner(*args, **kwargs):  # noqa: ANN002, ANN003
        raise error

    return _inner


def test_health_and_home_routes() -> None:
    client = TestClient(app_module.app)

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["success"] is True
    assert health.json()["data"]["status"] == "ok"
    assert "X-Request-ID" in health.headers

    index = client.get("/")
    assert index.status_code == 200
    assert "BizForge" in index.text

    branding = client.get("/branding")
    assert branding.status_code == 200
    assert "Branding Workspace" in branding.text


def test_generate_brand_success(monkeypatch) -> None:  # noqa: ANN001
    client = TestClient(app_module.app)
    mock_names = [
        {"name": f"Brand{i}", "reason": "Fit"} for i in range(1, 13)
    ]
    monkeypatch.setattr(
        app_module.ai_service,
        "generate_brand_names",
        _mock_async_return(mock_names),
    )

    response = client.post(
        "/api/generate-brand",
        json={
            "industry": "SaaS",
            "keywords": "speed, automation",
            "tone": "professional",
            "language": "English",
        },
    )
    body = response.json()
    assert response.status_code == 200
    assert body["success"] is True
    assert len(body["data"]["names"]) == 12


def test_generate_brand_validation_failure() -> None:
    client = TestClient(app_module.app)
    response = client.post(
        "/api/generate-brand",
        json={
            "industry": "SaaS",
            "keywords": "speed, automation",
            "tone": "not-a-tone",
            "language": "English",
        },
    )
    body = response.json()
    assert response.status_code == 422
    assert body["success"] is False
    assert body["error"]


def test_generate_content_and_provider_failure(monkeypatch) -> None:  # noqa: ANN001
    client = TestClient(app_module.app)

    monkeypatch.setattr(
        app_module.ai_service,
        "generate_marketing_content",
        _mock_async_return("Great copy output."),
    )
    ok = client.post(
        "/api/generate-content",
        json={
            "brand_description": "A fast no-code analytics platform for ecommerce stores.",
            "tone": "bold",
            "content_type": "ad copy",
            "language": "English",
        },
    )
    assert ok.status_code == 200
    assert ok.json()["data"]["content"] == "Great copy output."

    monkeypatch.setattr(
        app_module.ai_service,
        "generate_marketing_content",
        _mock_async_raise(AIServiceError("upstream unavailable")),
    )
    failed = client.post(
        "/api/generate-content",
        json={
            "brand_description": "A fast no-code analytics platform for ecommerce stores.",
            "tone": "bold",
            "content_type": "ad copy",
            "language": "English",
        },
    )
    assert failed.status_code == 502
    assert failed.json()["success"] is False


def test_other_core_endpoints(monkeypatch) -> None:  # noqa: ANN001
    client = TestClient(app_module.app)

    monkeypatch.setattr(
        app_module.ai_service,
        "get_color_palette",
        _mock_async_return(
            {
                "colors": [
                    {"hex": "#112233", "name": "Dark", "usage": "Text"},
                    {"hex": "#445566", "name": "Mid", "usage": "UI"},
                    {"hex": "#778899", "name": "Light", "usage": "Background"},
                ],
                "guidance": "Use high contrast.",
            }
        ),
    )
    colors = client.post("/api/get-colors", json={"tone": "friendly", "industry": "Retail"})
    assert colors.status_code == 200
    assert colors.json()["success"] is True

    monkeypatch.setattr(
        app_module.ai_service,
        "chat_with_ai",
        _mock_async_return("Start with a single audience profile."),
    )
    chat = client.post("/api/chat", json={"message": "How should I position my brand?"})
    assert chat.status_code == 200
    assert "audience profile" in chat.json()["data"]["reply"]

    monkeypatch.setattr(
        app_module.ai_service,
        "generate_logo_prompt",
        _mock_async_return("Minimal geometric logo prompt"),
    )
    logo_prompt = client.post(
        "/api/generate-logo",
        json={"brand_name": "Nova", "industry": "SaaS", "keywords": "speed, insight"},
    )
    assert logo_prompt.status_code == 200
    assert logo_prompt.json()["data"]["logo_prompt"]

    monkeypatch.setattr(
        app_module.ai_service,
        "generate_logo_image",
        _mock_async_return({"filename": "logo.png", "url": "/static/generated_logos/logo.png"}),
    )
    logo_image = client.post(
        "/api/generate-logo-image",
        json={"logo_prompt": "clean vector logo prompt"},
    )
    assert logo_image.status_code == 200
    assert logo_image.json()["data"]["filename"] == "logo.png"


def test_voice_validation_failures(monkeypatch) -> None:  # noqa: ANN001
    client = TestClient(app_module.app)

    invalid_ext = client.post(
        "/api/transcribe-voice",
        files={"audio_file": ("audio.mp3", b"123", "audio/mpeg")},
    )
    assert invalid_ext.status_code == 400
    assert invalid_ext.json()["success"] is False

    original_max_audio = app_module.MAX_AUDIO_BYTES
    monkeypatch.setattr(app_module, "MAX_AUDIO_BYTES", 4)
    too_large = client.post(
        "/api/transcribe-voice",
        files={"audio_file": ("voice.wav", b"12345", "audio/wav")},
    )
    assert too_large.status_code == 400
    assert "too large" in too_large.json()["error"].lower()
    monkeypatch.setattr(app_module, "MAX_AUDIO_BYTES", original_max_audio)


def test_voice_success_with_mocked_recognizer(monkeypatch) -> None:  # noqa: ANN001
    client = TestClient(app_module.app)

    class DummyAudioFile:
        def __init__(self, _path: str) -> None:
            self.path = _path

        def __enter__(self):  # noqa: ANN204
            return object()

        def __exit__(self, exc_type, exc, tb):  # noqa: ANN001, ANN201
            return False

    monkeypatch.setattr(app_module.sr, "AudioFile", DummyAudioFile)
    monkeypatch.setattr(app_module.sr.Recognizer, "record", lambda self, source: b"audio")
    monkeypatch.setattr(
        app_module.sr.Recognizer,
        "recognize_google",
        lambda self, audio, language="en-US": "hello from voice",
    )

    response = client.post(
        "/api/transcribe-voice",
        data={"language": "en-US"},
        files={"audio_file": ("voice.wav", b"valid-wave-bytes", "audio/wav")},
    )
    assert response.status_code == 200
    assert response.json()["data"]["transcript"] == "hello from voice"


def test_request_payload_limit(monkeypatch) -> None:  # noqa: ANN001
    client = TestClient(app_module.app)
    original_limit = app_module.MAX_BODY_BYTES
    monkeypatch.setattr(app_module, "MAX_BODY_BYTES", 40)
    response = client.post(
        "/api/chat",
        json={"message": "X" * 200},
    )
    assert response.status_code == 413
    assert response.json()["success"] is False
    monkeypatch.setattr(app_module, "MAX_BODY_BYTES", original_limit)
