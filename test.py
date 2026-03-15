from google import genai
from dotenv import load_dotenv
import os

load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")

print("Loaded from env:", bool(api_key))
print("First 8 chars:", api_key[:8] if api_key else "No key found")

client = genai.Client(api_key=api_key)

resp = client.models.generate_content(
    model="gemini-2.5-flash",
    contents="Say hello in one line."
)

print(resp.text)