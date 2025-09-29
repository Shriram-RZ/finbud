# utils/ai_helpers.py
import os
import aiohttp
import base64
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from anyio import to_thread
from db import db, to_object_id
from datetime import datetime

# Try to use Cerebras official SDK if available
try:
    from cerebras.cloud.sdk import Cerebras  # type: ignore
except Exception:
    Cerebras = None  # type: ignore

# Environment variables to configure:
# CEREBRAS_API_URL, CEREBRAS_API_KEY
# WHISPER_API_URL, WHISPER_API_KEY
# TTS_API_URL, TTS_API_KEY
# CEREBRAS_AGENT_DESCRIPTION, CEREBRAS_AGENT_INSTRUCTION

CEREBRAS_API_URL = os.getenv("CEREBRAS_API_URL") or "https://api.cerebras.ai/v1/chat/completions"
CEREBRAS_API_KEY = os.getenv("CEREBRAS_API_KEY")
# Default model for SDK chat completions
CEREBRAS_MODEL = os.getenv("CEREBRAS_MODEL") or "llama-4-scout-17b-16e-instruct"

# Optional agent metadata/configuration
CEREBRAS_AGENT_DESCRIPTION = os.getenv("CEREBRAS_AGENT_DESCRIPTION") or "Specialized agent for advanced computational tasks, complex problem-solving, and generating Node.js code."
CEREBRAS_AGENT_INSTRUCTION = os.getenv("CEREBRAS_AGENT_INSTRUCTION")  # if not set, fallback to FinBud default below

WHISPER_API_URL = os.getenv("WHISPER_API_URL")  # if using hosted whisper
WHISPER_API_KEY = os.getenv("WHISPER_API_KEY")

TTS_API_URL = os.getenv("TTS_API_URL")
TTS_API_KEY = os.getenv("TTS_API_KEY")

async def transcribe_audio(upload_file):
    """
    If WHISPER_API_* env vars are set, send audio to that endpoint.
    Otherwise returns a mock transcription for dev.
    """
    if WHISPER_API_URL and WHISPER_API_KEY:
        # Example POST to a whisper-like service
        data = await upload_file.read()
        headers = {"Authorization": f"Bearer {WHISPER_API_KEY}"}
        async with aiohttp.ClientSession() as session:
            async with session.post(WHISPER_API_URL, data=data, headers=headers, timeout=60) as resp:
                if resp.status == 200:
                    j = await resp.json()
                    # adapt based on API response shape
                    return j.get("text", "")
                else:
                    return ""
    # fallback/mock
    return "mock transcription: user asked about food spending"

async def call_llm(user_id: str, text: str, context_expense_id: str = None):
    """
    Send user text + context to Cerebras/LLM endpoint and return readable text.
    If CEREBRAS env vars not set, returns a simple rule-based reply.
    """
    # Load user data to enrich prompt
    user_name = "User"
    oid = to_object_id(user_id)
    if oid:
        user = await db["users"].find_one({"_id": oid})
        if user:
            user_name = user.get("name", "User")

    # Build prompt
    prompt = f"You are FinBud, a friendly financial assistant. The user {user_name} asks: {text}\n"
    if context_expense_id:
        eoid = to_object_id(context_expense_id)
        if eoid:
            exp = await db["expenses"].find_one({"_id": eoid})
            if exp:
                prompt += f"Context expense: {exp.get('amount')} {exp.get('category')} on {exp.get('date')}\n"
    # Prefer Cerebras SDK if available and API key provided
    if CEREBRAS_API_KEY and Cerebras is not None:
        def _sdk_call() -> str:
            client = Cerebras(api_key=CEREBRAS_API_KEY)
            # Build chat messages; keep system concise
            messages = [
                {"role": "system", "content": (CEREBRAS_AGENT_INSTRUCTION or "You are FinBud, a helpful financial assistant.")},
                {"role": "user", "content": prompt},
            ]
            # First try streaming; if it fails, fall back to non-streaming
            try:
                stream = client.chat.completions.create(
                    messages=messages,
                    model=CEREBRAS_MODEL,
                    stream=True,
                    max_completion_tokens=300,
                    temperature=0.7,
                    top_p=1,
                )
                out = []
                for chunk in stream:
                    try:
                        out.append(chunk.choices[0].delta.content or "")
                    except Exception:
                        # Some SDK versions may return different shapes; ignore malformed chunks
                        continue
                text = "".join(out).strip()
                if text:
                    return text
            except Exception:
                pass
            # Non-streaming fallback
            resp = client.chat.completions.create(
                messages=messages,
                model=CEREBRAS_MODEL,
                stream=False,
                max_completion_tokens=300,
                temperature=0.7,
                top_p=1,
            )
            try:
                return (resp.choices[0].message.content or "").strip()
            except Exception:
                return ""
        try:
            return await to_thread.run_sync(_sdk_call)
        except Exception:
            # fall through to HTTP path below on SDK error
            pass

    # If Cerebras HTTP configured, call it
    if CEREBRAS_API_URL and CEREBRAS_API_KEY:
        def _http_call():
            url = CEREBRAS_API_URL
            headers = {"Authorization": f"Bearer {CEREBRAS_API_KEY}", "Content-Type": "application/json"}
            messages = [
                {"role": "system", "content": (CEREBRAS_AGENT_INSTRUCTION or "You are FinBud, a helpful financial assistant.")},
                {"role": "user", "content": prompt},
            ]
            # First attempt with OpenAI-compatible payload (max_tokens)
            payload = {"model": CEREBRAS_MODEL, "messages": messages, "max_tokens": 300, "temperature": 0.7}
            session = requests.Session()
            retry = Retry(
                total=3,
                backoff_factor=0.5,
                status_forcelist=[429, 500, 502, 503, 504],
                allowed_methods=["POST"],
                raise_on_status=False,
            )
            adapter = HTTPAdapter(max_retries=retry)
            session.mount("http://", adapter)
            session.mount("https://", adapter)
            # requests respects system/env proxies by default; keep that behavior
            r = session.post(url, headers=headers, json=payload, timeout=20)
            if r.status_code in (400, 422):
                # Some Cerebras deployments expect max_completion_tokens instead
                payload_retry = {"model": CEREBRAS_MODEL, "messages": messages, "max_completion_tokens": 300, "temperature": 0.7}
                r = session.post(url, headers=headers, json=payload_retry, timeout=20)
            # If still not OK, try to surface provider error content when present
            if not (200 <= r.status_code < 300):
                # Handle auth errors explicitly
                if r.status_code in (401, 403):
                    return (
                        "AI configuration error: Invalid or unauthorized API key. "
                        "Set a valid CEREBRAS_API_KEY in your environment and restart the server."
                    )
                try:
                    err = r.json()
                    # Try to extract message
                    msg = (
                        err.get("error", {}).get("message")
                        or err.get("message")
                        or err.get("detail")
                    )
                    if msg:
                        return f"AI provider error: {msg}"
                except Exception:
                    pass
                r.raise_for_status()
            j = r.json()
            # Prefer OpenAI-compatible shape
            try:
                return j["choices"][0]["message"]["content"].strip()
            except Exception:
                pass
            # Legacy/alternate shapes
            try:
                return j['choices'][0]['text']
            except Exception:
                return j.get('text') or j.get('result') or str(j)
        try:
            return await to_thread.run_sync(_http_call)
        except Exception:
            # Graceful fallback if LLM provider is unreachable (e.g., DNS/Network issues)
            lower = (text or "").lower()
            prefix = "" if user_name == "User" else f"{user_name}, "
            if "spend" in lower or "spent" in lower:
                return f"{prefix}I couldn't reach the AI service right now. Tip: review your top 3 categories and aim to trim 10% this week."
            if "goal" in lower or "save" in lower or "savings" in lower:
                return f"{prefix}The AI service is temporarily unavailable. Quick advice: set a weekly cap for Dining/Shopping and move leftover funds to savings."
            return f"{prefix}I'm having trouble reaching the AI service. For now, track today's spending and plan your next 3 purchases."
    # Fallback rule-based/simple reply
    if "spend" in text.lower() or "spent" in text.lower():
        return f"{user_name}, it looks like you spent recently. Check your dashboard for details."
    if "goal" in text.lower():
        return f"{user_name}, to meet your goal of saving, I recommend reducing dining by 10%."
    return f"{user_name}, I heard: {text}"

async def synthesize_speech(text: str):
    """
    If TTS service configured, call it and return a URL or path.
    Else, return the provided text (frontend can show / use web TTS).
    """
    if TTS_API_URL and TTS_API_KEY:
        payload = {"text": text}
        headers = {"Authorization": f"Bearer {TTS_API_KEY}", "Content-Type": "application/json"}
        async with aiohttp.ClientSession() as session:
            async with session.post(TTS_API_URL, json=payload, headers=headers, timeout=60) as resp:
                if resp.status == 200:
                    j = await resp.json()
                    return j.get("audio_url") or j.get("url")
                else:
                    return None
    # fallback: return text (frontend can call browser TTS)
    return None

async def generate_proactive_alert(expense_doc):
    """
    Simple heuristic:
    - fetch user's monthly_budget
    - compute sum of expenses for that month and category
    - if new expense causes total to exceed 80% of monthly budget -> return alert string
    """
    user_id = expense_doc.get("user_id")
    from datetime import datetime
    uoid = to_object_id(user_id)
    user = None
    if uoid:
        user = await db["users"].find_one({"_id": uoid})
    if not user:
        return None
    monthly_budget = float(user.get("monthly_budget") or 0.0)
    if monthly_budget <= 0:
        return None
    # compute month range
    d = expense_doc.get("date")
    if isinstance(d, str):
        d = datetime.fromisoformat(d)
    start = datetime(d.year, d.month, 1)
    import calendar
    last_day = calendar.monthrange(d.year, d.month)[1]
    end = datetime(d.year, d.month, last_day, 23, 59, 59)
    cursor = db["expenses"].find({
        "user_id": user_id,
        "date": {"$gte": start, "$lte": end}
    })
    total = 0.0
    async for e in cursor:
        total += float(e.get("amount", 0))
    # if total exceeds 80% budget, alert
    if total >= 0.8 * monthly_budget:
        return f"⚠️ Alert: Your total expenses this month are {int(total)} which is >= 80% of your monthly budget ({monthly_budget}). This new expense may affect your savings goal."
    # if single expense > 20% of monthly budget
    if float(expense_doc.get("amount", 0)) >= 0.2 * monthly_budget:
        return f"⚠️ This expense is large relative to your monthly budget and may impact your savings."
    return None

async def build_summary_text(user_id, start_iso, end_iso, total, cat_totals):
    """
    Optionally call LLM to produce a human-friendly summary. Use call_llm as helper.
    """
    summary = f"Between {start_iso} and {end_iso}, total expenses were {total}. Top categories: "
    tops = sorted(cat_totals.items(), key=lambda x: -x[1])[:3]
    summary += ", ".join([f"{k}: {v}" for k, v in tops])
    # Optionally call LLM for a nicer summary if desired
    # return await call_llm(user_id, f"Summarize: {summary}")
    return summary

# Helpers for AI suggestion
async def fetch_user(user_id: str):
    oid = to_object_id(user_id)
    if not oid:
        return None
    return await db["users"].find_one({"_id": oid})

async def fetch_expense(expense_id: str):
    oid = to_object_id(expense_id)
    if not oid:
        return None
    return await db["expenses"].find_one({"_id": oid})

async def build_ai_prompt(user: dict, expense: dict) -> str:
    name = user.get("name", "User") if user else "User"
    goal = user.get("goal_amount") if user else None
    monthly_budget = user.get("monthly_budget") if user else None
    amount = expense.get("amount") if expense else None
    category = expense.get("category") if expense else None
    date = expense.get("date") if expense else None
    base = f"User {name} logged an expense of ₹{amount} in {category} on {date}."
    extra = []
    if monthly_budget:
        extra.append(f"Monthly budget: ₹{monthly_budget}.")
    if goal:
        extra.append(f"Savings goal: ₹{goal} this month.")
    guidance = (
        "Generate a short, friendly suggestion. If this expense harms the goal, warn gently and propose 1-2 actionable steps to stay on track."
    )
    return f"{base} {' '.join(extra)} {guidance}"
