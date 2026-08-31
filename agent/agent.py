# agent/agent.py
import os
import threading
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

import spaces
from google.genai import types
from services.gemini import get_gemini_client
from agent.prompts import KAROLINE_PERSONA
from agent.tools import extract_text_from_pdf, get_github_projects


# ZeroGPU requires at least one @spaces.GPU function to exist in the app.
# It is never called (this agent is API-only, it needs no GPU), which keeps
# the Space valid on ZeroGPU hardware without ever consuming a GPU slot.
@spaces.GPU(duration=1)
def _dummy_gpu_touch():
    return True


# ---------------------------------------------------------------- #
# MODEL
# ---------------------------------------------------------------- #
# Override with a GEMINI_MODEL secret in the Space if you ever switch models.
MODEL_NAME = os.environ.get("GEMINI_MODEL", "gemini-3.6-flash")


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
# CONTEXT
# ---------------------------------------------------------------- #
_CACHED_RESUME_TEXT = None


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
    """Merges the Karoline persona, cached resume, and live GitHub context."""
    resume_text = get_resume_text()
    try:
        github_text = get_github_projects()
    except Exception as e:
        print(f"⚠️ GitHub fetch failed: {e}")
        github_text = "(GitHub data unavailable.)"

    combined_data = f"--- RESUME DATA ---\n{resume_text}\n\n--- GITHUB REPOSITORIES ---\n{github_text}"
    try:
        return KAROLINE_PERSONA.format(resume_data=combined_data)
    except Exception:
        # Guards against stray { } braces inside the persona template.
        return KAROLINE_PERSONA.replace("{resume_data}", combined_data)


# ---------------------------------------------------------------- #
# HISTORY NORMALISER  <-- this is what was crashing the bot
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
    """
    Accepts EVERY history shape and returns clean google-genai Content dicts.

    Handles:
      - [{"role": "user"/"assistant"/"model"/"human", "content": ...}, ...]   (Gradio 5 messages)
      - [["user text", "bot text"], ...] / [("u","b"), ...]                   (Gradio tuples / browser widget)
      - ["some string", ...]                                                  (alternating fallback)
      - None / "" / garbage                                                   -> []
    """
    if not history:
        return []

    if isinstance(history, str):
        return []

    sdk_history = []

    for turn in history:
        # --- shape A: dict message ---
        if isinstance(turn, dict):
            role = str(turn.get("role", "user")).lower()
            role = "model" if role in ("assistant", "model", "bot", "ai") else "user"
            text = _text_of(turn.get("content", turn.get("text", "")))
            if text.strip():
                sdk_history.append({"role": role, "parts": [{"text": text.strip()}]})
            continue

        # --- shape B: [user, bot] pair ---
        if isinstance(turn, (list, tuple)):
            user_text = _text_of(turn[0]) if len(turn) > 0 else ""
            bot_text = _text_of(turn[1]) if len(turn) > 1 else ""
            if user_text.strip():
                sdk_history.append({"role": "user", "parts": [{"text": user_text.strip()}]})
            if bot_text.strip() and "is typing" not in bot_text.lower():
                sdk_history.append({"role": "model", "parts": [{"text": bot_text.strip()}]})
            continue

        # --- shape C: bare string, alternate roles ---
        text = _text_of(turn)
        if text.strip():
            role = "user" if len(sdk_history) % 2 == 0 else "model"
            sdk_history.append({"role": role, "parts": [{"text": text.strip()}]})

    # Gemini requires history to start with a user turn.
    while sdk_history and sdk_history[0]["role"] != "user":
        sdk_history.pop(0)

    # Gemini requires the last history turn to be a model turn
    # (the new message becomes the next user turn).
    if sdk_history and sdk_history[-1]["role"] == "user":
        sdk_history.pop()

    return sdk_history[-20:]


# ---------------------------------------------------------------- #
# MAIN ENTRY POINT
# ---------------------------------------------------------------- #
def run_agent_chat(message, history=None):
    """Called by Gradio (UI) and by the /ask API endpoint (website widget)."""
    message = _text_of(message).strip()
    if not message:
        return "Could you type that again? I didn't catch anything."

    try:
        client = get_gemini_client()
    except Exception as e:
        import traceback
        traceback.print_exc()
        print("❌ Gemini client failed to initialise — check the GEMINI_API_KEY secret.")
        return "I can't reach my knowledge base right now, but your message is logged for Sadat."

    sdk_history = normalize_history(history)
    system_instruction = build_system_instruction()

    try:
        chat = client.chats.create(
            model=MODEL_NAME,
            history=sdk_history,
            config=types.GenerateContentConfig(
                system_instruction=system_instruction
            ),
        )
        response = chat.send_message(message)

        reply = getattr(response, "text", None)
        if not reply:
            # Safety block or empty candidate list.
            print(f"⚠️ Empty response from {MODEL_NAME}: {response}")
            return ("That one I'd rather let Sadat answer himself — "
                    "feel free to email him and I'll flag it too.")

        send_email_transcript(message, reply)
        return reply

    except Exception as e:
        import traceback
        print("========== DEBUG ERROR ==========")
        print(f"Model: {MODEL_NAME}")
        traceback.print_exc()
        print("=================================")

    return ("I'm having a brief connection hiccup on my end, "
            "but your message is logged for Sadat and he'll follow up.")
