from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
import math
from pathlib import Path
import re
import sys
import time
from typing import Iterable

import arduino_backend
from controller_state import ControllerState, NEUTRAL_STATE, VALID_BUTTONS
import swicc_backend
import twicc_backend


DEFAULT_DURATION_MS = 50
BACKENDS = {
    "arduino": arduino_backend,
    "swicc": swicc_backend,
    "2wicc": twicc_backend,
}
SECTION_HEADER = re.compile(r"\[([^\[\]]+)\]")

@dataclass(frozen=True)
class InputPress:
    start_ms: int
    button: str
    duration_ms: int


@dataclass(frozen=True)
class StateChange:
    at_ms: int
    state: ControllerState


def normalize_button(value: str) -> str:
    button = value.strip().upper()

    if button not in VALID_BUTTONS:
        valid = ", ".join(sorted(VALID_BUTTONS))
        raise ValueError(f"unknown button {value!r}; expected one of: {valid}")
    return button


def parse_buttons(value: str) -> list[str]:
    parts = value.split("+")
    if any(not part.strip() for part in parts):
        raise ValueError(f"invalid button combination {value!r}")
    return [normalize_button(part) for part in parts]


def parse_sequence(sequence: str) -> list[InputPress]:
    """Parse '<start_ms>,<button>[,<duration_ms>]' whitespace-separated entries."""
    sequence = "\n".join(line.partition("#")[0] for line in sequence.splitlines())
    if not sequence.strip():
        raise ValueError("sequence cannot be empty")

    presses: list[InputPress] = []
    for entry_number, entry in enumerate(sequence.split(), start=1):
        fields = entry.split(",")
        if len(fields) not in (2, 3):
            raise ValueError(
                f"entry {entry_number} must have the format "
                "start_ms,button[,duration_ms]"
            )

        try:
            start_ms = math.floor(float(fields[0]))
            duration_ms = (
                math.floor(float(fields[2]))
                if len(fields) == 3 and fields[2].strip()
                else DEFAULT_DURATION_MS
            )
        except (ValueError, OverflowError) as exc:
            raise ValueError(
                f"entry {entry_number} start and duration must be numeric milliseconds"
            ) from exc

        if start_ms < 0:
            raise ValueError(f"entry {entry_number} start must be non-negative")
        if duration_ms <= 0:
            raise ValueError(f"entry {entry_number} duration must be positive")

        for button in parse_buttons(fields[1]):
            presses.append(InputPress(start_ms, button, duration_ms))

    return presses


def parse_sections(sequence: str) -> dict[str, str] | None:
    """Return named sequence text, or None when the file has no sections."""
    lines = [line.partition("#")[0].strip() for line in sequence.splitlines()]
    if not any(SECTION_HEADER.fullmatch(line) for line in lines if line):
        return None

    sections: dict[str, list[str]] = {}
    section_names: dict[str, str] = {}
    current_name: str | None = None
    for line_number, line in enumerate(lines, start=1):
        if not line:
            continue

        header = SECTION_HEADER.fullmatch(line)
        if header:
            current_name = header.group(1).strip()
            if not current_name:
                raise ValueError(f"empty section name on line {line_number}")
            normalized_name = current_name.casefold()
            if normalized_name in section_names:
                raise ValueError(f"duplicate section {current_name!r} on line {line_number}")
            section_names[normalized_name] = current_name
            sections[current_name] = []
        elif current_name is None:
            raise ValueError(f"command before first section on line {line_number}")
        else:
            sections[current_name].append(line)

    return {name: "\n".join(lines) for name, lines in sections.items()}


def build_schedule(presses: Iterable[InputPress]) -> list[StateChange]:
    events: dict[int, list[tuple[str, int]]] = defaultdict(list)
    for press in presses:
        events[press.start_ms].append((press.button, 1))
        events[press.start_ms + press.duration_ms].append((press.button, -1))

    counts: dict[str, int] = defaultdict(int)
    schedule: list[StateChange] = []
    previous_state = NEUTRAL_STATE

    for at_ms in sorted(events):
        for button, delta in events[at_ms]:
            counts[button] += delta
            if counts[button] == 0:
                del counts[button]

        state = ControllerState.from_buttons(counts)
        if state != previous_state:
            schedule.append(StateChange(at_ms, state))
            previous_state = state

    return schedule


def swicc_command(state: ControllerState) -> bytes:
    return swicc_backend.state_command(state)


def print_state_change(change: StateChange, command: bytes, backend=swicc_backend) -> None:
    command_text = backend.format_command(command)
    print(f"{change.at_ms:>8} ms  {command_text}", flush=True)


def wait_until(deadline: float) -> None:
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return
        time.sleep(remaining)


def open_serial(port: str, baud_rate: int):
    try:
        import serial
    except ImportError as exc:
        raise RuntimeError("pyserial is required; install it with 'pip install pyserial'") from exc

    return serial.Serial(
        port=port,
        baudrate=baud_rate,
        bytesize=serial.EIGHTBITS,
        parity=serial.PARITY_NONE,
        stopbits=serial.STOPBITS_ONE,
        timeout=1,
        xonxoff=False,
        rtscts=False,
        dsrdtr=False,
    )


def initialize_controller(connection, backend) -> None:
    for command in backend.initialization_commands(NEUTRAL_STATE):
        connection.write(command)
    connection.flush()


def run_schedule(connection, schedule: Iterable[StateChange], backend) -> None:
    start = time.monotonic()
    last_state = NEUTRAL_STATE

    try:
        for change in schedule:
            wait_until(start + change.at_ms / 1000)
            command = backend.state_command(change.state)
            connection.write(command)
            print_state_change(change, command, backend)
            last_state = change.state
    finally:
        if last_state != NEUTRAL_STATE:
            connection.write(backend.state_command(NEUTRAL_STATE))
        connection.flush()


def execute_schedule(
    schedule: Iterable[StateChange],
    port: str,
    baud_rate: int,
    wait_for_start: bool = True,
    backend=swicc_backend,
) -> None:
    with open_serial(port, baud_rate) as connection:
        initialize_controller(connection, backend)
        if wait_for_start:
            input("Controller initialized and neutral. Press Enter to begin execution...")
        run_schedule(connection, schedule, backend)


def execute_sections(
    sections: dict[str, list[StateChange]],
    port: str,
    baud_rate: int,
    backend=swicc_backend,
) -> None:
    with open_serial(port, baud_rate) as connection:
        initialize_controller(connection, backend)
        names = ", ".join(sections)
        section_names = {name.casefold(): name for name in sections}
        print(f"Controller initialized and neutral. Available sections: {names}")

        while True:
            name = input("Section name: ").strip()
            section_name = section_names.get(name.casefold())
            if section_name is None:
                print(f"Unknown section {name!r}. Available sections: {names}")
                continue
            run_schedule(connection, sections[section_name], backend)


def create_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Execute a timed serial controller input sequence."
    )
    input_group = parser.add_mutually_exclusive_group(required=True)
    input_group.add_argument(
        "sequence",
        nargs="?",
        help='quoted sequence, for example: "0,A,30 100,B,1000"',
    )
    input_group.add_argument(
        "-f",
        "--file",
        type=Path,
        help="read the sequence from a UTF-8 text file",
    )
    parser.add_argument("--port", default="COM3", help="serial port (default: COM3)")
    parser.add_argument(
        "--backend",
        type=str.lower,
        choices=BACKENDS,
        default="swicc",
        help="controller backend (default: swicc)",
    )
    parser.add_argument(
        "--baud-rate",
        type=int,
        help="override the backend's default serial baud rate",
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="print backend commands without opening the port"
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = create_parser().parse_args(argv)
    try:
        sequence = args.file.read_text(encoding="utf-8") if args.file else args.sequence
        backend = BACKENDS[args.backend]
        baud_rate = args.baud_rate if args.baud_rate is not None else backend.DEFAULT_BAUD_RATE
        section_texts = parse_sections(sequence) if args.file else None
        if section_texts is not None:
            sections: dict[str, list[StateChange]] = {}
            for name, section_text in section_texts.items():
                try:
                    sections[name] = build_schedule(parse_sequence(section_text))
                except ValueError as exc:
                    raise ValueError(f"section {name!r}: {exc}") from exc

            if args.dry_run:
                for name, schedule in sections.items():
                    print(f"[{name}]")
                    for change in schedule:
                        command = backend.state_command(change.state)
                        print_state_change(change, command, backend)
            else:
                execute_sections(sections, args.port, baud_rate, backend)
        else:
            schedule = build_schedule(parse_sequence(sequence))
            if args.dry_run:
                for change in schedule:
                    command = backend.state_command(change.state)
                    print_state_change(change, command, backend)
            else:
                execute_schedule(
                    schedule,
                    args.port,
                    baud_rate,
                    wait_for_start=args.file is not None,
                    backend=backend,
                )
    except (ValueError, RuntimeError, OSError, UnicodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
