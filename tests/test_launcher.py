"""Sign-in launching must remain silent and reuse an existing controller."""

import unittest
from unittest.mock import MagicMock, patch
import launch_web


class LauncherTests(unittest.TestCase):
    def run_launcher(self, open_browser):
        kernel = MagicMock()
        kernel.CreateMutexW.return_value = 1
        kernel.WaitForSingleObject.return_value = 0
        with patch.object(launch_web.ctypes, "WinDLL", return_value=kernel), patch.object(launch_web, "healthy", return_value=True), patch.object(launch_web.subprocess, "Popen") as spawn, patch.object(launch_web.webbrowser, "open") as browser:
            launch_web.launch(open_browser=open_browser)
            spawn.assert_not_called()
            kernel.ReleaseMutex.assert_called_once_with(1)
            kernel.CloseHandle.assert_called_once_with(1)
            if open_browser:
                browser.assert_called_once_with(launch_web.URL)
            else:
                browser.assert_not_called()

    def test_background_launch_reuses_server_without_browser(self):
        self.run_launcher(False)

    def test_desktop_launch_still_opens_browser(self):
        self.run_launcher(True)
