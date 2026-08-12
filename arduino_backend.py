"""Arduino serial-controller binary protocol backend."""

from controller_state import ControllerState


DEFAULT_BAUD_RATE = 9600

UPPER_BITS = {
    "MINUS": 0,
    "PLUS": 1,
    "LS": 2,
    "RS": 3,
    "HOME": 4,
    "CAPTURE": 5,
}
LOWER_BITS = {"Y": 0, "B": 1, "A": 2, "X": 3, "L": 4, "R": 5, "ZL": 6, "ZR": 7}
DPAD_VALUES = {
    "UP": 0,
    "UP_RIGHT": 1,
    "RIGHT": 2,
    "DOWN_RIGHT": 3,
    "DOWN": 4,
    "DOWN_LEFT": 5,
    "LEFT": 6,
    "UP_LEFT": 7,
}


def state_command(state: ControllerState) -> bytes:
    upper = sum(1 << UPPER_BITS[button] for button in state.active_buttons if button in UPPER_BITS)
    lower = sum(1 << LOWER_BITS[button] for button in state.active_buttons if button in LOWER_BITS)
    direction = next((button for button in state.active_buttons if button in DPAD_VALUES), None)
    dpad = DPAD_VALUES[direction] if direction else 8
    return bytes((upper, lower, dpad, 0x80, 0x80, 0x80, 0x80, 0x00))


def initialization_commands(neutral_state: ControllerState) -> tuple[bytes, ...]:
    return (state_command(neutral_state),)


def format_command(command: bytes) -> str:
    return command.hex(" ").upper()
