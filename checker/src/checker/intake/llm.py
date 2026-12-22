"""Which model provider the backend uses, decided by the keys in the environment. Claude wins when both are set."""

import os
from typing import Any

CLAUDE_MODEL = "claude-haiku-5-5"
GEMINI_MODEL = "gemini-3.5-flash-lite"  # on Gemini's free tier


class MissingApiKey(RuntimeError):
    pass


def _key(name: str) -> str:
    return os.environ.get(name, "").strip()


def _gemini_keys() -> list[str]:
    """One key, plus optional spares that take over when it is used up. Limits are per Google project, so each needs its own."""
    return [k for k in map(_key, ("GEMINI_API_KEY", "GEMINI_API_KEY_2", "GEMINI_API_KEY_3")) if k]


def has_key() -> bool:
    return bool(_key("ANTHROPIC_API_KEY") or _gemini_keys())


def client_from_env() -> tuple[Any, str]:
    """A client with `messages.create`, and the default model name for it."""
    if _key("ANTHROPIC_API_KEY"):
        import anthropic

        return anthropic.Anthropic(api_key=_key("ANTHROPIC_API_KEY")), CLAUDE_MODEL
    if _gemini_keys():
        from .gemini_client import GeminiClient

        return GeminiClient(_gemini_keys()), GEMINI_MODEL
    raise MissingApiKey("neither ANTHROPIC_API_KEY nor GEMINI_API_KEY is set")
