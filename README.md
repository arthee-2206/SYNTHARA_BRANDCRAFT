# BizForge

BizForge is a GenAI-powered branding suite for startups and small businesses. It provides one
web interface for brand name generation, logo prompt/image generation, marketing content,
sentiment + rewrite insights, color palette guidance, chatbot consulting, and voice query
transcription.

## Tech Stack

- Backend: Python 3.10+, FastAPI, Uvicorn, python-dotenv, httpx/requests, Pillow
- AI Providers:
  - Groq (`llama-3.3-70b-versatile`) for names/content/sentiment/colors/logo prompts
  - Hugging Face Inference Providers for chatbot guidance and logo image generation
  - Default chat model target: IBM Granite (`ibm-granite/granite-4.0-h-350m`)
  - Optional chat fallback model: `Qwen/Qwen2.5-7B-Instruct`
  - SpeechRecognition + Google STT for voice transcription
- Frontend: HTML, CSS, vanilla JavaScript (`fetch`)

## Project Structure

```text
backend/
  main.py
  ai_service.py
  validators.py
  requirements.txt
  .env.example
  static/generated_logos/
frontend/
  index.html
  branding.html
  styles.css
  app.js
```

## Setup

1. Create and activate a virtual environment.
2. Change into backend:

```bash
cd backend
```

3. Copy `.env.example` to `.env` and fill values.
4. Install dependencies:

```bash
pip install -r requirements.txt
```

5. Run API + frontend serving:

```bash
uvicorn main:app --reload
```

6. Open `http://127.0.0.1:8000`.

## Production Launch (Single Server)

From `backend/`:

```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --workers 2
```

## Run Tests

From `backend/`:

```bash
pip install -r requirements-dev.txt
cd ..
pytest -q
```

## .env Example

```env
HF_API_KEY=...
IBM_MODEL=ibm-granite/granite-4.0-h-350m
HF_PROVIDER=auto
HF_IMAGE_PROVIDER=hf-inference
HF_CHAT_FALLBACK_MODEL=Qwen/Qwen2.5-7B-Instruct
GROQ_API_KEY=...
GROQ_MODEL=llama-3.3-70b-versatile
SDXL_MODEL=stabilityai/stable-diffusion-xl-base-1.0
CORS_ORIGINS=*
MAX_AUDIO_MB=10
MAX_REQUEST_MB=12
AI_TIMEOUT_SECONDS=60
AI_CONNECT_TIMEOUT_SECONDS=12
AI_MAX_RETRIES=2
AI_RETRY_BACKOFF_SECONDS=0.5
AI_STUB_FALLBACK=false
LOG_LEVEL=INFO
```

## Manual Test Checklist

- Home page loads and `Get Started` opens branding workspace.
- Brand tab returns 10-20 names with reasons.
- Logo tab generates a prompt, then returns and displays an image URL.
- Content tab generates requested copy type.
- Design tab returns 3-5 HEX colors plus guidance.
- Sentiment tab returns sentiment/confidence/alignment and rewrite suggestion.
- Chat tab returns a Hugging Face provider response (IBM model first, fallback model if needed).
- Voice upload (wav/flac/aiff) transcribes and fills chat input.

## Troubleshooting

- `Missing ... API key`: verify `backend/.env` values and restart Uvicorn.
- `Model ... not supported by any provider`: set `HF_PROVIDER` and choose a supported model in `IBM_MODEL` or `HF_CHAT_FALLBACK_MODEL`.
- `422` errors: check required fields and allowed values (tone/content type/language).
- `Server disconnected without sending a response` for logo image: set `HF_IMAGE_PROVIDER=hf-inference` and keep `SDXL_MODEL` on a provider-supported model.
- `SDXL generation failed`: confirm `HF_API_KEY` permissions and `SDXL_MODEL` value.
- Voice errors: use supported formats (`.wav`, `.flac`, `.aif`, `.aiff`) and clear audio.
- For local demo mode without provider keys, set `AI_STUB_FALLBACK=true`.
