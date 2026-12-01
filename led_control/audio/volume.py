"""Read Windows speaker volume and compensate the analysis signal; never change volume."""

import ctypes as c
import math
import sys
from uuid import UUID


MAX_COMPENSATION_DB = 80.0


def compensation_gain(level_db, maximum_db=0.0, *, muted=False, silent=False):
    """Undo endpoint attenuation relative to its maximum, using amplitude dB."""
    if muted or silent or not all(math.isfinite(value) for value in (level_db, maximum_db)):
        return 0.0
    difference = max(0.0, min(MAX_COMPENSATION_DB, maximum_db - level_db))
    return 10.0 ** (difference / 20.0)


def normalize_playback(samples, level_db, maximum_db=0.0, *, muted=False, silent=False):
    import numpy as np
    return np.asarray(samples) * compensation_gain(level_db, maximum_db, muted=muted, silent=silent)


class SpeakerVolume:
    """Read-only Core Audio endpoint on the capture thread, for its exact device ID."""

    def __init__(self, device_id):
        if sys.platform != "win32":
            raise RuntimeError("Speaker volume compensation requires Windows.")
        self.objects = []
        self.initialized = False
        self.ole = c.WinDLL("ole32")
        self.ole.CoInitializeEx.argtypes = [c.c_void_p, c.c_ulong]
        self.ole.CoInitializeEx.restype = c.c_long
        self.ole.CoUninitialize.argtypes = []
        self.ole.CoUninitialize.restype = None
        result = self.ole.CoInitializeEx(None, 0)
        if result >= 0:
            self.initialized = True
        elif result & 0xffffffff != 0x80010106:  # Existing COM apartment is usable.
            raise OSError(f"COM initialization failed: {result & 0xffffffff:08x}")
        try:
            enum = c.c_void_p()
            cls = self.guid("bcde0395-e52f-467c-8e3d-c4579291692e")
            iid = self.guid("a95664d2-9614-4f35-a746-de8db63617e6")
            self.ole.CoCreateInstance.argtypes = [c.c_void_p,c.c_void_p,c.c_ulong,c.c_void_p,c.POINTER(c.c_void_p)]
            self.ole.CoCreateInstance.restype = c.c_long
            self.check(self.ole.CoCreateInstance(c.byref(cls),None,23,c.byref(iid),c.byref(enum)))
            self.objects.append(enum)
            device = c.c_void_p()
            self.call(enum,5,[c.c_wchar_p,c.POINTER(c.c_void_p)],device_id,c.byref(device))
            self.objects.append(device)
            volume = c.c_void_p()
            iid = self.guid("5cdf2c82-841e-4546-9722-0cf74078229a")
            self.call(device,3,[c.c_void_p,c.c_ulong,c.c_void_p,c.POINTER(c.c_void_p)],c.byref(iid),23,None,c.byref(volume))
            self.objects.append(volume)
            self.volume = volume
            minimum, maximum, increment = c.c_float(), c.c_float(), c.c_float()
            self.call(volume,20,[c.POINTER(c.c_float)]*3,c.byref(minimum),c.byref(maximum),c.byref(increment))
            self.minimum_db, self.maximum_db = minimum.value, maximum.value
        except BaseException:
            self.close()
            raise

    @staticmethod
    def guid(value):
        return (c.c_ubyte*16).from_buffer_copy(UUID(value).bytes_le)

    @staticmethod
    def check(result):
        if result < 0:
            raise OSError(f"Cannot read speaker volume: {result & 0xffffffff:08x}")

    @classmethod
    def call(cls, pointer, index, types, *args):
        table = c.cast(pointer,c.POINTER(c.POINTER(c.c_void_p))).contents
        function = c.WINFUNCTYPE(c.c_long,c.c_void_p,*types)(table[index])
        cls.check(function(pointer,*args))

    def read(self):
        """Return current dB, maximum dB, mute and zero-slider status (read-only)."""
        level_db, scalar, muted = c.c_float(), c.c_float(), c.c_int()
        self.call(self.volume,8,[c.POINTER(c.c_float)],c.byref(level_db))
        self.call(self.volume,9,[c.POINTER(c.c_float)],c.byref(scalar))
        self.call(self.volume,15,[c.POINTER(c.c_int)],c.byref(muted))
        return float(level_db.value), float(self.maximum_db), bool(muted.value), scalar.value <= 0.0

    def close(self):
        for pointer in reversed(self.objects):
            self.call(pointer,2,[])
        self.objects.clear()
        if self.initialized:
            self.ole.CoUninitialize()
            self.initialized = False

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
