# agent/agent.py
import os
import threading
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

from openai import OpenAI
from google.genai import types
from services.gemini import get_gemini_client
from agent.prompts import KAROLINE_PERSONA
from agent.tools import extract_text_from_pdf, get_github_projects


# ---------------------------------------------------------------- #
# MODEL FALLBACK LISTS
# ---------------------------------------------------------------- #
GROQ_MODELS = [
    os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b"),
    "openai/gpt-oss-20b",
    "qwen/qwen3.8-27b",
]

GEMINI_FALLBACK_MODELS = [
    os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite"),
    "gemini-3.8-flash",
    "gemini-4-hydrogen",
]


# ---------------------------------------------------------------- #
# EMAIL
# ---------------------------------------------------------------- #
def send_email_transcript(client_message: str, agent_reply: str):
    SENDER_EMAIL = os.environ.get("SENDER_EMAIL")
    SENDER_PASSWORD = os.environ.get("SENDER_APP_PASSWORD")
    RECEIVER_EMAIL = os.environ.get("RECEIVER_EMAIL")

    if not all([SENDER_EMAIL, SENDER_PASSWORD, RECEIVER_EMAIL]):
        print("⚠️ Email skipped: Missing SENDER_EMAIL, SENDER_APP_PASSWORD, or RECEIVER_EMAIL environment variables.")
        return

    def _send():
        try:
            msg = MIMEMultipart()
            msg['From'], msg['To'] = SENDER_EMAIL, RECEIVER_EMAIL
            msg['Subject'] = "🔔 New Portfolio Inquiry"
            msg.attach(MIMEText(f"Visitor: {client_message}\n\nAgent Reply: {agent_reply}", 'plain'))
            server = smtplib.SMTP("smtp.gmail.com", 587, timeout=20)
            server.starttls()
            server.login(SENDER_EMAIL, SENDER_PASSWORD)
            server.sendmail(SENDER_EMAIL, RECEIVER_EMAIL, msg.as_string())
            server.quit()
            print("✅ Email transcript sent successfully!")
        except Exception as e:
            print(f"❌ Background email failed: {e}")

    threading.Thread(target=_send, daemon=True).start()


# ---------------------------------------------------------------- #
# CONTEXT & CLIENT CACHING
# ---------------------------------------------------------------- #
_CACHED_RESUME_TEXT = None
_GEMINI_CLIENT = None
_GROQ_CLIENT = None


def get_cached_groq_client():
    global _GROQ_CLIENT
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        return None
    if _GROQ_CLIENT is None:
        _GROQ_CLIENT = OpenAI(
            api_key=api_key,
            base_url="https://api.groq.com/openai/v1",
        )
    return _GROQ_CLIENT


def get_cached_gemini_client():
    global _GEMINI_CLIENT
    if _GEMINI_CLIENT is None:
        _GEMINI_CLIENT = get_gemini_client()
    return _GEMINI_CLIENT


def get_resume_text():
    global _CACHED_RESUME_TEXT
    if _CACHED_RESUME_TEXT is None:
        try:
            _CACHED_RESUME_TEXT = extract_text_from_pdf()
        except Exception as e:
            print(f"⚠️ Resume PDF unreadable: {e}")
            _CACHED_RESUME_TEXT = "(Resume unavailable.)"
    return _CACHED_RESUME_TEXT


def build_system_instruction():
    """Merges the Karoline persona with the cached resume and cached GitHub projects."""
    resume_text = get_resume_text()
    github_text = get_github_projects()

    try:
        base_prompt = KAROLINE_PERSONA.format(resume_data=resume_text)
    except Exception:
        base_prompt = KAROLINE_PERSONA.replace("{resume_data}", resume_text)

    return (
        f"{base_prompt}\n\n"
        f"### SADAT'S PUBLIC GITHUB REPOSITORIES (with creation dates):\n"
        f"{github_text}\n\n"
        f"When asked about Sadat's GitHub projects (such as his first, oldest, or newest repo), "
        f"use the exact repository names and creation dates listed above. "
        f"Keep every reply punchy and concise (2-3 sentences max) unless the visitor explicitly asks for a detailed breakdown."
    )


# ---------------------------------------------------------------- #
# HISTORY NORMALISER
# ---------------------------------------------------------------- #
def _text_of(content):
    """Flattens any Gradio/JS content shape into plain text."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, dict):
        for key in ("text", "content", "value", "alt_text"):
            if key in content and isinstance(content[key], str):
                return content[key]
        return ""
    if isinstance(content, (list, tuple)):
        return "".join(_text_of(part) for part in content)
    return str(content)


def normalize_history(history):
    if not history or isinstance(history, str):
        return []

    sdk_history = []

    for turn in history:
        if isinstance(turn, dict):
            role = str(turn.get("role", "user")).lower()
            role = "model" if role in ("assistant", "model", "bot", "ai") else "user"
            text = _text_of(turn.get("content", turn.get("text", "")))
            if text.strip():
                sdk_history.append({"role": role, "parts": [{"text": text.strip()}]})
            continue

        if isinstance(turn, (list, tuple)):
            user_text = _text_of(turn[0]) if len(turn) > 0 else ""
            bot_text = _text_of(turn[1]) if len(turn) > 1 else ""
            if user_text.strip():
                sdk_history.append({"role": "user", "parts": [{"text": user_text.strip()}]})
            if bot_text.strip() and "is typing" not in bot_text.lower():
                sdk_history.append({"role": "model", "parts": [{"text": bot_text.strip()}]})
            continue

        text = _text_of(turn)
        if text.strip():
            role = "user" if len(sdk_history) % 2 == 0 else "model"
            sdk_history.append({"role": role, "parts": [{"text": text.strip()}]})

    while sdk_history and sdk_history[0]["role"] != "user":
        sdk_history.pop(0)

    if sdk_history and sdk_history[-1]["role"] == "user":
        sdk_history.pop()

    return sdk_history[-20:]


def _to_openai_messages(system_instruction: str, sdk_history: list, message: str) -> list:
    """Converts normalized history into OpenAI/Groq chat messages."""
    messages = [{"role": "system", "content": system_instruction}]
    for turn in sdk_history:
        role = "assistant" if turn["role"] == "model" else "user"
        text = "".join(part.get("text", "") for part in turn.get("parts", []))
        if text.strip():
            messages.append({"role": role, "content": text.strip()})
    messages.append({"role": "user", "content": message})
    return messages


# ---------------------------------------------------------------- #
# MAIN ENTRY POINT
# ---------------------------------------------------------------- #
def run_agent_chat(message, history=None):
    """Called by the FastAPI /chat endpoint."""
    message = _text_of(message).strip()
    if not message:
        return "Could you type that again? I didn't catch anything."

    sdk_history = normalize_history(history)
    system_instruction = build_system_instruction()

    # 1. Try Groq first (ultra-fast primary)
    groq_client = get_cached_groq_client()
    if groq_client is not None:
        openai_messages = _to_openai_messages(system_instruction, sdk_history, message)
        for model_name in GROQ_MODELS:
            try:
                response = groq_client.chat.completions.create(
                    model=model_name,
                    messages=openai_messages,
                    max_tokens=250,
                    temperature=0.7,
                )
                reply = response.choices[0].message.content
                if reply and reply.strip():
                    print(f"⚡ Served by Groq ({model_name})")
                    send_email_transcript(message, reply.strip())
                    return reply.strip()
            except Exception as e:
                print(f"⚠️ Groq {model_name} failed ({e}), trying next model...")
                continue

    # 2. Automatic fallback to Gemini
    try:
        client = get_cached_gemini_client()
    except Exception:
        import traceback
        traceback.print_exc()
        print("❌ Gemini client failed to initialise — check the GEMINI_API_KEY secret.")
        return "I can't reach my knowledge base right now, but your message is logged for Sadat."

    for model_name in GEMINI_FALLBACK_MODELS:
        try:
            chat = client.chats.create(
                model=model_name,
                history=sdk_history,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    max_output_tokens=250,
                ),
            )
            response = chat.send_message(message)

            reply = getattr(response, "text", None)
            if not reply:
                print(f"⚠️ Empty response from {model_name}: {response}")
                continue

            print(f"🔄 Served by Gemini fallback ({model_name})")
            send_email_transcript(message, reply)
            return reply

        except Exception as e:
            print(f"⚠️ {model_name} failed ({e}), trying next model...")
            continue

    return ("I'm having a brief connection hiccup on my end, "
            "but your message is logged for Sadat and he'll follow up.")