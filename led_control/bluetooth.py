"""BLE connection lifecycle and command-feedback handling."""

import asyncio
from bleak import BleakClient
from .config import ADDRESS, CHAR, NOTIFY
from .protocol import decode_command, reply_tag, version_command


class Feedback:
    def __init__(self):
        self.pending = None
        self.listeners = set()
        self.echo = asyncio.Event()
        self.subscribed = False
        self.reply_kind = None

    def received(self, sender, data):
        raw = bytes(data)
        if len(raw) != 16:
            return
        plain = decode_command(raw)
        for listener in tuple(self.listeners):
            listener(plain)
        if self.pending is not None:
            tag = reply_tag(self.pending)
            if raw == self.pending:
                self.reply_kind = "echo"
                self.echo.set()
            elif tag and (
                bytes([len(tag)]) + tag in plain
                or (tag in (b"V0", b"V1") and plain[1:3] == tag)
            ):
                self.reply_kind = "protocol"
                self.echo.set()

    async def send(
        self,
        client,
        characteristic,
        payload,
        response=None,
        feedback_timeout=2,
        report=True,
    ):
        char = client.services.get_characteristic(characteristic)
        acknowledged = "write" in char.properties if response is None else response
        required = "write" if acknowledged else "write-without-response"
        if required not in char.properties:
            raise ValueError(f"Channel does not support {required}.")
        self.echo.clear()
        self.reply_kind = None
        self.pending = payload
        try:
            await asyncio.wait_for(
                client.write_gatt_char(characteristic, payload, response=acknowledged),
                10,
            )
            status = (
                "Bluetooth acknowledged; no command reply."
                if acknowledged
                else "Sent; receipt unconfirmed."
            )
            if self.subscribed:
                try:
                    await asyncio.wait_for(self.echo.wait(), feedback_timeout)
                    status = (
                        "Light replied."
                        if self.reply_kind == "protocol"
                        else "Light echoed the command."
                    )
                except TimeoutError:
                    pass
            if report:
                print(status)
            return status

        finally:
            self.pending = None


async def connect(characteristic=CHAR, response=None):
    for attempt in range(1, 4):
        client = BleakClient(
            ADDRESS, timeout=25, pair=False, winrt={"use_cached_services": False}
        )
        try:
            print(
                "Connecting..."
                if attempt == 1
                else f"Retrying connection ({attempt}/3)..."
            )
            await asyncio.wait_for(client.connect(), timeout=35)
            char = client.services.get_characteristic(characteristic)
            required = (
                "write"
                if (
                    response is True
                    or (
                        response is None
                        and char is not None
                        and "write" in char.properties
                    )
                )
                else "write-without-response"
            )
            if char is None or required not in char.properties:
                raise ValueError(
                    f"Control channel {characteristic} does not support {required}."
                )
            feedback = Feedback()
            client.command_feedback = feedback
            notify = client.services.get_characteristic(NOTIFY)
            if notify:
                try:
                    await client.start_notify(notify, feedback.received)
                    feedback.subscribed = True
                except Exception:
                    print("Feedback unavailable; commands can still be sent.")
            await feedback.send(
                client, characteristic, version_command(False), response, report=False
            )
            await asyncio.sleep(0.2)
            await feedback.send(
                client, characteristic, version_command(True), response, report=False
            )
            print("Connected.")
            return client
        except BaseException as error:
            try:
                await client.disconnect()
            except Exception:
                pass
            if not isinstance(error, Exception):
                raise
            print(f"Connection failed: {error}")
            if attempt == 3:
                raise
            await asyncio.sleep(2)
