"""Simulated light/music objects shared by core and HTTP tests."""

from types import SimpleNamespace
from led_control.bluetooth import Feedback
from led_control.protocol import decode_command, encrypt_command
from led_control.palette import PALETTE_CHAR


class FakeMusic:
    running = False
    mode = 0
    gain = 5
    last_amplitude = 1
    device_id = None

    async def stop(self):
        self.running = False

    async def start(self, client, mode=0):
        self.running = True
        self.mode = mode


class FakeLight:
    def __init__(self, reject=False):
        self.is_connected = True
        self.writes = []
        self.reject = reject
        self.palette_count = 0
        self.services = SimpleNamespace(
            get_characteristic=lambda key: SimpleNamespace(
                properties=["write", "write-without-response"]
            )
        )
        self.command_feedback = Feedback()
        self.command_feedback.subscribed = True

    async def disconnect(self):
        self.is_connected = False

    async def write_gatt_char(self, char, data, response=False):
        self.writes.append((char, data))
        if char == PALETTE_CHAR:
            final = (data[1] + 1) * 18 >= self.palette_count * 3
            tag = b"MULTCPOK" if final else b"MULTREOK"
        else:
            plain = decode_command(data)
            if plain[1:5] == b"MULT":
                self.palette_count = plain[9]
                tag = b"ERROR" if self.reject else b"MULTOK"
            elif plain[1:5] == b"TURN":
                tag = b"TURNOK"
            else:
                tag = b"SGLSOK"
        self.command_feedback.received(None, encrypt_command(bytes([len(tag)]) + tag))
