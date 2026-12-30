# Solivana & Saathi — Mental Health Support Web App

A Flask-based student mental health support portal featuring **Saathi**, a personalized AI first-aid companion powered by a hosted LLM API (with deterministic crisis guardrails and an offline first-aid fallback).

## Features

- **Personalized AI Chatbot (Saathi):** Uses a hosted LLM API (`GEMINI_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, or `OPENAI_API_KEY`)—no heavy local GPU or `llama-cpp-python` required for hosting.
- **Per-User Memory & Privacy Controls:** SQLite-backed preferences (`preferred_name`, support style, focus areas, custom note), mood check-in sync, PHQ-2/GAD-2 history, and persistent chat reload with toggleable sharing and a **Clear all memory** control.
- **Deterministic Crisis Safety:** Self-harm/crisis messages are intercepted on the server **before** any external API call and immediately show clickable 24/7 helplines (`112`, `14416`, `+91 9999 666 555`, `1800-599-0019`).
- **Validated Quick Screeners:** Real multi-step **PHQ-2** and **GAD-2** scoring (0–6) with non-diagnostic feedback.
- **Guided Wellness Tools:** Interactive 4-4-4-4 Box Breathing timer, 5-4-3-2-1 Grounding, Mood Check-In, Sleep/Meditation guides, Journaling, and Therapist Directory.

## Run Locally

1. Clone the repo and enter the folder:
   ```powershell
   git clone https://github.com/Supratim65/Solivana.git
   cd Solivana
   ```
2. Install lightweight dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
3. Copy `.env.example` to `.env` and add **one** API key:
   - **Google Gemini (free tier):** https://aistudio.google.com/ → set `GEMINI_API_KEY` (default model: `gemini-3.5-flash-lite`)
   - **Groq (free tier, fast):** https://console.groq.com/ → set `GROQ_API_KEY` (default model: `llama-3.3-70b-versatile`)
   - **OpenRouter:** https://openrouter.ai/ → set `OPENROUTER_API_KEY`
   - **OpenAI-compatible:** set `OPENAI_API_KEY` (and optional `OPENAI_BASE_URL` / `OPENAI_MODEL`)
4. Start the app:
   ```powershell
   python app.py
   ```
5. Open http://127.0.0.1:5000 (chatbot at http://127.0.0.1:5000/chatbot.html).

*(Optional: to run an offline local GGUF model instead, install `pip install -r requirements-local.txt` and place your `.gguf` file in `models/`.)*

## Deploy as a Normal Web App (e.g., Render / Railway)

Because the app uses an API key instead of a ~2 GB local model, it runs cleanly on standard small/free cloud plans (`requirements.txt` + `Procfile` are already included).

### Render Setup (5 minutes)
1. Go to https://render.com → **New +** → **Web Service**.
2. Connect GitHub repository **`Supratim65/Solivana`**.
3. Use these settings:
   - **Runtime:** Python 3
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `gunicorn app:app --workers 1 --threads 8 --timeout 60`
4. Add **Environment Variables** in Render:
   - `SECRET_KEY` — any long random string
   - `SESSION_COOKIE_SECURE` — `true`
   - `GEMINI_API_KEY` — your Gemini API key *(or `GROQ_API_KEY` / `OPENROUTER_API_KEY` / `OPENAI_API_KEY`)*
   - `GEMINI_MODEL` — `gemini-3.5-flash-lite` *(if using Gemini)*
5. Click **Create Web Service**. Once live, open `/health` to confirm `{"status": "ok"}` and `ai_active: true`.

> **Note on cloud storage:** Free-tier hosts often reset local disk files on redeploy. For long-term production accounts and chat history, migrate `instance/users.json` and `instance/solivana_wellness.db` to a managed PostgreSQL database.

## Project Structure

- `app.py` — Flask routes, auth, personalization/mood/screener APIs, and chat endpoint
- `utils/chatbot_helpers.py` — Multi-provider LLM API client, personalized prompts, crisis guardrails, and rule-based fallback
- `utils/wellness_store.py` — Per-user SQLite store for preferences, moods, screeners, and chat history
- `utils/assessment_tools.py` — Real PHQ-2 & GAD-2 multi-step scoring
- `utils/user_db.py` & `utils/captcha.py` — Student authentication and SVG captcha
- `templates/` & `static/` — Web UI views, styles, scripts, and interactive breathing/chat widgets
- `requirements.txt` / `Procfile` — Lightweight cloud deployment config
- `requirements-local.txt` — Optional offline `llama-cpp-python` dependencies

## Safety & Privacy

This is an educational mental health first-aid tool, not a substitute for professional clinical care. When using a hosted LLM API, avoid typing personally identifiable details in chat. In an emergency, always contact **112** or **Tele-MANAS (14416)**.
