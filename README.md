# SwitchAutomation

SwitchAutomation plays millisecond-timed Switch controller inputs over
a serial connection. It supports controllers running SwiCC or 2wiCC firmware,
as well as Arduino boards using the eight-byte serial-controller protocol.

Sequences can be supplied directly on the command line or loaded from a text
file. Inputs may overlap, include simultaneous button combinations, and be
previewed without connecting to hardware.

## Requirements

- Python 3.10 or later
- A supported controller connected through a serial port
- The appropriate firmware or serial-controller implementation

Install the Python dependency:

```powershell
python -m pip install -r requirements.txt
```

`pyserial` is only used for live execution, so dry runs do not require a
connected controller.

## Quick Start

Preview a sequence using the default SwiCC backend:

```powershell
python game_automation.py "0,A,30 100,B,1000" --dry-run
```

Run it on the default serial port, `COM3`:

```powershell
python game_automation.py "0,A,30 100,B,1000"
```

This presses A from 0 until 30 ms, then B from 100 until 1100 ms. A
sequence passed on the command line starts immediately after the controller is
initialized. Use `--port` when the controller is connected elsewhere:

```powershell
python game_automation.py "0,A,30" --port COM4
```

## Sequence Format

A sequence contains whitespace-separated entries in this form:

```text
start_ms,button[,duration_ms]
```

- `start_ms` is the time relative to the start of the sequence.
- `button` is one supported input or a `+`-separated combination.
- `duration_ms` is optional and defaults to 50 ms. An empty value also uses
  the default.
- Numeric values may contain decimals and are floored to whole milliseconds.
- Start times must be non-negative and durations must be positive.
- Button names are case-insensitive.

Examples:

```powershell
# Default 50 ms duration
python game_automation.py "0,A 100,B" --dry-run

# A, B, and Down pressed together for 100 ms
python game_automation.py "0,A+B+DOWN,100" --dry-run

# Empty duration uses the default
python game_automation.py "0,A, 100,B,250" --dry-run
```

Overlapping entries are merged into one controller state. If one input ends at
the exact time another begins, one state change releases the old input and
presses the new one. Only one D-pad direction can be active at a time.

### Supported Inputs

| Type | Names |
|---|---|
| Face buttons | `A`, `B`, `X`, `Y` |
| Shoulders and triggers | `L`, `R`, `ZL`, `ZR` |
| System buttons | `MINUS`, `PLUS`, `HOME`, `CAPTURE` |
| Stick clicks | `LS`, `RS` |
| D-pad | `UP`, `UP_RIGHT`, `RIGHT`, `DOWN_RIGHT`, `DOWN`, `DOWN_LEFT`, `LEFT`, `UP_LEFT` |

Use `PLUS` for the Plus button, including in combinations such as `A+PLUS`.
Analog stick movement is not currently supported.

## Sequence Files

Use `--file` to read a UTF-8 text file. Entries may be separated by spaces or
newlines. Blank lines are ignored, and `#` starts a comment through the end of
the line.

```text
# Open the menu
0,A

100,B,1000
1200,X # Select an item
```

```powershell
python game_automation.py --file sequence.txt --dry-run
python game_automation.py --file sequence.txt
```

For a live, single-sequence file, the controller is initialized in a neutral
state and the program waits for Enter before playback begins.

### Named Sequences

A file can contain multiple sequences using INI-style section headers:

```ini
[Intro]
0,A,50
100,B,50

[Boss Fight]
0,A+B,100
250,DOWN,50
```

```powershell
python game_automation.py --file sequences.txt
```

All sections are validated before the serial port opens. The controller is
initialized once, then the program repeatedly prompts for a section to play.
Section matching is case-insensitive, so `boss fight` selects `[Boss Fight]`.
Press Ctrl-C to stop. With `--dry-run`, every section is printed without
prompting.

## Backends

Select a backend with `--backend`. All backends use 8 data bits, no parity, one
stop bit, and no flow control.

| Backend | Baud rate | Wire format | Origin |
|---|---:|---|---|
| `swicc` | 115200 | ASCII `+IMM` commands | https://github.com/knflrpn/SwiCC_RP2040 |
| `2wicc` | 460800 | ASCII `+QD` commands | https://github.com/knflrpn/2wiCC |
| `arduino` | 9600 | Raw eight-byte binary frames | https://github.com/dornbirndevelops/nintendo-switch-controller-mcu |

```powershell
python game_automation.py "0,A,30" --backend swicc
python game_automation.py "0,A,30" --backend 2wicc
python game_automation.py "0,A,30" --backend arduino
```

Override a backend's default baud rate with `--baud-rate`:

```powershell
python game_automation.py "0,A,30" --backend swicc --baud-rate 230400
```

Dry-run output shows each scheduled state and its backend-specific command. For
example, the Arduino backend produces:

```text
       0 ms  00 04 08 80 80 80 80 00
      30 ms  00 00 08 80 80 80 80 00
```

## Command Reference

```text
python game_automation.py [-h] [--port PORT]
                          [--backend {arduino,swicc,2wicc}]
                          [--baud-rate BAUD_RATE] [--dry-run]
                          (-f FILE | sequence)
```

| Argument | Description |
|---|---|
| `sequence` | Quoted inline sequence |
| `-f`, `--file FILE` | Read sequences from a UTF-8 text file |
| `--port PORT` | Serial port; defaults to `COM3` |
| `--backend NAME` | Controller backend; defaults to `swicc` |
| `--baud-rate RATE` | Override the backend's baud rate |
| `--dry-run` | Print commands without opening a serial port |

## Development

Run the test suite with:

```powershell
python -m unittest discover -v
```

Playback timing uses the host operating system's monotonic clock and sleep
scheduler. It targets millisecond offsets but is not a hard real-time system.

## License

SwitchAutomation is available under the [MIT License](LICENSE).
