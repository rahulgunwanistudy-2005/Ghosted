"""Typed errors. Every external call raises one of these, never a bare Exception."""

from __future__ import annotations


class GhostedError(Exception):
    """Base for all Ghosted errors."""


class ExternalCallError(GhostedError):
    """A network call failed or timed out."""

    def __init__(self, target: str, reason: str) -> None:
        super().__init__(f"{target}: {reason}")
        self.target = target
        self.reason = reason


class GuardrailViolation(GhostedError):
    """An action was refused by a guardrail. Never caught to continue silently."""

    def __init__(self, rule: str, detail: str) -> None:
        super().__init__(f"{rule}: {detail}")
        self.rule = rule
        self.detail = detail


class LLMUnavailable(GhostedError):
    """No provider in the chain could serve the request."""


class LLMNeedsReview(GhostedError):
    """The model output failed validation twice. The UI shows this as 'needs your review'."""

    def __init__(self, task: str, reason: str) -> None:
        super().__init__(f"{task}: {reason}")
        self.task = task
        self.reason = reason


class DoorBlocked(GhostedError):
    """A door cannot be tested (CAPTCHA, login wall, payment field). Reported, never bypassed."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class InvalidTransition(GhostedError):
    """A state machine transition that is not allowed."""
