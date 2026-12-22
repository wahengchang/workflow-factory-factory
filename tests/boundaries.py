"""Offline regression cases for lesson provenance and release boundaries."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]


class Boundaries(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.kit = self.root / "factory-factory"
        for name in ("operations", "factory-factory"):
            shutil.copytree(SOURCE / name, self.root / name,
                            ignore=shutil.ignore_patterns("work", "background", "__pycache__"))
        placeholder = Path("background/放資料在這裡.md")
        (self.kit / "background").mkdir()
        shutil.copyfile(SOURCE / "factory-factory" / placeholder, self.kit / placeholder)
        shutil.copyfile(SOURCE / "VERSION", self.root / "VERSION")
        self.version = (self.root / "VERSION").read_text().strip()
        self.factory = self.kit / "factory.py"
        self.ops = self.root / "operations/ops.py"
        self.release = self.root / "operations/release.py"
        self.work = self.kit / "work/demo"
        self.call(self.factory, "init", "demo")

    def call(self, *args, code=0):
        result = subprocess.run([sys.executable, "-B", *args], text=True, capture_output=True)
        self.assertEqual(result.returncode, code, result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result.stdout.strip()

    def test_confirmation_requires_installed_version(self):
        draft = Path(self.call(self.factory, "note", "demo", "n1"))
        data = json.loads(draft.read_text())
        data.update(kind="confirmation", key="test", version="999.0.0",
                    observed="fixture", decision="test", result="pass", next_test="repeat")
        draft.write_text(json.dumps(data))
        self.call(self.factory, "record", "demo", "n1", code=1)
        self.assertTrue(draft.exists())
        self.assertFalse((self.work / "learning/notes/n1.json").exists())
        # Ordinary observations can still be archived after an upgrade.
        data["kind"] = "friction"
        draft.write_text(json.dumps(data))
        self.call(self.factory, "record", "demo", "n1")

    def test_invalid_notes_folder_is_reported(self):
        self.call(self.ops, "register", "demo", self.work, self.version)
        (self.work / "learning").mkdir()
        (self.work / "learning/notes").write_text("not a directory")
        report = json.loads(self.call(self.ops, "scan", code=2))
        self.assertIn("demo", report["errors"])

    def test_release_requires_matching_versions(self):
        self.call(self.ops, "register", "demo", self.work, self.version)
        notes = self.work / "learning/notes"
        notes.mkdir(parents=True)
        (notes / "a.json").write_text(json.dumps(dict(
            ref="a", stage="interview", kind="friction", version=self.version,
            key="demo", at="2026-01-01T00:00:00+00:00")))
        fid = json.loads(self.call(self.ops, "scan"))["findings"][0]["id"]
        proof = self.root / ".local/proof"
        proof.mkdir()
        (proof / "sample.md").write_text("synthetic fixture")
        for step in ("proposed", "reproduced", "tested"):
            self.call(self.ops, "move", fid, step, "sample")
        (self.kit / "VERSION").write_text("999.0.0")
        self.call(self.ops, "move", fid, "released", "sample", code=1)
        self.assertEqual(json.loads(self.call(self.ops, "show", fid))["finding"]["status"], "tested")

    def test_plan_refuses_private_or_linked_entries(self):
        (self.kit / "alias").symlink_to(self.kit / "work", target_is_directory=True)
        for name in ("background/sample.txt", "./work/demo/state.json", "alias/demo/state.json",
                     ".git/config", ".env", "WORK/demo/state.json"):
            with self.subTest(name=name):
                (self.kit / ".factory-manifest.json").write_text(json.dumps(
                    dict(version=self.version, files={name: "0" * 64})))
                self.call(self.release, "plan", self.kit, code=1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
