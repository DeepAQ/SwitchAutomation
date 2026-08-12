"""2wiCC serial protocol backend."""

from controller_state import ControllerState


DEFAULT_BAUD_RATE = 460800


BYTE_0_BITS = {"Y": 0, "X": 1, "B": 2, "A": 3, "R": 6, "ZR": 7}
BYTE_1_BITS = {
    "MINUS": 0,
    "PLUS": 1,
    "RS": 2,
    "LS": 3,
    "HOME": 4,
    "CAPTURE": 5,
}
BYTE_2_BITS = {"DOWN": 0, "UP": 1, "RIGHT": 2, "LEFT": 3, "L": 6, "ZL": 7}
DIAGONALS = {
    "UP_RIGHT": ("UP", "RIGHT"),
    "DOWN_RIGHT": ("DOWN", "RIGHT"),
    "DOWN_LEFT": ("DOWN", "LEFT"),
    "UP_LEFT": ("UP", "LEFT"),
}


def encode_state(state: ControllerState) -> str:
    buttons = set(state.active_buttons)
    for diagonal, directions in DIAGONALS.items():
        if diagonal in buttons:
            buttons.remove(diagonal)
            buttons.update(directions)

    byte_0 = sum(1 << BYTE_0_BITS[button] for button in buttons if button in BYTE_0_BITS)
    byte_1 = sum(1 << BYTE_1_BITS[button] for button in buttons if button in BYTE_1_BITS)
    byte_2 = sum(1 << BYTE_2_BITS[button] for button in buttons if button in BYTE_2_BITS)
    return f"{byte_0:02X}{byte_1:02X}{byte_2:02X}"


def state_command(state: ControllerState) -> bytes:
    return f"+QD {encode_state(state)}\n".encode("ascii")


def initialization_commands(neutral_state: ControllerState) -> tuple[bytes, ...]:
    return (b"+SPM RT\n", state_command(neutral_state))


def format_command(command: bytes) -> str:
    return command.decode("ascii").rstrip()
