"""Acknowledged upload of the APK's static multi-color palette (2..7 zones)."""

import asyncio
from .config import CHAR
from .protocol import encrypt_command

PALETTE_CHAR = "d44bc439-abfd-45a2-b575-92541612960a"


def gradient_colors(first, second, reverse=False):
    """Seven supported palette zones, including both chosen endpoint colors."""
    if any(len(rgb) != 3 or any(type(v) is not int or not 0 <= v <= 255 for v in rgb)
           for rgb in (first, second)):
        raise ValueError("Gradient colors need three RGB values in 0..255.")
    # Integer rounding matches Math.round in the website's seven-zone preview.
    colors = tuple(tuple((a * (6 - step) + b * step + 3) // 6
                         for a, b in zip(first, second)) for step in range(7))
    return colors[::-1] if reverse else colors


def palette_packets(colors, brightness=100):
    if not 2 <= len(colors) <= 7:
        raise ValueError("Choose 2 to 7 chunks.")
    if not 0 <= brightness <= 100:
        raise ValueError("Brightness must be 0..100.")
    if any(
        len(rgb) != 3 or any(type(v) is not int or not 0 <= v <= 255 for v in rgb)
        for rgb in colors
    ):
        raise ValueError("Each chunk needs three RGB values in 0..255.")
    header = encrypt_command(bytes([9]) + b"MULT" + bytes([0, 0, 100, 80, len(colors)]))
    raw = bytes(v * brightness // 100 for rgb in colors for v in rgb)
    chunks = []
    for index, offset in enumerate(range(0, len(raw), 18)):
        part = raw[offset : offset + 18]
        chunks.append((bytes([len(part) + 1, index]) + part).ljust(20, b"\x00"))
    return header, chunks


async def upload_palette(client, colors, brightness=100):
    feedback = client.command_feedback
    if not feedback.subscribed:
        raise RuntimeError("Chunks require notifications from the light.")
    data_char = client.services.get_characteristic(PALETTE_CHAR)
    if data_char is None:
        raise RuntimeError("This light has no palette upload channel.")
    header, packets = palette_packets(colors, brightness)
    messages = asyncio.Queue()
    callback = messages.put_nowait
    feedback.listeners.add(callback)

    async def wait_for(tag):
        async def receive():
            while True:
                plain = await messages.get()
                if b"ERROR" in plain:
                    raise RuntimeError("The light rejected the palette.")
                if tag in plain:
                    return

        await asyncio.wait_for(receive(), 3)

    async def write(char, packet):
        descriptor = client.services.get_characteristic(char)
        response = "write" in descriptor.properties
        if not response and "write-without-response" not in descriptor.properties:
            raise RuntimeError("Palette channel is not writable.")
        await asyncio.wait_for(
            client.write_gatt_char(char, packet, response=response), 5
        )

    try:
        await write(CHAR, header)
        await wait_for(b"MULTOK")
        for index, packet in enumerate(packets):
            await write(PALETTE_CHAR, packet)
            await wait_for(b"MULTCPOK" if index == len(packets) - 1 else b"MULTREOK")
        return "Chunks applied · light replied"
    except TimeoutError as error:
        raise RuntimeError(
            "Palette reply timed out; the light may have applied only part of the pattern."
        ) from error
    finally:
        feedback.listeners.discard(callback)
