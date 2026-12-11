import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

TOOLS = Path(__file__).resolve().parents[1] / "config/hypr"


def load(name):
    spec = importlib.util.spec_from_file_location(name, TOOLS / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


performance = load("performance")
manager = load("task-manager")


class GamePlan(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        state = Path(work.name)
        self.enterContext(patch.object(performance, "STATE", state))
        self.enterContext(patch.object(performance, "PLAN", state / "plan.json"))
        self.enterContext(patch.dict(os.environ, HYPRLAND_INSTANCE_SIGNATURE="fixture"))
        self.refresh = self.enterContext(patch.object(performance, "refresh_desktop"))
        self.native = "balanced"
        self.enterContext(patch.object(performance, "profiles", return_value=["balanced", "performance"]))
        self.enterContext(patch.object(performance, "property_value", side_effect=lambda prop: self.native))
        self.enterContext(patch.object(performance, "set_profile", side_effect=lambda prop: setattr(self, "native", prop)))

    def test_restore_and_repeated_activation(self):
        performance.select_plan("game")
        performance.select_plan("game")
        self.assertEqual(self.native, "performance")
        performance.select_plan("restore")
        self.assertEqual(self.native, "balanced")
        self.assertFalse(performance.PLAN.exists())

    def test_preserve_profile_selected_by_another_client(self):
        performance.select_plan("game")
        self.native = "power-saver"
        performance.select_plan("restore")
        self.assertEqual(self.native, "power-saver")

    def test_rollback_on_compositor_failure(self):
        self.refresh.side_effect = RuntimeError("unavailable")
        with self.assertRaises(RuntimeError):
            performance.select_plan("game")
        self.assertFalse(performance.PLAN.exists())
        self.assertEqual(self.native, "balanced")

    def test_no_hardware_profile(self):
        with patch.object(performance, "profiles", return_value=[]):
            self.assertIn("desktop settings only", performance.select_plan("game"))
            performance.select_plan("restore")
        self.assertEqual(self.native, "balanced")

    def test_cache_request_is_bounded(self):
        with tempfile.TemporaryDirectory() as temp:
            group = Path(temp)
            (group / "memory.stat").write_text("inactive_file 2097152\n")
            performance.reclaim(group)
            self.assertEqual((group / "memory.reclaim").read_text(), "1048576 swappiness=0\n")
            (group / "memory.stat").write_text("inactive_file 2147483648\n")
            performance.reclaim(group)
            self.assertEqual((group / "memory.reclaim").read_text(), "268435456 swappiness=0\n")


class ProcessActions(unittest.TestCase):
    def test_end_only_original_process(self):
        with subprocess.Popen(["sleep", "10"]) as child:
            try:
                task = manager.read_task(Path("/proc", str(child.pid)))
                task.start += 1
                with self.assertRaises(ValueError):
                    manager.end_task(task)
                self.assertIsNone(child.poll())
                task.start -= 1
                manager.end_task(task)
                self.assertEqual(child.wait(timeout=2), -15)
            finally:
                child.terminate()
