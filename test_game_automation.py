from contextlib import redirect_stdout
import io
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from controller_state import ControllerState, NEUTRAL_STATE
from game_automation import (
    DEFAULT_DURATION_MS,
    InputPress,
    StateChange,
    build_schedule,
    execute_sections,
    execute_schedule,
    main,
    parse_sections,
    parse_sequence,
)


def state(*buttons):
    return ControllerState.from_buttons(buttons)


class SequenceTests(unittest.TestCase):
    def test_example_sequence(self):
        presses = parse_sequence("0,A,30 100,B,1000")

        self.assertEqual(
            presses,
            [InputPress(0, "A", 30), InputPress(100, "B", 1000)],
        )
        self.assertEqual(
            build_schedule(presses),
            [
                StateChange(0, state("A")),
                StateChange(30, NEUTRAL_STATE),
                StateChange(100, state("B")),
                StateChange(1100, NEUTRAL_STATE),
            ],
        )

    def test_overlapping_buttons_are_combined(self):
        schedule = build_schedule(parse_sequence("0,A,100 50,B,100"))

        self.assertEqual(schedule[1], StateChange(50, state("A", "B")))
        self.assertEqual(schedule[2], StateChange(100, state("B")))

    def test_release_and_press_at_same_time_are_one_state(self):
        self.assertEqual(
            build_schedule(parse_sequence("57600,DOWN,600 58200,A,")),
            [
                StateChange(57600, state("DOWN")),
                StateChange(58200, state("A")),
                StateChange(58200 + DEFAULT_DURATION_MS, NEUTRAL_STATE),
            ],
        )

    def test_schedule_uses_native_controller_state(self):
        self.assertEqual(
            build_schedule(parse_sequence("0,PLUS+ZR+UP_LEFT,10"))[0].state,
            state("PLUS", "ZR", "UP_LEFT"),
        )

    def test_canonical_stick_names(self):
        self.assertEqual(
            parse_sequence("0,LS,10 20,RS,10"),
            [InputPress(0, "LS", 10), InputPress(20, "RS", 10)],
        )

    def test_button_combination(self):
        presses = parse_sequence("0,A+B+DOWN,100")

        self.assertEqual(
            presses,
            [
                InputPress(0, "A", 100),
                InputPress(0, "B", 100),
                InputPress(0, "DOWN", 100),
            ],
        )
        self.assertEqual(
            build_schedule(presses),
            [StateChange(0, state("A", "B", "DOWN")), StateChange(100, NEUTRAL_STATE)],
        )

    def test_aliases_are_rejected(self):
        for alias in ("-", "+", "LEFT_STICK", "RIGHT_STICK", "DPAD_UP", "UP-RIGHT"):
            with self.subTest(alias=alias), self.assertRaises(ValueError):
                parse_sequence(f"0,{alias},10")

    def test_duration_uses_default(self):
        self.assertEqual(
            parse_sequence("0,A"),
            [InputPress(0, "A", DEFAULT_DURATION_MS)],
        )

    def test_empty_duration_uses_default(self):
        self.assertEqual(
            parse_sequence("0,A, 100,B,50"),
            [
                InputPress(0, "A", DEFAULT_DURATION_MS),
                InputPress(100, "B", 50),
            ],
        )

    def test_decimal_values_are_floored(self):
        self.assertEqual(
            parse_sequence("10.9,A,20.9 40.1,B,5.99"),
            [InputPress(10, "A", 20), InputPress(40, "B", 5)],
        )

    def test_commands_can_be_separated_by_newlines(self):
        self.assertEqual(
            parse_sequence("0,A\n100,B,50\n200,X"),
            [
                InputPress(0, "A", DEFAULT_DURATION_MS),
                InputPress(100, "B", 50),
                InputPress(200, "X", DEFAULT_DURATION_MS),
            ],
        )

    def test_comments_and_blank_lines_are_ignored(self):
        self.assertEqual(
            parse_sequence("# Start sequence\n\n0,A # Confirm\n100,B,50\n"),
            [InputPress(0, "A", DEFAULT_DURATION_MS), InputPress(100, "B", 50)],
        )

    def test_sectioned_file_is_parsed(self):
        self.assertEqual(
            parse_sections("# Sequences\n[Intro]\n0,A\n\n[Boss Fight]\n0,B,100\n"),
            {"Intro": "0,A", "Boss Fight": "0,B,100"},
        )

    def test_section_names_must_be_unique_ignoring_case(self):
        with self.assertRaisesRegex(ValueError, "duplicate section"):
            parse_sections("[Intro]\n0,A\n[INTRO]\n0,B")

    def test_unsectioned_file_is_detected(self):
        self.assertIsNone(parse_sections("# One sequence\n0,A\n100,B"))

    def test_sectioned_file_dry_run_prints_all_sections(self):
        with tempfile.TemporaryDirectory() as directory:
            sequence_file = Path(directory) / "sections.txt"
            sequence_file.write_text("[Intro]\n0,A,10\n[Boss]\n0,B,20", encoding="utf-8")
            output = io.StringIO()

            with redirect_stdout(output):
                result = main(["--file", str(sequence_file), "--dry-run"])

        self.assertEqual(result, 0)
        self.assertIn("[Intro]", output.getvalue())
        self.assertIn("[Boss]", output.getvalue())
        self.assertIn("+IMM 000408", output.getvalue())
        self.assertIn("+IMM 000208", output.getvalue())

    def test_section_selection_is_case_insensitive_and_reuses_connection(self):
        class FakeConnection:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        sections = {
            "Intro": [StateChange(0, state("A"))],
            "Boss Fight": [StateChange(0, state("B"))],
        }
        connection = FakeConnection()
        output = io.StringIO()

        with (
            patch("game_automation.open_serial", return_value=connection) as open_port,
            patch("game_automation.initialize_controller") as initialize,
            patch("game_automation.run_schedule") as run,
            patch("builtins.input", side_effect=["intro", "BOSS FIGHT", KeyboardInterrupt]),
            redirect_stdout(output),
            self.assertRaises(KeyboardInterrupt),
        ):
            execute_sections(sections, "COM3", 115200)

        open_port.assert_called_once_with("COM3", 115200)
        initialize.assert_called_once()
        self.assertEqual(run.call_count, 2)
        self.assertIs(run.call_args_list[0].args[1], sections["Intro"])
        self.assertIs(run.call_args_list[1].args[1], sections["Boss Fight"])

    def test_sequence_can_be_read_from_file(self):
        with tempfile.TemporaryDirectory() as directory:
            sequence_file = Path(directory) / "sequence.txt"
            sequence_file.write_text("0,A\n100,B,50", encoding="utf-8")
            output = io.StringIO()

            with redirect_stdout(output):
                result = main(["--file", str(sequence_file), "--dry-run"])

        self.assertEqual(result, 0)
        self.assertIn(f"{DEFAULT_DURATION_MS} ms  +IMM 000008", output.getvalue())
        self.assertIn("100 ms  +IMM 000208", output.getvalue())

    def test_live_execution_prints_sent_commands(self):
        class FakeConnection:
            def __init__(self):
                self.writes = []

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def write(self, command):
                self.writes.append(command)

            def flush(self):
                pass

        connection = FakeConnection()
        serial_module = SimpleNamespace(
            Serial=lambda **kwargs: connection,
            EIGHTBITS=8,
            PARITY_NONE="N",
            STOPBITS_ONE=1,
        )
        output = io.StringIO()

        with (
            patch.dict("sys.modules", {"serial": serial_module}),
            patch("game_automation.wait_until"),
            patch("builtins.input") as prompt,
            redirect_stdout(output),
        ):
            execute_schedule([StateChange(0, state("A")), StateChange(20, NEUTRAL_STATE)], "COM3", 115200)

        prompt.assert_called_once_with(
            "Controller initialized and neutral. Press Enter to begin execution..."
        )
        self.assertEqual(connection.writes[0], b"+IMM 000008\n")
        self.assertIn("0 ms  +IMM 000408", output.getvalue())
        self.assertIn("20 ms  +IMM 000008", output.getvalue())

    def test_parameter_sequence_skips_start_prompt(self):
        with patch("game_automation.execute_schedule") as execute:
            result = main(["0,A"])

        self.assertEqual(result, 0)
        self.assertFalse(execute.call_args.kwargs["wait_for_start"])
        self.assertEqual(execute.call_args.args[2], 115200)

    def test_default_backend_is_swicc(self):
        output = io.StringIO()

        with redirect_stdout(output):
            result = main(["0,A,30", "--dry-run"])

        self.assertEqual(result, 0)
        self.assertIn("+IMM 000408", output.getvalue())

    def test_2wicc_dry_run(self):
        output = io.StringIO()

        with redirect_stdout(output):
            result = main(["0,A,30", "--backend", "2wiCC", "--dry-run"])

        self.assertEqual(result, 0)
        self.assertIn("0 ms  +QD 080000", output.getvalue())
        self.assertIn("30 ms  +QD 000000", output.getvalue())

    def test_2wicc_uses_backend_baud_rate(self):
        with patch("game_automation.execute_schedule") as execute:
            result = main(["0,A", "--backend", "2wicc"])

        self.assertEqual(result, 0)
        self.assertEqual(execute.call_args.args[2], 460800)

    def test_arduino_dry_run(self):
        output = io.StringIO()

        with redirect_stdout(output):
            result = main(["0,A,30", "--backend", "arduino", "--dry-run"])

        self.assertEqual(result, 0)
        self.assertIn("0 ms  00 04 08 80 80 80 80 00", output.getvalue())
        self.assertIn("30 ms  00 00 08 80 80 80 80 00", output.getvalue())

    def test_arduino_uses_backend_baud_rate(self):
        with patch("game_automation.execute_schedule") as execute:
            result = main(["0,A", "--backend", "arduino"])

        self.assertEqual(result, 0)
        self.assertEqual(execute.call_args.args[2], 9600)

    def test_invalid_entry_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "format"):
            parse_sequence("0")

    def test_overlapping_dpad_directions_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "overlapping D-pad"):
            build_schedule(parse_sequence("0,UP,100 50,LEFT,100"))


if __name__ == "__main__":
    unittest.main()
