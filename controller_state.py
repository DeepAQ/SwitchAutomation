"""Backend-neutral controller state types and button definitions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable


UPPER_BUTTONS = frozenset({"MINUS", "PLUS", "LS", "RS", "HOME", "CAPTURE"})
LOWER_BUTTONS = frozenset({"Y", "B", "A", "X", "L", "R", "ZL", "ZR"})
DPAD_DIRECTIONS = frozenset(
    {"UP", "UP_RIGHT", "RIGHT", "DOWN_RIGHT", "DOWN", "DOWN_LEFT", "LEFT", "UP_LEFT"}
)
VALID_BUTTONS = UPPER_BUTTONS | LOWER_BUTTONS | DPAD_DIRECTIONS


@dataclass(frozen=True)
class ControllerState:
    active_buttons: frozenset[str]

    @classmethod
    def from_buttons(cls, buttons: Iterable[str]) -> ControllerState:
        return cls(frozenset(buttons))

    def __post_init__(self) -> None:
        unknown = self.active_buttons - VALID_BUTTONS
        if unknown:
            names = ", ".join(sorted(unknown))
            raise ValueError(f"unknown buttons in controller state: {names}")

        directions = self.active_buttons & DPAD_DIRECTIONS
        if len(directions) > 1:
            names = ", ".join(sorted(directions))
            raise ValueError(f"overlapping D-pad directions are not supported: {names}")


NEUTRAL_STATE = ControllerState(frozenset())
