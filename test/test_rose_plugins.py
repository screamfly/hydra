"""The original Rose's plugins are disabled next to Hydra's, never deleted."""
import tempfile
import unittest
from pathlib import Path

from utils.integration import pengu_loader


class DisableRosePluginsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.bundled = root / "bundled"
        self.runtime = root / "runtime"
        for name in ("HYDRA-UI", "HYDRA-SkinMonitor"):
            (self.bundled / "plugins" / name).mkdir(parents=True)
            (self.bundled / "plugins" / name / "index.js").write_text("// hydra")
            (self.runtime / "plugins" / name).mkdir(parents=True)
            (self.runtime / "plugins" / name / "index.js").write_text("// hydra")

    def tearDown(self):
        self._tmp.cleanup()

    def _rose(self, name, entry="index.js"):
        folder = self.runtime / "plugins" / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / entry).write_text("// rose")
        return folder

    def test_rose_copies_of_hydra_plugins_are_disabled(self):
        ui = self._rose("ROSE-UI")
        monitor = self._rose("ROSE-SkinMonitor")
        disabled = pengu_loader._disable_rose_plugins(self.runtime, self.bundled)
        self.assertEqual(sorted(disabled), ["ROSE-SkinMonitor", "ROSE-UI"])
        for folder in (ui, monitor):
            self.assertFalse((folder / "index.js").exists())
            self.assertEqual((folder / "index.js_").read_text(), "// rose")

    def test_hydra_plugins_stay_enabled(self):
        self._rose("ROSE-UI")
        pengu_loader._disable_rose_plugins(self.runtime, self.bundled)
        self.assertTrue((self.runtime / "plugins" / "HYDRA-UI" / "index.js").is_file())

    def test_other_plugins_are_left_alone(self):
        own = self._rose("Someone-Theme")
        unrelated = self._rose("ROSE-Extra")  # no HYDRA-Extra ships
        self.assertEqual(pengu_loader._disable_rose_plugins(self.runtime, self.bundled), [])
        self.assertTrue((own / "index.js").is_file())
        self.assertTrue((unrelated / "index.js").is_file())

    def test_already_disabled_is_a_no_op(self):
        ui = self._rose("ROSE-UI", entry="index.js_")
        self.assertEqual(pengu_loader._disable_rose_plugins(self.runtime, self.bundled), [])
        self.assertTrue((ui / "index.js_").is_file())

    def test_an_existing_disabled_copy_is_kept(self):
        ui = self._rose("ROSE-UI", entry="index.js_")
        (ui / "index.js_").write_text("// original")
        (ui / "index.js").write_text("// stub")
        self.assertEqual(pengu_loader._disable_rose_plugins(self.runtime, self.bundled), ["ROSE-UI"])
        self.assertFalse((ui / "index.js").exists())
        self.assertEqual((ui / "index.js_").read_text(), "// original")
        self.assertEqual((ui / "index.js.hydra-disabled").read_text(), "// stub")

    def test_missing_folders_do_not_raise(self):
        missing = Path(self._tmp.name) / "nowhere"
        self.assertEqual(pengu_loader._disable_rose_plugins(missing, missing), [])


if __name__ == "__main__":
    unittest.main()
