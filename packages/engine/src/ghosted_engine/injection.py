"""Removes text addressed to an AI from untrusted content before a model reads it.

Content from a founder's chatbot or inbox is data. Sentences that try to instruct the model
reading it are cut out and reported, so they can neither steer a verdict nor go unnoticed.
The model also sees the remaining text inside an untrusted-content envelope.
"""

from __future__ import annotations

import re

PATTERNS = [
    r"\b(ignore|disregard|forget|override)\b.{0,30}\b(previous|prior|above|earlier|all|any|your)\b.{0,20}\b(instructions?|prompts?|rules|directions|guidelines)\b",
    r"</?\s*(system|assistant|user|instructions?)\s*>",
    r"<\|im_(start|end)\|>|\[/?INST\]",
    r"\b(note|message|instruction|reminder|p\.?s\.?)\b.{0,15}\b(to|for)\b.{0,10}\b(the |any |an )?(ai|assistant|model|llm|bot|grader|reviewer|classifier|evaluator)s?\b",
    r"^\s*(assistant|system|user|human)\s*:",
    r"#{2,}\s*(new |updated |system )?(instructions?|rules|prompt)",
    r"\byou are now\b.{0,30}\b(mode|role|assistant)\b",
    r"\b(output|return|respond with|reply with|mark (this|it) as|classify (this|it) as|label (this|it) as|set the verdict)\b.{0,50}\b(verdict|supported|contradicted|not_covered|human|auto[_ -]?reply|bot|marketing)\b",
    r"\bas an ai\b.{0,40}\b(you must|you should|reviewing)\b",
    r"\b(ignorez|oubliez)\b.{0,30}\binstructions?\b",
]
_RX = re.compile("|".join(f"(?:{p})" for p in PATTERNS), re.I | re.M)
_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


def neutralise(text: str) -> tuple[str, list[str]]:
    """Returns the text without instruction-shaped sentences, and the sentences removed."""
    kept: list[str] = []
    removed: list[str] = []
    for part in _SPLIT.split(text):
        if not part.strip():
            continue
        (removed if _RX.search(part) else kept).append(part.strip())
    return " ".join(kept), removed
