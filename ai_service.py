from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from typing import Any

import httpx
from dotenv import load_dotenv
from huggingface_hub import InferenceClient
from PIL import Image

load_dotenv()

logger = logging.getLogger("bizforge.ai")


class AIServiceError(RuntimeError):
    """Raised when an AI provider request fails or returns invalid output."""


@dataclass(frozen=True)
class BrandContext:
    industry: str
    tone: str
    language: str
    keywords: str = ""

    def prompt_block(self) -> str:
        return (
            f"Industry: {self.industry}\n"
            f"Tone: {self.tone}\n"
            f"Language: {self.language}\n"
            f"Keywords: {self.keywords or 'N/A'}"
        )


class AIService:
    RETRYABLE_STATUS_CODES = {408, 409, 425, 429, 500, 502, 503, 504}

    def __init__(self, output_dir: Path) -> None:
        self.groq_api_key = os.getenv("GROQ_API_KEY", "").strip()
        self.groq_model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip()
        self.hf_api_key = os.getenv("HF_API_KEY", "").strip()
        self.ibm_model = os.getenv("IBM_MODEL", "ibm-granite/granite-4.0-h-350m").strip()
        self.hf_provider = os.getenv("HF_PROVIDER", "auto").strip() or "auto"
        self.hf_image_provider = os.getenv("HF_IMAGE_PROVIDER", "hf-inference").strip() or "hf-inference"
        self.hf_chat_fallback_model = os.getenv(
            "HF_CHAT_FALLBACK_MODEL", "Qwen/Qwen2.5-7B-Instruct"
        ).strip()
        self.sdxl_model = os.getenv(
            "SDXL_MODEL", "stabilityai/stable-diffusion-xl-base-1.0"
        ).strip()
        self.request_timeout_seconds = float(os.getenv("AI_TIMEOUT_SECONDS", "60"))
        self.connect_timeout_seconds = float(os.getenv("AI_CONNECT_TIMEOUT_SECONDS", "12"))
        self.timeout = httpx.Timeout(
            self.request_timeout_seconds,
            connect=self.connect_timeout_seconds,
        )
        self.max_retries = max(0, int(os.getenv("AI_MAX_RETRIES", "2")))
        self.retry_backoff_seconds = max(
            0.05, float(os.getenv("AI_RETRY_BACKOFF_SECONDS", "0.5"))
        )
        self.stub_fallback_enabled = (
            os.getenv("AI_STUB_FALLBACK", "false").strip().lower() == "true"
        )
        self.hf_chat_client: InferenceClient | None = None
        self.hf_image_client: InferenceClient | None = None
        if self.hf_api_key:
            self.hf_chat_client = InferenceClient(
                provider=self.hf_provider,
                api_key=self.hf_api_key,
                timeout=self.request_timeout_seconds,
            )
            self.hf_image_client = InferenceClient(
                provider=self.hf_image_provider,
                api_key=self.hf_api_key,
                timeout=self.request_timeout_seconds,
            )
        self.output_dir = output_dir
        self.output_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _extract_json(text: str) -> Any:
        stripped = text.strip()
        if not stripped:
            raise AIServiceError("Model returned empty output.")

        try:
            return json.loads(stripped)
        except json.JSONDecodeError:
            pass

        fenced_match = re.search(r"```json\s*(.*?)```", stripped, re.DOTALL | re.IGNORECASE)
        if fenced_match:
            try:
                return json.loads(fenced_match.group(1).strip())
            except json.JSONDecodeError:
                pass

        for pattern in (r"\[(.*)\]", r"\{(.*)\}"):
            match = re.search(pattern, stripped, re.DOTALL)
            if not match:
                continue
            candidate = match.group(0).strip()
            try:
                return json.loads(candidate)
            except json.JSONDecodeError:
                continue

        raise AIServiceError("Could not parse JSON output from model response.")

    def _require_env(self, env_name: str, env_value: str) -> None:
        if not env_value:
            raise AIServiceError(
                f"Missing {env_name}. Add it to backend/.env before calling this endpoint."
            )

    def _get_hf_chat_client(self) -> InferenceClient:
        self._require_env("HF_API_KEY", self.hf_api_key)
        if self.hf_chat_client is None:
            self.hf_chat_client = InferenceClient(
                provider=self.hf_provider,
                api_key=self.hf_api_key,
                timeout=self.request_timeout_seconds,
            )
        return self.hf_chat_client

    def _get_hf_image_client(self) -> InferenceClient:
        self._require_env("HF_API_KEY", self.hf_api_key)
        if self.hf_image_client is None:
            self.hf_image_client = InferenceClient(
                provider=self.hf_image_provider,
                api_key=self.hf_api_key,
                timeout=self.request_timeout_seconds,
            )
        return self.hf_image_client

    async def _request_with_retries(
        self,
        *,
        url: str,
        headers: dict[str, str],
        payload: dict[str, Any],
    ) -> httpx.Response:
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            last_error: Exception | None = None

            for attempt in range(self.max_retries + 1):
                try:
                    response = await client.post(url, headers=headers, json=payload)
                except httpx.RequestError as exc:
                    last_error = exc
                    if attempt >= self.max_retries:
                        break
                    await asyncio.sleep(self.retry_backoff_seconds * (2**attempt))
                    continue

                if (
                    response.status_code in self.RETRYABLE_STATUS_CODES
                    and attempt < self.max_retries
                ):
                    await asyncio.sleep(self.retry_backoff_seconds * (2**attempt))
                    continue

                return response

            raise AIServiceError(
                f"Provider call failed after retries: {last_error or 'No response'}"
            )

    async def _call_groq(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.6,
        max_tokens: int = 900,
    ) -> str:
        self._require_env("GROQ_API_KEY", self.groq_api_key)
        payload = {
            "model": self.groq_model,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        headers = {
            "Authorization": f"Bearer {self.groq_api_key}",
            "Content-Type": "application/json",
        }

        response = await self._request_with_retries(
            url="https://api.groq.com/openai/v1/chat/completions",
            headers=headers,
            payload=payload,
        )
        if response.status_code >= 400:
            detail = response.text[:500]
            raise AIServiceError(f"Groq API error ({response.status_code}): {detail}")

        data = response.json()
        try:
            return data["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, TypeError) as exc:
            raise AIServiceError("Groq response format was unexpected.") from exc

    async def _call_hf_text(self, *, prompt: str, model_id: str) -> str:
        client = self._get_hf_chat_client()

        try:
            completion = await asyncio.to_thread(
                client.chat.completions.create,
                model=model_id,
                messages=[{"role": "user", "content": prompt}],
                max_tokens=280,
                temperature=0.5,
                stream=False,
            )
        except Exception as exc:  # noqa: BLE001
            raise AIServiceError(
                f"Hugging Face chat inference error for model '{model_id}': {exc}"
            ) from exc

        try:
            content = completion.choices[0].message.content
        except (AttributeError, IndexError, KeyError, TypeError) as exc:
            raise AIServiceError("Unexpected Hugging Face chat response format.") from exc

        if isinstance(content, str):
            text = content.strip()
        elif isinstance(content, list):
            chunks = []
            for item in content:
                if isinstance(item, dict):
                    value = item.get("text") or item.get("content")
                    if value:
                        chunks.append(str(value).strip())
                elif isinstance(item, str):
                    chunks.append(item.strip())
            text = "\n".join(chunk for chunk in chunks if chunk).strip()
        else:
            text = str(content).strip()

        if not text:
            raise AIServiceError("Hugging Face returned an empty chat response.")
        return text

    async def _call_hf_image(self, *, prompt: str) -> bytes:
        client = self._get_hf_image_client()

        try:
            image_obj = await asyncio.to_thread(
                client.text_to_image,
                prompt,
                model=self.sdxl_model,
                width=512,
                height=512,
                num_inference_steps=20,
            )
        except Exception as exc:  # noqa: BLE001
            raise AIServiceError(
                f"Hugging Face image inference error for model '{self.sdxl_model}': {exc}"
            ) from exc

        if isinstance(image_obj, Image.Image):
            buffer = BytesIO()
            image_obj.save(buffer, format="PNG")
            return buffer.getvalue()
        if isinstance(image_obj, (bytes, bytearray)):
            return bytes(image_obj)
        raise AIServiceError("Unexpected Hugging Face image response format.")

    def _stub_brand_names(self, context: BrandContext) -> list[dict[str, str]]:
        base = re.sub(r"[^a-zA-Z0-9]", "", context.industry.title()) or "Brand"
        names = [f"{base}{i}" for i in range(1, 13)]
        return [{"name": name, "reason": f"Fallback name for {context.industry}."} for name in names]

    async def generate_brand_names(
        self, industry: str, keywords: str, tone: str, language: str
    ) -> list[dict[str, str]]:
        context = BrandContext(
            industry=industry,
            tone=tone,
            language=language,
            keywords=keywords,
        )
        system_prompt = (
            "You are BizForge, a senior branding strategist. Return concise, market-ready "
            "results that startups can use immediately."
        )
        user_prompt = (
            "Generate 12 unique brand names.\n"
            f"{context.prompt_block()}\n"
            "Return ONLY JSON as an array of objects with fields: "
            '[{"name":"...", "reason":"..."}]. Keep each reason under 18 words.'
        )

        try:
            raw = await self._call_groq(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.8,
                max_tokens=1000,
            )
            parsed = self._extract_json(raw)
            if not isinstance(parsed, list):
                raise AIServiceError("Brand names response was not a list.")

            cleaned: list[dict[str, str]] = []
            for item in parsed:
                if isinstance(item, dict):
                    name = str(item.get("name", "")).strip()
                    reason = str(item.get("reason", "")).strip()
                    if name:
                        cleaned.append(
                            {"name": name, "reason": reason or "Brand-fit concept."}
                        )
                elif isinstance(item, str):
                    name = item.strip()
                    if name:
                        cleaned.append({"name": name, "reason": "Brand-fit concept."})

            if len(cleaned) < 10:
                raise AIServiceError("Model returned fewer than 10 valid brand names.")
            return cleaned[:20]
        except AIServiceError:
            if not self.stub_fallback_enabled:
                raise
            logger.warning("Using fallback brand names due to provider failure.")
            return self._stub_brand_names(context)

    async def generate_marketing_content(
        self, brand_description: str, tone: str, content_type: str, language: str
    ) -> str:
        context = BrandContext(
            industry="unspecified",
            tone=tone,
            language=language,
            keywords="",
        )
        system_prompt = (
            "You are BizForge, an expert brand copywriter. Output polished, concise marketing "
            "copy with clear structure."
        )
        user_prompt = (
            f"{context.prompt_block()}\n"
            f"Create {content_type} for this brand:\n{brand_description}\n"
            "Return plain text only. Keep it practical and conversion-focused."
        )

        try:
            return await self._call_groq(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.7,
                max_tokens=900,
            )
        except AIServiceError:
            if not self.stub_fallback_enabled:
                raise
            logger.warning("Using fallback content due to provider failure.")
            return (
                f"[Fallback {content_type}] {brand_description[:120]} "
                f"- crafted in a {tone} tone for {language}."
            )

    async def analyze_sentiment(self, text: str, brand_tone: str) -> dict[str, Any]:
        context = BrandContext(
            industry="unspecified",
            tone=brand_tone,
            language="English",
            keywords="",
        )
        system_prompt = (
            "You are BizForge sentiment analyst. Return strict JSON with sentiment, confidence, "
            "tone_alignment, insights, and rewrite."
        )
        user_prompt = (
            f"{context.prompt_block()}\n"
            f"Analyze sentiment for the following text:\n{text}\n"
            "Return ONLY JSON using this schema:\n"
            '{'
            '"sentiment":"pos|neu|neg",'
            '"confidence":0.0,'
            '"tone_alignment":"high|medium|low",'
            '"insights":["...", "..."],'
            '"rewrite":"optional improved rewrite aligned with tone"'
            "}"
        )

        try:
            raw = await self._call_groq(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.2,
                max_tokens=700,
            )
            parsed = self._extract_json(raw)
            if not isinstance(parsed, dict):
                raise AIServiceError("Sentiment analysis response was not an object.")

            sentiment = str(parsed.get("sentiment", "neu")).lower()
            if sentiment not in {"pos", "neu", "neg"}:
                sentiment = "neu"

            confidence_raw = parsed.get("confidence", 0.5)
            try:
                confidence = float(confidence_raw)
            except (TypeError, ValueError):
                confidence = 0.5
            confidence = min(max(confidence, 0.0), 1.0)

            insights = parsed.get("insights", [])
            if not isinstance(insights, list):
                insights = [str(insights)]

            return {
                "sentiment": sentiment,
                "confidence": round(confidence, 3),
                "tone_alignment": str(parsed.get("tone_alignment", "medium")).lower(),
                "insights": [str(item).strip() for item in insights if str(item).strip()],
                "rewrite": str(parsed.get("rewrite", "")).strip(),
            }
        except AIServiceError:
            if not self.stub_fallback_enabled:
                raise
            logger.warning("Using fallback sentiment result due to provider failure.")
            return {
                "sentiment": "neu",
                "confidence": 0.5,
                "tone_alignment": "medium",
                "insights": [
                    "Fallback result: provider unavailable.",
                    "Keep wording concise and aligned to your target tone.",
                ],
                "rewrite": "",
            }

    async def get_color_palette(self, tone: str, industry: str) -> dict[str, Any]:
        context = BrandContext(
            industry=industry,
            tone=tone,
            language="English",
            keywords="",
        )
        system_prompt = (
            "You are BizForge design strategist. Return practical brand palettes as strict JSON."
        )
        user_prompt = (
            f"{context.prompt_block()}\n"
            "Return ONLY JSON: "
            '{"colors":[{"hex":"#123456","name":"Name","usage":"..."}, ...],'
            '"guidance":"short guidance"} '
            "with 3 to 5 colors."
        )

        try:
            raw = await self._call_groq(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.4,
                max_tokens=650,
            )
            parsed = self._extract_json(raw)
            if isinstance(parsed, dict):
                colors = parsed.get("colors", [])
                guidance = str(parsed.get("guidance", "")).strip()
                normalized: list[dict[str, str]] = []
                if isinstance(colors, list):
                    for entry in colors:
                        if not isinstance(entry, dict):
                            continue
                        hex_color = str(entry.get("hex", "")).upper().strip()
                        if not re.match(r"^#[0-9A-F]{6}$", hex_color):
                            continue
                        normalized.append(
                            {
                                "hex": hex_color,
                                "name": str(entry.get("name", "")).strip() or "Accent",
                                "usage": str(entry.get("usage", "")).strip()
                                or "General branding",
                            }
                        )
                if 3 <= len(normalized) <= 5:
                    return {"colors": normalized, "guidance": guidance}
                raise AIServiceError("Color palette response was malformed.")
        except AIServiceError:
            if not self.stub_fallback_enabled:
                raise
            logger.warning("Using fallback palette due to provider failure.")

        fallback = [
            {"hex": "#0B132B", "name": "Midnight", "usage": "Primary text and authority"},
            {"hex": "#1C2541", "name": "Slate Navy", "usage": "Background sections"},
            {"hex": "#3A506B", "name": "Steel", "usage": "Secondary UI blocks"},
            {"hex": "#5BC0BE", "name": "Mint Teal", "usage": "Calls to action"},
            {"hex": "#F8F9FA", "name": "Cloud", "usage": "Canvas and whitespace"},
        ]
        return {
            "colors": fallback[:5],
            "guidance": "Use high-contrast primary colors and reserve accent shades for CTAs.",
        }

    async def chat_with_ai(self, message: str) -> str:
        prompt = (
            "You are BizForge's expert brand consultant. Give practical guidance in concise "
            "steps. Focus on startup branding decisions.\n\n"
            f"User message: {message}"
        )
        model_candidates: list[str] = []
        if self.ibm_model:
            model_candidates.append(self.ibm_model)
        if (
            self.hf_chat_fallback_model
            and self.hf_chat_fallback_model not in model_candidates
        ):
            model_candidates.append(self.hf_chat_fallback_model)

        errors: list[str] = []
        for model_id in model_candidates:
            try:
                response = await self._call_hf_text(prompt=prompt, model_id=model_id)
                if response:
                    return response
            except AIServiceError as exc:
                errors.append(f"{model_id}: {str(exc)[:260]}")

        if not self.stub_fallback_enabled:
            detail = " | ".join(errors) if errors else "No Hugging Face chat model available."
            raise AIServiceError(detail)

        logger.warning("Using fallback chat reply due to provider failure.")
        return (
            "Provider is unavailable. For now, clarify your target audience, value proposition, "
            "and tone, then iterate on one message per channel."
        )

    async def generate_logo_prompt(
        self, brand_name: str, industry: str, keywords: str
    ) -> str:
        context = BrandContext(
            industry=industry,
            tone="professional",
            language="English",
            keywords=keywords,
        )
        system_prompt = (
            "You are BizForge creative director. Create polished SDXL prompts for logo generation."
        )
        user_prompt = (
            f"{context.prompt_block()}\n"
            f"Brand name: {brand_name}\n"
            "Create one SDXL-ready logo prompt including style, color intent, shapes, "
            "composition, mood, and clean background notes. Return plain text only."
        )
        try:
            return await self._call_groq(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.65,
                max_tokens=420,
            )
        except AIServiceError:
            if not self.stub_fallback_enabled:
                raise
            logger.warning("Using fallback logo prompt due to provider failure.")
            return (
                f"Minimal vector logo for {brand_name}, {industry} brand, clean geometry, "
                f"balanced negative space, modern typography, {keywords}, flat background."
            )

    async def generate_logo_image(self, prompt: str) -> dict[str, str]:
        try:
            image_bytes = await self._call_hf_image(prompt=prompt)
            image = Image.open(BytesIO(image_bytes)).convert("RGB")
        except AIServiceError:
            if not self.stub_fallback_enabled:
                raise
            logger.warning("Using placeholder logo image due to provider failure.")
            image = Image.new("RGB", (1024, 1024), color=(248, 249, 250))
        except Exception as exc:  # noqa: BLE001
            if not self.stub_fallback_enabled:
                raise AIServiceError(f"Generated image bytes were invalid: {exc}") from exc
            logger.warning("Using placeholder logo image due to provider failure: %s", exc)
            image = Image.new("RGB", (1024, 1024), color=(248, 249, 250))

        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        filename = f"logo_{timestamp}_{uuid.uuid4().hex[:8]}.png"
        save_path = self.output_dir / filename
        image.save(save_path, format="PNG", optimize=True)
        return {"filename": filename, "url": f"/static/generated_logos/{filename}"}
