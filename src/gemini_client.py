import os
from dotenv import load_dotenv
from google import genai

load_dotenv()

GENERATION_MODEL = "gemini-2.5-flash"
EMBEDDING_MODEL = "gemini-embedding-001"

_client = None


def get_client() -> genai.Client:
    global _client
    if _client is None:
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError(
                "GEMINI_API_KEY not set. Copy .env.example to .env and add your key."
            )
        _client = genai.Client(api_key=api_key)
    return _client


def embed_text(text: str) -> list[float]:
    client = get_client()
    result = client.models.embed_content(model=EMBEDDING_MODEL, contents=text)
    return result.embeddings[0].values


def generate(prompt: str) -> str:
    client = get_client()
    response = client.models.generate_content(model=GENERATION_MODEL, contents=prompt)
    return response.text
