"""Data policy: which provider may see which content."""

from __future__ import annotations

from ghosted_engine.llm.providers import ProviderSpec


def provider_allowed(spec: ProviderSpec, *, contains_private_content: bool) -> bool:
    """Private content (email bodies, chat transcripts, staff names) never goes to a
    provider whose free tier trains on inputs. Public website text may."""
    return not (contains_private_content and spec.trains_on_inputs)
