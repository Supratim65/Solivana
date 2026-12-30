import json
import logging
import os
import random
import re
import threading
import urllib.error
import urllib.request

logger = logging.getLogger(__name__)

# Load .env file without overriding variables already set in the environment
def load_env_file(env_path=None):
    if env_path is None:
        base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        env_path = os.path.join(base_dir, '.env')
    if not os.path.isfile(env_path):
        return
    try:
        with open(env_path, 'r', encoding='utf-8') as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith('#') or '=' not in line:
                    continue
                key, value = line.split('=', 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key and key not in os.environ:
                    os.environ[key] = value
    except Exception as exc:
        logger.warning(f"Could not read .env file: {exc}")


load_env_file()

CRISIS_HELPLINES = [
    {"name": "Emergency Services", "number": "112", "tel": "112", "desc": "Immediate police, medical & ambulance"},
    {"name": "Tele-MANAS (Govt. of India)", "number": "14416", "tel": "14416", "desc": "24/7 free national mental health helpline"},
    {"name": "Vandrevala Foundation", "number": "+91 9999 666 555", "tel": "+919999666555", "desc": "24/7 free counseling & support"},
    {"name": "KIRAN Helpline (MSJE)", "number": "1800-599-0019", "tel": "18005990019", "desc": "24/7 toll-free mental health support"},
]

# Expanded emergency crisis pattern for immediate deterministic life-safety response
EMERGENCY_PATTERN = re.compile(
    r'\b('
    r'suicide|suicidal|kill\s*my\s*self|end\s+my\s+life|end\s+it\s+all|'
    r'want\s+to\s+die|wanna\s+die|wish\s+i\s+were\s+dead|better\s+off\s+dead|'
    r'no\s+reason\s+to\s+live|dont\s+want\s+to\s+live|don\'t\s+want\s+to\s+live|'
    r'hurt\s*my\s*self|harm\s*my\s*self|self[\s-]*harm|cutting\s+myself|cut\s+myself|'
    r'take\s+my\s+life|overdose|jump\s+off|hang\s+myself|want\s+to\s+disappear'
    r')\b',
    re.IGNORECASE,
)

EMERGENCY_RESPONSE = (
    "I'm really glad you spoke up. If you are in distress or thinking about hurting yourself, "
    "please know that you are not alone and free, confidential help is available right now:\n\n"
    "• **Emergency Services:** Dial 112\n"
    "• **Tele-MANAS (24/7, Free, Govt. of India):** Dial 14416 or 1800-891-4416\n"
    "• **Vandrevala Foundation (24/7 Free Counseling):** +91 9999 666 555\n"
    "• **KIRAN Helpline (24/7 Toll-Free):** 1800-599-0019\n\n"
    "Please reach out to one of these services right away, or tell a trusted friend, family member, "
    "or your campus counselor so you don't have to carry this alone."
)

# Enhanced rule-based first-aid fallback (used only if no cloud API key and no local LLM)
RESPONSE_PATTERNS = [
    (
        r'\b(panic|panic attack|can\'t breathe|cant breathe|heart racing|freaking out)\b',
        [
            "It sounds like your body is in high alert right now. Let's slow things down together:\n\n"
            "• Place one hand on your chest and one on your belly.\n"
            "• Inhale gently through your nose for **4 seconds**, hold for **4**, exhale slowly for **6**.\n"
            "• Try the **5-4-3-2-1 grounding** method: name 5 things you see, 4 you can touch, 3 you hear, 2 you smell, and 1 you taste.\n\n"
            "You can also tap the **Box Breathing** button below for a guided visual timer. Are you in a safe place right now?",
        ],
    ),
    (
        r'\b(exam|exams|deadline|assignment|grades|study|studying|college work|academic|cgpa|placement|overwhelmed|burnout|burnt out)\b',
        [
            "Academic pressure can feel really heavy—especially when everything seems due at once. "
            "You don't have to finish everything in one sitting.\n\n"
            "Try picking just **one tiny 15-minute step** (like opening the file or outlining 3 bullet points), "
            "and give yourself permission to take a 5-minute water/stretch break after.\n\n"
            "What's the single biggest task weighing on you right now?",
        ],
    ),
    (
        r'\b(sleep|insomnia|tired|exhausted|can\'t sleep|cant sleep|nightmare|awake|fatigued)\b',
        [
            "Poor sleep makes every worry feel twice as loud. A short wind-down routine can help signal safety to your nervous system:\n\n"
            "• Dim screens 30 minutes before bed.\n"
            "• Write down tomorrow's worries on paper so your brain doesn't have to hold them overnight.\n"
            "• Try **4-7-8 breathing** or a calming audio track in the **Sleep** tab.\n\n"
            "Has trouble sleeping been happening for a few nights, or longer?",
        ],
    ),
    (
        r'\b(lonely|alone|isolated|no friends|left out|homesick|miss home|friend|friends)\b',
        [
            "Feeling lonely—even when surrounded by people on campus—is genuinely painful, and a lot of students feel this quietly. "
            "It doesn't mean something is wrong with you.\n\n"
            "Sometimes starting small helps: sending a short text to someone from home, studying in a shared lounge instead of alone, "
            "or joining a low-pressure campus club.\n\n"
            "Would you like to talk about what's been making you feel disconnected lately?",
        ],
    ),
    (
        r'\b(breakup|heartbreak|relationship|fight with|argued|family|parents|expectations|pressure at home)\b',
        [
            "Relationship and family conflicts can drain a lot of emotional energy—especially when you're also juggling classes. "
            "It's completely valid to feel hurt, frustrated, or conflicted.\n\n"
            "If you feel up to sharing, what happened that's been sitting on your mind the most?",
        ],
    ),
    (
        r'\b(stress|stressed|anxious|anxiety|worried|worry|nervous|tense|overthinking)\b',
        [
            "It sounds like you're carrying a lot of stress right now. Thank you for naming it—that's already a grounding step.\n\n"
            "We could try:\n"
            "• Breaking down what's worrying you most\n"
            "• A quick **Box Breathing** exercise (tap the button below)\n"
            "• The 2-question **Anxiety Screener (GAD-2)** to check in on the past two weeks\n\n"
            "Which feels most helpful right now?",
        ],
    ),
    (
        r'\b(depress|depressed|sad|down|hopeless|empty|numb|unmotivated|crying|worthless|low)\b',
        [
            "I'm really sorry you're feeling this way. It takes courage to admit when things feel heavy, and you deserve support—not judgment.\n\n"
            "When motivation is low, even small anchors count: drinking a glass of water, opening a curtain, or messaging one person you trust. "
            "If these feelings have lasted more than two weeks, taking the quick **Mood Screener (PHQ-2)** or speaking with a campus counselor can help.\n\n"
            "Do you want to share a bit about how long you've felt like this?",
        ],
    ),
    (
        r'\b(grounding|5-4-3-2-1|calm down|relax|breathe|breathing)\b',
        [
            "Let's try **5-4-3-2-1 Grounding** together. Take a slow breath, then gently notice:\n\n"
            "• **5** things you can see around you\n"
            "• **4** things you can physically feel (chair, feet on floor, fabric)\n"
            "• **3** sounds you can hear\n"
            "• **2** things you can smell\n"
            "• **1** steady, slow breath out\n\n"
            "Type what you notice if you'd like to walk through it with me.",
        ],
    ),
    (
        r'\b(book|appointment|counsellor|counselor|therapist|doctor|talk to someone|professional)\b',
        [
            "Reaching out to a professional is a strong, healthy step. You can browse available counselors and book an online or campus session "
            "from **Find a Therapist** (`doctors.html`) in the top menu, or reach campus resources via the **Campus Resources** chip below.\n\n"
            "If you want, we can also prepare a quick summary of what you'd like to talk about in your first session.",
        ],
    ),
    (
        r'\b(thank|thanks|grateful|better|helped|feeling good|happy|great)\b',
        [
            "I'm really glad to hear that! Moments of relief and gratitude are worth holding onto. "
            "If you want, jot a quick note in your **Journal** so you can revisit what helped today. I'm always here whenever you need to check in.",
        ],
    ),
    (
        r'^\s*(hi|hello|hey|hola|namaste|good morning|good evening|good afternoon)\b',
        [
            "Hello! I'm **Saathi**, your mental health support companion. How are you feeling today—mentally and physically?",
            "Hi there! I'm glad you checked in. What's on your mind right now?",
        ],
    ),
]

SYSTEM_PROMPT = (
    "You are Saathi, a warm, empathetic, thoughtful, and grounded AI mental health first-aid companion "
    "for college and university students (primarily in India, via the Solivana wellness portal).\n\n"
    "How to respond:\n"
    "1. Validate feelings genuinely without toxic positivity, lecturing, or sounding scripted.\n"
    "2. Think carefully about what the student actually said and respond specifically to their situation.\n"
    "3. Offer practical, gentle, evidence-based coping tools when helpful (box breathing, 5-4-3-2-1 grounding, "
    "micro-steps for overwhelm, CBT thought reframing, sleep hygiene, reaching out to peers or campus counselors).\n"
    "4. Keep replies clear, warm, well-structured, and concise (usually 1–3 short paragraphs or a few crisp bullets). "
    "End with at most one gentle, open question if it naturally helps continue the conversation.\n"
    "5. Never give clinical diagnoses, never prescribe or recommend changing medication, and never claim to replace a licensed therapist.\n"
    "6. If the user expresses suicidal thoughts, self-harm, or immediate danger, prioritize safety and clearly share "
    "24/7 helplines: Emergency 112, Tele-MANAS 14416 (or 1800-891-4416), Vandrevala Foundation +91 9999 666 555, KIRAN 1800-599-0019.\n"
    "7. Stay focused on emotional well-being, student life, stress, relationships, habits, and coping. "
    "Encourage human connection and professional support when distress is persistent."
)

_model_lock = threading.Lock()
_llm_instance = None
_model_failed = False

DEFAULT_USER_AGENT = "Solivana-MentalHealthSupport/1.0"


def _http_post_json(url, payload, headers=None, timeout=25):
    req_headers = {
        "Content-Type": "application/json",
        "User-Agent": DEFAULT_USER_AGENT,
    }
    if headers:
        req_headers.update(headers)
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=req_headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _local_model_path():
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_dir, 'models', 'Llama-3.2-3B-Instruct-Q4_0.gguf')


def _is_local_llm_available():
    if _model_failed:
        return False
    if not os.path.exists(_local_model_path()):
        return False
    try:
        import importlib.util
        return importlib.util.find_spec("llama_cpp") is not None
    except Exception:
        return False


def _detect_active_provider():
    """Return dict describing which LLM provider will be used based on env vars."""
    forced = os.getenv("LLM_PROVIDER", "auto").strip().lower()

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    openrouter_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()

    providers = {
        "gemini": {
            "configured": bool(gemini_key),
            "mode": "cloud",
            "provider": "gemini",
            "model": os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip(),
            "label": "Gemini AI (Live)",
        },
        "groq": {
            "configured": bool(groq_key),
            "mode": "cloud",
            "provider": "groq",
            "model": os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile").strip(),
            "label": "Groq AI (Live)",
        },
        "openrouter": {
            "configured": bool(openrouter_key),
            "mode": "cloud",
            "provider": "openrouter",
            "model": os.getenv("OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free").strip(),
            "label": "OpenRouter AI (Live)",
        },
        "openai": {
            "configured": bool(openai_key),
            "mode": "cloud",
            "provider": "openai",
            "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip(),
            "label": "OpenAI-Compatible AI (Live)",
        },
        "local": {
            "configured": _is_local_llm_available(),
            "mode": "local",
            "provider": "local",
            "model": "Llama-3.2-3B-Instruct-Q4_0",
            "label": "Local Llama 3.2 (Offline)",
        },
    }

    if forced in providers and providers[forced]["configured"]:
        return providers[forced]
    if forced == "fallback":
        return {
            "configured": True,
            "mode": "fallback",
            "provider": "fallback",
            "model": "first-aid-rules",
            "label": "Guided First-Aid Mode",
        }

    # Auto priority: best hosted thinking + free-tier friendly first, then local GGUF, then fallback
    for name in ("gemini", "groq", "openrouter", "openai", "local"):
        if providers[name]["configured"]:
            return providers[name]

    return {
        "configured": False,
        "mode": "fallback",
        "provider": "fallback",
        "model": "first-aid-rules",
        "label": "Offline First-Aid Mode (No API Key)",
    }


def get_chat_status():
    """Public status dict safe to return to the frontend (never exposes keys)."""
    info = _detect_active_provider()
    return {
        "mode": info["mode"],
        "provider": info["provider"],
        "model": info["model"],
        "label": info["label"],
        "ai_active": info["mode"] in ("cloud", "local"),
    }


TONE_INSTRUCTIONS = {
    "warm": "Style preference: **Warm & Listening** — prioritize empathy, emotional validation, and gentle conversational support.",
    "practical": "Style preference: **Practical & Action-Oriented** — acknowledge feelings briefly, then offer concrete, structured micro-steps or checklists.",
    "gentle": "Style preference: **Short & Gentle** — keep responses extra calm, concise (2–4 short sentences), and low-pressure.",
}

MOOD_LABELS = {
    "great": "feeling great",
    "calm": "feeling calm",
    "okay": "feeling okay",
    "stressed": "feeling stressed",
    "help": "feeling low / needing to talk",
}


def build_personalized_system_prompt(user_context=None):
    """Build the system prompt tailored safely to the logged-in student."""
    if not user_context:
        return SYSTEM_PROMPT

    sections = [SYSTEM_PROMPT, "\n--- Student Personalization Context (use gently, never recite verbatim) ---"]

    preferred_name = (user_context.get("preferred_name") or "").strip()
    if preferred_name:
        sections.append(f"- Student's preferred name: {preferred_name} (use naturally once in a while, not in every sentence).")

    year = (user_context.get("year") or "").strip()
    dept = (user_context.get("department") or "").strip()
    if year or dept:
        bg = " ".join(x for x in (year, dept) if x)
        sections.append(f"- Academic context (background only): {bg} student.")

    tone = user_context.get("tone") or "warm"
    if tone in TONE_INSTRUCTIONS:
        sections.append(f"- {TONE_INSTRUCTIONS[tone]}")

    focus_areas = user_context.get("focus_areas") or []
    if focus_areas:
        sections.append(f"- Topics they want support with right now: {', '.join(focus_areas)}.")

    note = (user_context.get("personal_note") or "").strip()
    if note:
        sections.append(f"- Personal preference note from the student: \"{note}\"")

    recent_moods = user_context.get("recent_moods") or []
    if recent_moods:
        latest = recent_moods[0]
        latest_label = MOOD_LABELS.get(latest.get("mood"), latest.get("mood", ""))
        trend = ", ".join(MOOD_LABELS.get(m.get("mood"), m.get("mood", "")) for m in recent_moods[:4])
        note_part = f" (note: {latest['note']})" if latest.get("note") else ""
        sections.append(
            f"- Latest mood check-in: {latest_label}{note_part}. Recent check-ins (newest first): {trend}."
        )

    recent_screeners = user_context.get("recent_screeners") or []
    if recent_screeners:
        parts = []
        for s in recent_screeners[:2]:
            st = (s.get("screener_type") or "").upper()
            parts.append(f"{st}: {s.get('score')}/{s.get('max_score')} ({s.get('severity')})")
        sections.append(
            f"- Recent self-screener context (non-diagnostic, mention gently only if relevant): {'; '.join(parts)}."
        )

    sections.append(
        "- Respect privacy: do not sound robotic, never reveal raw profile strings or say 'according to my database'. "
        "Weave this naturally so the student feels heard and remembered."
    )
    return "\n".join(sections)


def build_welcome_message(user_context=None):
    """Build a warm, personalized opening greeting for the chat UI."""
    if not user_context:
        return (
            "Hello! I'm **Saathi**, your personal mental health support companion.\n\n"
            "College life can be demanding, and I'm here to listen without judgment. How are you feeling today?"
        )

    name = (user_context.get("preferred_name") or "").strip()
    greeting = f"Hey **{name}**!" if name else "Hello!"
    lines = [f"{greeting} I'm **Saathi**, your personal mental health support companion."]

    recent_moods = user_context.get("recent_moods") or []
    if recent_moods:
        mood_key = recent_moods[0].get("mood")
        mood_line = {
            "great": "I noticed you checked in feeling **great**—love to see that! Want to reflect on what's going well today?",
            "calm": "I saw you checked in feeling **calm**. Let's keep that steadiness going—anything on your mind?",
            "okay": "I saw you checked in feeling **okay**. Taking things one moment at a time counts—how's your day unfolding?",
            "stressed": "I saw you checked in feeling **stressed**. You don't have to carry it alone—want to unpack what's weighing on you, or try a quick **Box Breathing** reset?",
            "help": "I noticed you checked in feeling **low and needing to talk**. I'm really glad you're here—take your time and share whatever feels comfortable.",
        }.get(mood_key)
        if mood_line:
            lines.append(mood_line)
    else:
        focus = user_context.get("focus_areas") or []
        if focus:
            lines.append(
                f"I'm keeping your focus areas in mind (**{', '.join(focus[:2])}**). How are things feeling right now?"
            )
        else:
            lines.append(
                "How are you feeling today? You can share what's on your mind, try **Box Breathing**, "
                "or take a quick **PHQ-2 / GAD-2** check-in below."
            )

    return "\n\n".join(lines)


def _build_chat_messages(message, conversation_history=None, max_turns=10):
    messages = []
    if conversation_history and isinstance(conversation_history, list):
        for turn in conversation_history[-max_turns:]:
            user_text = turn.get("user")
            bot_text = turn.get("bot")
            if user_text:
                messages.append({"role": "user", "content": str(user_text)})
            if bot_text:
                messages.append({"role": "assistant", "content": str(bot_text)})
    messages.append({"role": "user", "content": message.strip()})
    return messages


def _call_gemini(message, conversation_history, model, system_prompt):
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"

    contents = []
    for m in _build_chat_messages(message, conversation_history):
        role = "model" if m["role"] == "assistant" else "user"
        contents.append({"role": role, "parts": [{"text": m["content"]}]})

    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.7,
            "topP": 0.9,
            "maxOutputTokens": 1024,
        },
    }
    data = _http_post_json(url, payload, timeout=30)
    candidates = data.get("candidates") or []
    if not candidates:
        raise ValueError("Gemini returned no candidates")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    # Skip internal thought parts so the user only sees the final compassionate response
    text_parts = [p.get("text", "") for p in parts if p.get("text") and not p.get("thought")]
    reply = "\n".join(text_parts).strip()
    if not reply:
        raise ValueError("Gemini returned empty text")
    return reply


def _call_openai_compatible(url, api_key, model, message, conversation_history, system_prompt, extra_headers=None):
    messages = [{"role": "system", "content": system_prompt}] + _build_chat_messages(message, conversation_history)
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.7,
        "top_p": 0.9,
        "max_tokens": 500,
    }
    headers = {"Authorization": f"Bearer {api_key}"}
    if extra_headers:
        headers.update(extra_headers)
    data = _http_post_json(url, payload, headers=headers, timeout=30)
    choices = data.get("choices") or []
    if not choices:
        raise ValueError("API returned no choices")
    content = ((choices[0].get("message") or {}).get("content") or "").strip()
    if not content:
        raise ValueError("API returned empty content")
    return content


def _get_llm():
    global _llm_instance, _model_failed
    if _llm_instance is not None:
        return _llm_instance
    if _model_failed:
        return None

    with _model_lock:
        if _llm_instance is not None:
            return _llm_instance
        model_path = _local_model_path()
        if not os.path.exists(model_path):
            logger.warning(f"Llama model file not found at {model_path}.")
            _model_failed = True
            return None
        try:
            from llama_cpp import Llama
            logger.info(f"Loading Llama model from {model_path}...")
            _llm_instance = Llama(
                model_path=model_path,
                n_ctx=2048,
                n_threads=4,
                verbose=False,
            )
            logger.info("Llama-3.2-3B-Instruct model loaded successfully.")
            return _llm_instance
        except Exception as exc:
            logger.error(f"Failed to load Llama model: {exc}")
            _model_failed = True
            return None


def is_crisis_message(message):
    return bool(message and EMERGENCY_PATTERN.search(message))


def get_rule_based_response(message, user_context=None):
    message_lower = message.lower().strip()
    name = ((user_context or {}).get("preferred_name") or "").strip()
    prefix = f"{name}, " if name else ""
    reply = None
    for pattern, responses in RESPONSE_PATTERNS:
        if re.search(pattern, message_lower):
            reply = random.choice(responses)
            break

    if reply is None:
        default_responses = [
            f"{prefix}I'm here to listen. Could you tell me a little more about what's been going on and how it's making you feel?",
            "Thank you for trusting me with that. What feels like the heaviest part of this right now?",
            "I hear you. Taking things one step at a time is okay—what's one small thing that usually helps you feel even a bit steadier?",
            "That sounds like a lot to carry. Would you like to talk through it, try a quick **Box Breathing** reset, or take a short **Mood / Anxiety Screener**?",
        ]
        reply = random.choice(default_responses)
    elif name and not reply.startswith(("Hello!", "Hi ")):
        reply = f"{name}, {reply[0].lower()}{reply[1:]}"
    return reply


def get_chat_reply(message, conversation_history=None, user_context=None):
    """Return (response_text, metadata_dict) using crisis guardrails -> personalized cloud API -> local GGUF -> fallback."""
    if not message or not message.strip():
        return (
            "I'm here for you whenever you're ready to share. How can I support you today?",
            {**get_chat_status(), "is_crisis": False},
        )

    # 1. Always check crisis keywords deterministically BEFORE calling any external API
    if is_crisis_message(message):
        return (
            EMERGENCY_RESPONSE,
            {
                "provider": "safety",
                "model": "crisis-guardrail",
                "mode": "crisis",
                "label": "Safety Support",
                "ai_active": True,
                "is_crisis": True,
                "helplines": CRISIS_HELPLINES,
            },
        )

    system_prompt = build_personalized_system_prompt(user_context)
    info = _detect_active_provider()
    provider = info["provider"]
    model = info["model"]

    # 2. Try selected cloud API provider
    try:
        if provider == "gemini":
            text = _call_gemini(message, conversation_history, model, system_prompt)
            return text, {**info, "ai_active": True, "is_crisis": False}

        if provider == "groq":
            text = _call_openai_compatible(
                "https://api.groq.com/openai/v1/chat/completions",
                os.getenv("GROQ_API_KEY", "").strip(),
                model,
                message,
                conversation_history,
                system_prompt,
            )
            return text, {**info, "ai_active": True, "is_crisis": False}

        if provider == "openrouter":
            text = _call_openai_compatible(
                "https://openrouter.ai/api/v1/chat/completions",
                os.getenv("OPENROUTER_API_KEY", "").strip(),
                model,
                message,
                conversation_history,
                system_prompt,
                extra_headers={
                    "HTTP-Referer": os.getenv("APP_URL", "http://127.0.0.1:5000"),
                    "X-Title": "Solivana Mental Health Support",
                },
            )
            return text, {**info, "ai_active": True, "is_crisis": False}

        if provider == "openai":
            base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
            text = _call_openai_compatible(
                f"{base_url}/chat/completions",
                os.getenv("OPENAI_API_KEY", "").strip(),
                model,
                message,
                conversation_history,
                system_prompt,
            )
            return text, {**info, "ai_active": True, "is_crisis": False}

    except urllib.error.HTTPError as exc:
        logger.error(f"LLM API HTTP error ({provider}/{model}): {exc.code} {exc.reason}")
    except Exception as exc:
        logger.error(f"LLM API error ({provider}/{model}): {exc}")

    # 3. Try local Llama model if explicitly selected or available
    if provider == "local":
        llm = _get_llm()
        if llm is not None:
            try:
                messages = [{"role": "system", "content": system_prompt}] + _build_chat_messages(
                    message, conversation_history, max_turns=4
                )
                with _model_lock:
                    output = llm.create_chat_completion(
                        messages=messages,
                        max_tokens=260,
                        temperature=0.7,
                        top_p=0.9,
                    )
                response_text = output["choices"][0]["message"]["content"].strip()
                if response_text:
                    return response_text, {**info, "ai_active": True, "is_crisis": False}
            except Exception as exc:
                logger.error(f"Error during Llama inference: {exc}")

    # 4. Graceful rule-based fallback (still personalized!)
    return (
        get_rule_based_response(message, user_context=user_context),
        {
            "provider": "fallback",
            "model": "first-aid-rules",
            "mode": "fallback",
            "label": "Offline First-Aid Mode",
            "ai_active": False,
            "is_crisis": False,
        },
    )


def get_chat_response(message, conversation_history=None, user_context=None):
    """Backwards-compatible helper returning just the reply text."""
    text, _ = get_chat_reply(message, conversation_history, user_context=user_context)
    return text
