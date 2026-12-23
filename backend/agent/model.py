"""Which model to use. One setting, `MODEL`, written as provider:name."""

import os

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

DEFAULT = "google_genai:gemini-3.5-flash-lite"

# A provider that is stuck should fail in time for the backup model to answer.
CALL_SECONDS = 40

# Provider, and the settings that can hold its key. Ollama runs on your own computer.
PROVIDERS = {
    "anthropic": ("ANTHROPIC_API_KEY",),
    "openai": ("OPENAI_API_KEY",),
    "google_genai": ("GOOGLE_API_KEY", "GEMINI_API_KEY"),
    "ollama": (),
}


class ModelSetupError(Exception):
    """The setting is wrong. The message is for the person running the app."""


def get_model(name: str | None = None) -> BaseChatModel:
    name = name or os.environ.get("MODEL") or DEFAULT
    provider, _, model = name.partition(":")
    if provider not in PROVIDERS or not model:
        raise ModelSetupError(
            f"MODEL is {name!r}. Write it as provider:name, "
            f"where the provider is {', '.join(PROVIDERS)}."
        )
    keys = PROVIDERS[provider]
    if keys and not any(os.environ.get(key) for key in keys):
        raise ModelSetupError(f"Set {' or '.join(keys)} in .env to use {name}.")
    if provider == "ollama":
        return init_chat_model(
            model, model_provider=provider, client_kwargs={"timeout": CALL_SECONDS}
        )
    return init_chat_model(model, model_provider=provider, timeout=CALL_SECONDS, max_retries=3)


def get_backup_model() -> BaseChatModel | None:
    """The model to try when the first one fails, if `BACKUP_MODEL` is set."""
    name = os.environ.get("BACKUP_MODEL")
    return get_model(name) if name else None
