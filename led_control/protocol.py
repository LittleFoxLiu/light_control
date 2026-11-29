"""Pure Pro+ packet encoding and reply identification, recovered from the APK."""

from Crypto.Cipher import AES

KEY = bytes.fromhex("32672f7974ad43451d9c6c894a0e8764")


def decode_command(payload):
    """Decrypt a single 16-byte protocol frame."""
    return AES.new(KEY, AES.MODE_ECB).decrypt(bytes(payload))


def encrypt_command(data):
    if len(data) > 16:
        raise ValueError("Command exceeds one AES block.")
    return AES.new(KEY, AES.MODE_ECB).encrypt(bytes(data).ljust(16, b"\x00"))


def power_command(on):
    return encrypt_command(bytes([5]) + b"TURN" + bytes([int(on)]))


def color_command(rgb, effect=0, reverse=False, brightness=100, speed=80, second=None):
    second = rgb if second is None else second
    for color in (rgb, second):
        if len(color) != 3 or any(
            not isinstance(v, int) or not 0 <= v <= 255 for v in color
        ):
            raise ValueError("RGB values must be integers in 0..255.")
    if not 0 <= effect <= 9 or not 0 <= brightness <= 100 or not 0 <= speed <= 100:
        raise ValueError("Effect must be 0..9; brightness and speed must be 0..100.")
    # Match ColorConverter: the app's brightness slider scales RGB channels.
    scaled = [v * brightness // 100 for color in (rgb, second) for v in color]
    return encrypt_command(
        bytes([14]) + b"SGLS" + bytes([effect, int(reverse), 100, speed, *scaled, 0])
    )


def rhythm_command(mode, level):
    if not 0 <= mode <= 5 or not 1 <= level <= 100:
        raise ValueError("Music mode must be 0..5 and level 1..100.")
    return encrypt_command(bytes([2, mode, level]))


def version_command(firmware=False):
    return encrypt_command(bytes([3]) + b"VE" + bytes([int(firmware)]))


def reply_tag(payload):
    plain = AES.new(KEY, AES.MODE_ECB).decrypt(payload)
    if plain[1:5] == b"TURN":
        return b"TURNOK"
    if plain[1:5] == b"SGLS":
        return b"SGLSOK"
    if plain[:3] == bytes([3]) + b"VE":
        return b"V1" if plain[3] else b"V0"
    return None
