# BizForge Setup Guide

This file provides the quickest way to set up and run BizForge locally.

## 1) Prerequisites

- Python 3.10+
- `pip`
- Internet access for model provider APIs

## 2) Create Virtual Environment

From repository root:

```bash
cd backend
python -m venv .venv
```

Activate:

- PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

- CMD:

```cmd
.venv\Scripts\activate.bat
```

## 3) Install Dependencies

```bash
pip install -r requirements.txt
```

Optional (tests):

```bash
pip install -r requirements-dev.txt
```

## 4) Configure Environment

Create `.env` in `backend/` (copy from `.env.example`) and set values:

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

If you want local demo mode without live provider keys, set:

```env
AI_STUB_FALLBACK=true
```

## 5) Run in Development

From `backend/`:

```bash
uvicorn main:app --reload
```

Open:

- `http://127.0.0.1:8000`

## 6) Run Tests

From repository root:

```bash
python -m pytest -q
```

## 7) Production Launch (Single Server)

From `backend/`:

```bash
uvicorn main:app --host 0.0.0.0 --port 8000 --workers 2
```
