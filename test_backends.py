import unittest

import arduino_backend
from controller_state import ControllerState, NEUTRAL_STATE
import swicc_backend
import twicc_backend


def state(*buttons):
    return ControllerState.from_buttons(buttons)


class ArduinoBackendTests(unittest.TestCase):
    def test_documented_neutral_and_a_frames(self):
        self.assertEqual(
            arduino_backend.state_command(NEUTRAL_STATE),
            bytes.fromhex("00 00 08 80 80 80 80 00"),
        )
        self.assertEqual(
            arduino_backend.state_command(state("A")),
            bytes.fromhex("00 04 08 80 80 80 80 00"),
        )

    def test_documented_plus_and_b_frame(self):
        self.assertEqual(
            arduino_backend.state_command(state("PLUS", "B")),
            bytes.fromhex("02 02 08 80 80 80 80 00"),
        )

    def test_combined_buttons_and_dpad(self):
        self.assertEqual(
            arduino_backend.state_command(state("MINUS", "HOME", "A", "R", "UP_RIGHT")),
            bytes.fromhex("11 24 01 80 80 80 80 00"),
        )

    def test_initialization_and_display(self):
        neutral = bytes.fromhex("00 00 08 80 80 80 80 00")
        self.assertEqual(arduino_backend.initialization_commands(NEUTRAL_STATE), (neutral,))
        self.assertEqual(
            arduino_backend.format_command(neutral),
            "00 00 08 80 80 80 80 00",
        )


class SwiCCBackendTests(unittest.TestCase):
    def test_commands(self):
        self.assertEqual(swicc_backend.state_command(state("A")), b"+IMM 000408\n")
        self.assertEqual(
            swicc_backend.initialization_commands(NEUTRAL_STATE),
            (b"+IMM 000008\n",),
        )

    def test_combined_state(self):
        self.assertEqual(
            swicc_backend.encode_state(state("PLUS", "ZR", "UP_LEFT")),
            "028007",
        )


class TwoWiCCBackendTests(unittest.TestCase):
    def test_documented_a_and_neutral_states(self):
        self.assertEqual(twicc_backend.state_command(state("A")), b"+QD 080000\n")
        self.assertEqual(twicc_backend.state_command(NEUTRAL_STATE), b"+QD 000000\n")

    def test_all_supported_button_bits(self):
        self.assertEqual(
            twicc_backend.encode_state(
                state(
                    "Y", "B", "A", "X", "L", "R", "ZL", "ZR",
                    "MINUS", "PLUS", "LS", "RS", "HOME", "CAPTURE",
                )
            ),
            "CF3FC0",
        )

    def test_dpad_diagonal(self):
        self.assertEqual(twicc_backend.state_command(state("UP_RIGHT")), b"+QD 000006\n")

    def test_initializes_real_time_mode_and_neutral_state(self):
        self.assertEqual(
            twicc_backend.initialization_commands(NEUTRAL_STATE),
            (b"+SPM RT\n", b"+QD 000000\n"),
        )


if __name__ == "__main__":
    unittest.main()
