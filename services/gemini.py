# services/gemini.py
import os
from google import genai
from google.genai import types
from dotenv import load_dotenv

load_dotenv()

def get_gemini_client():
    """Initializes and returns the official Google GenAI client with a 30s timeout."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY is missing from your .env file!")

    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=30000),
    )
