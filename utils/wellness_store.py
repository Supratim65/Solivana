"""Per-user persistent personalization & wellness store backed by stdlib SQLite.

Stores (keyed by normalized user email):
- Personalization preferences (preferred name, tone, focus areas, privacy toggles, custom note)
- Mood check-ins (from Home page or chat)
- Completed PHQ-2 / GAD-2 screener results
- Persistent chat message history (so refreshes and server restarts don't erase context)
"""
from datetime import datetime, timezone
import json
import os
import sqlite3
import threading

DB_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "instance",
    "solivana_wellness.db",
)

VALID_TONES = ("warm", "practical", "gentle")
VALID_MOODS = ("great", "calm", "okay", "stressed", "help")
ALLOWED_FOCUS_AREAS = (
    "Exam & Academic Stress",
    "Anxiety & Overthinking",
    "Low Mood",
    "Sleep & Energy",
    "Loneliness & Relationships",
    "Burnout & Motivation",
    "Self-Confidence",
    "Healthy Habits",
)

_db_lock = threading.Lock()


def _utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _connect():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with _db_lock:
        conn = _connect()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS user_preferences (
                    user_email TEXT PRIMARY KEY,
                    preferred_name TEXT DEFAULT '',
                    tone TEXT DEFAULT 'warm',
                    focus_areas TEXT DEFAULT '[]',
                    personal_note TEXT DEFAULT '',
                    share_mood INTEGER DEFAULT 1,
                    share_screener INTEGER DEFAULT 1,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS mood_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_email TEXT NOT NULL,
                    mood TEXT NOT NULL,
                    note TEXT DEFAULT '',
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_mood_user_time
                    ON mood_logs (user_email, id DESC);

                CREATE TABLE IF NOT EXISTS screener_results (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_email TEXT NOT NULL,
                    screener_type TEXT NOT NULL,
                    score INTEGER NOT NULL,
                    max_score INTEGER NOT NULL,
                    severity TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_screener_user_time
                    ON screener_results (user_email, id DESC);

                CREATE TABLE IF NOT EXISTS chat_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_email TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    is_crisis INTEGER DEFAULT 0,
                    meta_json TEXT DEFAULT '{}',
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_chat_user_id
                    ON chat_messages (user_email, id DESC);
                """
            )
            conn.commit()
        finally:
            conn.close()


init_db()


def _norm_email(user_email):
    return (user_email or "").strip().lower()


def _default_first_name(user):
    if not user:
        return ""
    name = (user.get("name") or "").strip()
    return name.split()[0] if name else ""


def get_preferences(user_email, user=None):
    email = _norm_email(user_email)
    defaults = {
        "preferred_name": _default_first_name(user),
        "tone": "warm",
        "focus_areas": [],
        "personal_note": "",
        "share_mood": True,
        "share_screener": True,
        "updated_at": None,
    }
    if not email:
        return defaults

    with _db_lock:
        conn = _connect()
        try:
            row = conn.execute(
                "SELECT * FROM user_preferences WHERE user_email = ?",
                (email,),
            ).fetchone()
        finally:
            conn.close()

    if not row:
        return defaults

    try:
        focus = json.loads(row["focus_areas"] or "[]")
        if not isinstance(focus, list):
            focus = []
    except Exception:
        focus = []

    return {
        "preferred_name": row["preferred_name"] or _default_first_name(user),
        "tone": row["tone"] if row["tone"] in VALID_TONES else "warm",
        "focus_areas": [f for f in focus if isinstance(f, str)][:8],
        "personal_note": (row["personal_note"] or "")[:300],
        "share_mood": bool(row["share_mood"]),
        "share_screener": bool(row["share_screener"]),
        "updated_at": row["updated_at"],
    }


def save_preferences(user_email, payload):
    email = _norm_email(user_email)
    if not email:
        raise ValueError("Missing user email")

    preferred_name = str(payload.get("preferred_name") or "").strip()[:40]
    tone = str(payload.get("tone") or "warm").strip().lower()
    if tone not in VALID_TONES:
        tone = "warm"

    raw_focus = payload.get("focus_areas") or []
    if not isinstance(raw_focus, list):
        raw_focus = []
    cleaned_focus = []
    for item in raw_focus:
        s = str(item).strip()[:50]
        if s and s not in cleaned_focus:
            cleaned_focus.append(s)
    cleaned_focus = cleaned_focus[:8]

    personal_note = str(payload.get("personal_note") or "").strip()[:300]
    share_mood = 1 if payload.get("share_mood", True) else 0
    share_screener = 1 if payload.get("share_screener", True) else 0
    now = _utc_now()

    with _db_lock:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO user_preferences
                    (user_email, preferred_name, tone, focus_areas, personal_note, share_mood, share_screener, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_email) DO UPDATE SET
                    preferred_name = excluded.preferred_name,
                    tone = excluded.tone,
                    focus_areas = excluded.focus_areas,
                    personal_note = excluded.personal_note,
                    share_mood = excluded.share_mood,
                    share_screener = excluded.share_screener,
                    updated_at = excluded.updated_at
                """,
                (
                    email,
                    preferred_name,
                    tone,
                    json.dumps(cleaned_focus),
                    personal_note,
                    share_mood,
                    share_screener,
                    now,
                ),
            )
            conn.commit()
        finally:
            conn.close()

    return get_preferences(email)


def log_mood(user_email, mood, note=""):
    email = _norm_email(user_email)
    mood_key = (mood or "").strip().lower()
    if not email or mood_key not in VALID_MOODS:
        raise ValueError("Invalid mood")
    clean_note = str(note or "").strip()[:200]
    now = _utc_now()
    with _db_lock:
        conn = _connect()
        try:
            conn.execute(
                "INSERT INTO mood_logs (user_email, mood, note, created_at) VALUES (?, ?, ?, ?)",
                (email, mood_key, clean_note, now),
            )
            conn.commit()
        finally:
            conn.close()
    return {"mood": mood_key, "note": clean_note, "created_at": now}


def get_recent_moods(user_email, limit=5):
    email = _norm_email(user_email)
    if not email:
        return []
    with _db_lock:
        conn = _connect()
        try:
            rows = conn.execute(
                "SELECT mood, note, created_at FROM mood_logs WHERE user_email = ? ORDER BY id DESC LIMIT ?",
                (email, int(limit)),
            ).fetchall()
        finally:
            conn.close()
    return [dict(r) for r in rows]


def log_screener_result(user_email, screener_type, score, max_score, severity):
    email = _norm_email(user_email)
    if not email:
        return None
    now = _utc_now()
    with _db_lock:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO screener_results (user_email, screener_type, score, max_score, severity, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (email, str(screener_type).lower(), int(score), int(max_score), str(severity), now),
            )
            conn.commit()
        finally:
            conn.close()
    return {
        "screener_type": str(screener_type).lower(),
        "score": int(score),
        "max_score": int(max_score),
        "severity": str(severity),
        "created_at": now,
    }


def get_recent_screeners(user_email, limit=4):
    email = _norm_email(user_email)
    if not email:
        return []
    with _db_lock:
        conn = _connect()
        try:
            rows = conn.execute(
                """
                SELECT screener_type, score, max_score, severity, created_at
                FROM screener_results
                WHERE user_email = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (email, int(limit)),
            ).fetchall()
        finally:
            conn.close()
    return [dict(r) for r in rows]


def append_chat_message(user_email, role, content, is_crisis=False, meta=None):
    email = _norm_email(user_email)
    if not email or role not in ("user", "assistant"):
        return
    now = _utc_now()
    meta_json = json.dumps(meta or {})
    with _db_lock:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO chat_messages (user_email, role, content, is_crisis, meta_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (email, role, str(content), 1 if is_crisis else 0, meta_json, now),
            )
            # Keep only the latest 100 messages per user so the DB stays compact
            conn.execute(
                """
                DELETE FROM chat_messages
                WHERE user_email = ? AND id NOT IN (
                    SELECT id FROM chat_messages WHERE user_email = ? ORDER BY id DESC LIMIT 100
                )
                """,
                (email, email),
            )
            conn.commit()
        finally:
            conn.close()


def get_chat_messages(user_email, limit=40):
    email = _norm_email(user_email)
    if not email:
        return []
    with _db_lock:
        conn = _connect()
        try:
            rows = conn.execute(
                """
                SELECT role, content, is_crisis, meta_json, created_at
                FROM (
                    SELECT id, role, content, is_crisis, meta_json, created_at
                    FROM chat_messages
                    WHERE user_email = ?
                    ORDER BY id DESC
                    LIMIT ?
                )
                ORDER BY id ASC
                """,
                (email, int(limit)),
            ).fetchall()
        finally:
            conn.close()
    result = []
    for r in rows:
        try:
            meta = json.loads(r["meta_json"] or "{}")
        except Exception:
            meta = {}
        result.append(
            {
                "role": r["role"],
                "content": r["content"],
                "is_crisis": bool(r["is_crisis"]),
                "meta": meta,
                "created_at": r["created_at"],
            }
        )
    return result


def get_conversation_turns(user_email, limit_turns=10):
    """Return [{'user': ..., 'bot': ...}] pairs formatted for LLM context."""
    msgs = get_chat_messages(user_email, limit=limit_turns * 2 + 4)
    turns = []
    pending_user = None
    for m in msgs:
        if m["role"] == "user":
            pending_user = m["content"]
        elif m["role"] == "assistant" and pending_user is not None:
            turns.append({"user": pending_user, "bot": m["content"]})
            pending_user = None
    return turns[-limit_turns:]


def clear_chat_messages(user_email):
    email = _norm_email(user_email)
    if not email:
        return
    with _db_lock:
        conn = _connect()
        try:
            conn.execute("DELETE FROM chat_messages WHERE user_email = ?", (email,))
            conn.commit()
        finally:
            conn.close()


def clear_all_user_data(user_email):
    email = _norm_email(user_email)
    if not email:
        return
    with _db_lock:
        conn = _connect()
        try:
            conn.execute("DELETE FROM user_preferences WHERE user_email = ?", (email,))
            conn.execute("DELETE FROM mood_logs WHERE user_email = ?", (email,))
            conn.execute("DELETE FROM screener_results WHERE user_email = ?", (email,))
            conn.execute("DELETE FROM chat_messages WHERE user_email = ?", (email,))
            conn.commit()
        finally:
            conn.close()


def build_user_context(user):
    """Assemble safe personalization context respecting user privacy toggles."""
    if not user or not user.get("email"):
        return {}

    email = user["email"]
    prefs = get_preferences(email, user=user)
    ctx = {
        "preferred_name": prefs["preferred_name"] or _default_first_name(user),
        "department": (user.get("department") or "").strip(),
        "year": (user.get("year") or "").strip(),
        "tone": prefs["tone"],
        "focus_areas": prefs["focus_areas"],
        "personal_note": prefs["personal_note"],
        "share_mood": prefs["share_mood"],
        "share_screener": prefs["share_screener"],
        "recent_moods": get_recent_moods(email, limit=5) if prefs["share_mood"] else [],
        "recent_screeners": get_recent_screeners(email, limit=2) if prefs["share_screener"] else [],
    }
    return ctx
