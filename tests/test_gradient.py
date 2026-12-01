"""Spatial Gradient uploads a palette instead of the APK's rotating SGLS/7."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

from led_control.controller import LightController
from led_control.models import LightSettings
from led_control.palette import PALETTE_CHAR, gradient_colors
from led_control.protocol import decode_command, power_command
from led_control.storage import SettingsStore
from tests.fakes import FakeLight, FakeMusic

RED, BLUE = (255, 0, 0), (0, 0, 255)
EXPECTED = ((255, 0, 0), (213, 0, 43), (170, 0, 85), (128, 0, 128),
            (85, 0, 170), (43, 0, 213), (0, 0, 255))


def uploaded_colors(light):
    data = b''.join(packet[2:packet[0]+1] for char, packet in light.writes if char == PALETTE_CHAR)
    return tuple(tuple(data[i:i+3]) for i in range(0, len(data), 3))


class GradientTests(unittest.IsolatedAsyncioTestCase):
    def test_interpolation_endpoints_midpoint_and_reverse(self):
        self.assertEqual(gradient_colors(RED, BLUE), EXPECTED)
        self.assertEqual(gradient_colors(RED, BLUE, True), EXPECTED[::-1])
        self.assertEqual(gradient_colors(RED, RED), (RED,) * 7)

    async def test_gradient_uploads_seven_colors_and_preserves_saved_chunks(self):
        light = FakeLight()
        controller = LightController(AsyncMock(return_value=light), FakeMusic(), initial=LightSettings(power=True))
        zones = controller.settings.zones
        result = await controller.apply({'mode': 'motion', 'effect': 7, 'color': RED, 'second': BLUE, 'brightness': 50})
        self.assertEqual(decode_command(light.writes[0][1]).hex(), '094d554c540000645007000000000000')
        self.assertEqual(uploaded_colors(light), tuple(tuple(v // 2 for v in color) for color in EXPECTED))
        self.assertEqual(controller.settings.zones, zones)
        self.assertIn('Gradient applied', result['feedback'])
        self.assertEqual(len(light.writes), 3)
        self.assertEqual(light.command_feedback.listeners, set())
        await controller.close()

    async def test_reverse_changes_palette_order_and_rotate_keeps_native_command(self):
        light = FakeLight()
        controller = LightController(AsyncMock(return_value=light), FakeMusic(), initial=LightSettings(power=True))
        await controller.apply({'mode': 'motion', 'effect': 7, 'color': RED, 'second': BLUE, 'brightness': 100, 'reverse': True})
        self.assertEqual(uploaded_colors(light), EXPECTED[::-1])
        light.writes.clear()
        await controller.apply({'effect': 1})
        self.assertEqual(len(light.writes), 1)
        plain = decode_command(light.writes[0][1])
        self.assertEqual(plain[1:7], b'SGLS'+bytes([1, 1]))
        await controller.close()

    async def test_rejection_does_not_save_a_successful_gradient_state(self):
        light = FakeLight(reject=True)
        before = LightSettings(power=True)
        controller = LightController(AsyncMock(return_value=light), FakeMusic(), initial=before)
        with self.assertRaisesRegex(RuntimeError, 'rejected'):
            await controller.apply({'mode': 'motion', 'effect': 7})
        self.assertEqual(controller.settings, before)
        self.assertEqual(len(light.writes), 1)
        await controller.close()

    async def test_saved_gradient_is_restored_without_sending_a_rotating_effect(self):
        with tempfile.TemporaryDirectory() as folder:
            store = SettingsStore(Path(folder)/'settings.json')
            saved = LightSettings(power=True, mode='motion', effect=7, color=RED, second=BLUE)
            store.save(saved)
            light = FakeLight()
            controller = LightController(AsyncMock(return_value=light), FakeMusic(), store=store)
            await controller.restore_saved_state()
            self.assertEqual(len(light.writes), 3)
            self.assertEqual(decode_command(light.writes[0][1])[1:5], b'MULT')
            self.assertNotIn(power_command(True), [packet for _, packet in light.writes])
            self.assertEqual(store.load(), saved)
            await controller.close()

    async def test_palette_is_ready_before_turning_on(self):
        light = FakeLight()
        controller = LightController(AsyncMock(return_value=light), FakeMusic(),
                                     initial=LightSettings(mode='motion', effect=7))
        await controller.set_power(True)
        self.assertEqual(light.writes[-1][1], power_command(True))
        self.assertEqual(light.writes[-2][0], PALETTE_CHAR)
        self.assertEqual(len(light.writes), 4)
        await controller.close()
