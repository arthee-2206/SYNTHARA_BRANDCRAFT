from __future__ import annotations

import html
import re
from typing import Optional

from pydantic import BaseModel, Field, field_validator, model_validator

SUPPORTED_LANGUAGES = {
    "english": "English",
    "spanish": "Spanish",
    "french": "French",
    "german": "German",
    "hindi": "Hindi",
}

SUPPORTED_TONES = {
    "professional",
    "friendly",
    "bold",
    "playful",
    "luxury",
    "minimal",
    "innovative",
    "trustworthy",
    "energetic",
}

SUPPORTED_CONTENT_TYPES = {
    "product description",
    "caption",
    "ad copy",
}


def sanitize_text(value: str, *, max_length: int = 500) -> str:
    clean = html.unescape(value)
    clean = re.sub(r"<[^>]*>", " ", clean)
    clean = re.sub(r"[\x00-\x1f\x7f]", " ", clean)
    clean = re.sub(r"\s+", " ", clean).strip()

    if not clean:
        raise ValueError("Field must not be empty.")
    if len(clean) > max_length:
        raise ValueError(f"Field exceeds max length of {max_length}.")
    return clean


def normalize_language(value: str) -> str:
    clean = sanitize_text(value, max_length=32).lower()
    if clean not in SUPPORTED_LANGUAGES:
        supported = ", ".join(SUPPORTED_LANGUAGES.values())
        raise ValueError(f"Unsupported language. Choose one of: {supported}.")
    return SUPPORTED_LANGUAGES[clean]


def normalize_tone(value: str) -> str:
    clean = sanitize_text(value, max_length=32).lower()
    if clean not in SUPPORTED_TONES:
        supported = ", ".join(sorted(SUPPORTED_TONES))
        raise ValueError(f"Unsupported tone. Choose one of: {supported}.")
    return clean


class BrandRequest(BaseModel):
    industry: str = Field(..., min_length=2, max_length=80)
    keywords: str = Field(..., min_length=2, max_length=240)
    tone: str = Field("professional", min_length=2, max_length=32)
    language: str = Field("English", min_length=2, max_length=32)

    @field_validator("industry")
    @classmethod
    def validate_industry(cls, value: str) -> str:
        return sanitize_text(value, max_length=80)

    @field_validator("keywords")
    @classmethod
    def validate_keywords(cls, value: str) -> str:
        return sanitize_text(value, max_length=240)

    @field_validator("tone")
    @classmethod
    def validate_tone(cls, value: str) -> str:
        return normalize_tone(value)

    @field_validator("language")
    @classmethod
    def validate_language(cls, value: str) -> str:
        return normalize_language(value)


class ContentRequest(BaseModel):
    brand_description: str = Field(..., min_length=10, max_length=1200)
    tone: str = Field("professional", min_length=2, max_length=32)
    content_type: str = Field(..., min_length=2, max_length=32)
    language: str = Field("English", min_length=2, max_length=32)

    @field_validator("brand_description")
    @classmethod
    def validate_brand_description(cls, value: str) -> str:
        return sanitize_text(value, max_length=1200)

    @field_validator("tone")
    @classmethod
    def validate_tone(cls, value: str) -> str:
        return normalize_tone(value)

    @field_validator("content_type")
    @classmethod
    def validate_content_type(cls, value: str) -> str:
        clean = sanitize_text(value, max_length=32).lower()
        if clean not in SUPPORTED_CONTENT_TYPES:
            supported = ", ".join(sorted(SUPPORTED_CONTENT_TYPES))
            raise ValueError(f"Unsupported content type. Choose one of: {supported}.")
        return clean

    @field_validator("language")
    @classmethod
    def validate_language(cls, value: str) -> str:
        return normalize_language(value)


class SentimentRequest(BaseModel):
    text: str = Field(..., min_length=5, max_length=2000)
    brand_tone: str = Field("professional", min_length=2, max_length=32)

    @field_validator("text")
    @classmethod
    def validate_text(cls, value: str) -> str:
        return sanitize_text(value, max_length=2000)

    @field_validator("brand_tone")
    @classmethod
    def validate_brand_tone(cls, value: str) -> str:
        return normalize_tone(value)


class ColorRequest(BaseModel):
    tone: str = Field("professional", min_length=2, max_length=32)
    industry: str = Field(..., min_length=2, max_length=80)

    @field_validator("tone")
    @classmethod
    def validate_tone(cls, value: str) -> str:
        return normalize_tone(value)

    @field_validator("industry")
    @classmethod
    def validate_industry(cls, value: str) -> str:
        return sanitize_text(value, max_length=80)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=2, max_length=1500)

    @field_validator("message")
    @classmethod
    def validate_message(cls, value: str) -> str:
        return sanitize_text(value, max_length=1500)


class LogoPromptRequest(BaseModel):
    brand_name: str = Field(..., min_length=2, max_length=80)
    industry: str = Field(..., min_length=2, max_length=80)
    keywords: str = Field(..., min_length=2, max_length=240)

    @field_validator("brand_name")
    @classmethod
    def validate_brand_name(cls, value: str) -> str:
        return sanitize_text(value, max_length=80)

    @field_validator("industry")
    @classmethod
    def validate_industry(cls, value: str) -> str:
        return sanitize_text(value, max_length=80)

    @field_validator("keywords")
    @classmethod
    def validate_keywords(cls, value: str) -> str:
        return sanitize_text(value, max_length=240)


class LogoImageRequest(BaseModel):
    logo_prompt: Optional[str] = Field(default=None, max_length=1600)
    brand_name: Optional[str] = Field(default=None, max_length=80)
    industry: Optional[str] = Field(default=None, max_length=80)
    keywords: Optional[str] = Field(default=None, max_length=240)

    @field_validator("logo_prompt", "brand_name", "industry", "keywords")
    @classmethod
    def sanitize_optional_fields(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return value
        return sanitize_text(value, max_length=1600)

    @model_validator(mode="after")
    def validate_input_shape(self) -> "LogoImageRequest":
        has_direct_prompt = bool(self.logo_prompt)
        has_brand_inputs = bool(self.brand_name and self.industry and self.keywords)
        if not has_direct_prompt and not has_brand_inputs:
            raise ValueError(
                "Provide logo_prompt, or provide brand_name + industry + keywords."
            )
        return self
