import os
from dotenv import load_dotenv
from google import genai

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
GEMINI_MODEL_NAME = os.getenv("GEMINI_MODEL_NAME", "gemini-2.5-flash")

if not GEMINI_API_KEY:
    raise ValueError("GEMINI_API_KEY is not set in environment variables.")

client = genai.Client(api_key=GEMINI_API_KEY)


def generate_text(prompt: str, model: str = None) -> str:
    model_name = model or GEMINI_MODEL_NAME
    response = client.models.generate_content(
        model=model_name,
        contents=prompt
    )
    return (response.text or "").strip()