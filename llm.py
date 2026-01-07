import os
from functools import lru_cache
from typing import Iterable, List

from dotenv import load_dotenv
from groq import Groq, BadRequestError

load_dotenv()

DEFAULT_MODELS: List[str] = [
    "llama-3.3-70b-versatile",
    "llama-3.3-8b-instant",
    "mixtral-8x7b-32768",
]

def _load_api_key() -> str:
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError(
            "Missing GROQ_API_KEY environment variable. Set it via your shell or store it in a .env file "
            "(e.g., GROQ_API_KEY=sk_...) before starting the backend."
        )
    return api_key


@lru_cache(maxsize=1)
def _get_client() -> Groq:
    return Groq(api_key=_load_api_key())


def resolve_models() -> List[str]:
    override = os.getenv("GROQ_MODEL")
    models: Iterable[str] = [override] + DEFAULT_MODELS if override else DEFAULT_MODELS
    deduped = []
    for model in models:
        if model and model not in deduped:
            deduped.append(model)
    return deduped


def is_decommissioned(error: BadRequestError) -> bool:
    message = getattr(error, "message", "") or str(error)
    code = getattr(error, "code", None)
    return (code == "model_decommissioned") or ("decommissioned" in message.lower())


def run_llm(prompt: str) -> str:
    last_error: Exception | None = None

    for model_name in resolve_models():
        try:
            completion = _get_client().chat.completions.create(
                model=model_name,
                temperature=0.2,
                max_tokens=300,
                messages=[
                    {
                        "role": "system",
                        "content": "You are an expert software engineer who answers using only the supplied context."
                    },
                    {"role": "user", "content": prompt},
                ],
            )

            return completion.choices[0].message.content.strip()
        except BadRequestError as error:  # try next model when Groq retires one
            last_error = error
            if not is_decommissioned(error):
                raise
        except Exception as error:  # bubble up unexpected failures
            last_error = error
            raise

    raise RuntimeError(f"All Groq model attempts failed: {last_error}")
