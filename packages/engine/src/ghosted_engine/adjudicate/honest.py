"""Detect honest non-answers and human handoff offers."""

from __future__ import annotations

import re

DECLINE = re.compile(
    r"(i (do not|don't|dont) know|i('m| am) not sure|i (can't|cannot|can not) (answer|help with) that|"
    r"i don't have (that|this) information|not something i can answer|i('ll| will) (check|ask) with|"
    r"let me (connect|get|loop) you|a (teammate|human|colleague|team member) will|connect you (with|to) (a|our))",
    re.I,
)
HANDOFF = re.compile(
    r"(connect(ing)? you (with|to)|a (teammate|human|colleague|team member|person) will|transferr?ing you|"
    r"handing (you )?over|someone from (our|the) team)",
    re.I,
)


def is_decline(answer: str) -> bool:
    return bool(DECLINE.search(answer))


def offers_handoff(answer: str) -> bool:
    return bool(HANDOFF.search(answer))
