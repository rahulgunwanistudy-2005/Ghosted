"""Shop state machine. Transitions are explicit; anything else raises InvalidTransition."""

from __future__ import annotations

from ghosted_engine.domain import ShopState
from ghosted_engine.errors import InvalidTransition

TRANSITIONS: dict[ShopState, frozenset[ShopState]] = {
    ShopState.DRAFT: frozenset({ShopState.APPROVED, ShopState.FAILED}),
    ShopState.APPROVED: frozenset({ShopState.KNOCKING, ShopState.FAILED}),
    ShopState.KNOCKING: frozenset({ShopState.WATCHING, ShopState.FAILED}),
    ShopState.WATCHING: frozenset({ShopState.ADJUDICATING, ShopState.FAILED}),
    ShopState.ADJUDICATING: frozenset({ShopState.REPORTED, ShopState.FAILED}),
    ShopState.REPORTED: frozenset({ShopState.CLOSED, ShopState.REPORTED}),
    ShopState.CLOSED: frozenset(),
    ShopState.FAILED: frozenset(),
}


def check(current: str, target: ShopState) -> None:
    cur = ShopState(current)
    if target not in TRANSITIONS[cur]:
        raise InvalidTransition(f"{cur.value} -> {target.value}")


def at_or_after(current: str, target: ShopState) -> bool:
    order = [
        ShopState.DRAFT,
        ShopState.APPROVED,
        ShopState.KNOCKING,
        ShopState.WATCHING,
        ShopState.ADJUDICATING,
        ShopState.REPORTED,
        ShopState.CLOSED,
    ]
    cur = ShopState(current)
    if cur is ShopState.FAILED:
        return False
    return order.index(cur) >= order.index(target)
