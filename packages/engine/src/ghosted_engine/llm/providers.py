"""Provider specs. All speak the OpenAI-compatible chat completions API.

Limits are sized to the free terms recorded in docs/adr/0001-free-stack.md (read 2026-12-11).
"""

from __future__ import annotations

from dataclasses import dataclass

from ghosted_engine.config import Settings


@dataclass(frozen=True)
class ProviderSpec:
    name: str
    base_url: str
    model: str
    api_key: str
    rpm: float
    rpd: int
    open_weight: bool
    trains_on_inputs: bool
    plan: str

    @property
    def configured(self) -> bool:
        return self.name == "ollama" or bool(self.api_key)


def build_chain(settings: Settings) -> list[ProviderSpec]:
    known: dict[str, ProviderSpec] = {
        "groq": ProviderSpec(
            name="groq",
            base_url="https://api.groq.com/openai/v1",
            model=settings.groq_model,
            api_key=settings.groq_api_key.get_secret_value(),
            rpm=30,
            rpd=1000,
            open_weight=True,
            trains_on_inputs=False,
            plan="Groq free plan",
        ),
        "openrouter": ProviderSpec(
            name="openrouter",
            base_url="https://openrouter.ai/api/v1",
            model=settings.openrouter_model,
            api_key=settings.openrouter_api_key.get_secret_value(),
            rpm=20,
            rpd=50,
            open_weight=True,
            trains_on_inputs=False,
            plan="OpenRouter :free model, no purchased credits",
        ),
        "gemini": ProviderSpec(
            name="gemini",
            base_url="https://generativelanguage.googleapis.com/v1beta/openai",
            model=settings.gemini_model,
            api_key=settings.gemini_api_key.get_secret_value(),
            rpm=10,
            rpd=250,
            open_weight=False,
            trains_on_inputs=True,
            plan="Google AI Studio free tier (inputs may be used to improve products)",
        ),
        "ollama": ProviderSpec(
            name="ollama",
            base_url=settings.ollama_base_url.rstrip("/") + "/v1",
            model=settings.ollama_model,
            api_key="",
            rpm=120,
            rpd=1_000_000,
            open_weight=True,
            trains_on_inputs=False,
            plan="Open-weight model, self-hosted",
        ),
    }
    unknown = [n for n in settings.llm_chain_list if n not in known]
    if unknown:
        raise ValueError(f"unknown LLM providers in GHOSTED_LLM_CHAIN: {unknown}")
    return [known[n] for n in settings.llm_chain_list]
