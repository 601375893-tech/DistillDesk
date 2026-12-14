"""Launchers must not reuse a different app or another data directory."""
import importlib.util
import io
import json
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("local_workbench_launcher", Path(__file__).resolve().parents[1] / "scripts/launch.py")
launcher = importlib.util.module_from_spec(spec)
spec.loader.exec_module(launcher)

class LauncherIdentityTests(unittest.TestCase):
    def health(self, app, data_dir):
        body = io.BytesIO(json.dumps({"app": app, "data_dir": str(data_dir)}).encode())
        with patch.object(launcher.urllib.request, "urlopen", return_value=body):
            return launcher.healthy()

    def test_reuses_own_app_and_data(self):
        self.assertTrue(self.health(launcher.APP, launcher.ROOT / "data"))

    def test_rejects_other_app_on_same_port(self):
        self.assertFalse(self.health("other-workbench", launcher.ROOT / "data"))

    def test_rejects_same_app_with_other_database(self):
        self.assertFalse(self.health(launcher.APP, launcher.ROOT / "other-data"))

    def test_rejects_old_health_without_data_identity(self):
        body = io.BytesIO(json.dumps({"app": launcher.APP}).encode())
        with patch.object(launcher.urllib.request, "urlopen", return_value=body):
            self.assertFalse(launcher.healthy())
