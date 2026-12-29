"""Offline regressions for the conversation gate and single-request delivery."""

import base64
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "factory-factory/examples/workflow-patterns"))
import demo
import image_api


class WorkflowPatterns(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        runs = patch.object(demo, "RUNS", self.root / "mixed")
        runs.start()
        self.addCleanup(runs.stop)

    def test_pending_wrong_version_approval_and_edited_composition(self):
        path = demo.new_run(demo.TOPIC, "portrait", "mock", image_api.DEFAULT_MODEL, b"# Draft")
        record, _ = demo.read_run(path)
        with patch.object(demo, "run_chainq") as chainq:
            with self.assertRaisesRegex(image_api.Stopped, "等待"):
                demo.resume(path)
            with self.assertRaisesRegex(image_api.Stopped, "精確"):
                demo.approve(path, f"核准 {path.name} wrong")
            chainq.assert_not_called()
        with contextlib.redirect_stdout(io.StringIO()):
            demo.approve(path, demo.approval_text(record))
        self.assertFalse((path / "main-visual.json").exists())
        self.assertFalse((path / "main-visual.png").exists())
        (path / "composition.md").write_text("# Edited")
        with patch.object(demo, "run_chainq") as chainq:
            with self.assertRaisesRegex(image_api.Stopped, "已修改"):
                demo.resume(path)
            chainq.assert_not_called()

    def test_missing_key_leaves_no_submission(self):
        path = self.root / "image.png"
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}), patch.object(image_api, "request_png") as request:
            with self.assertRaisesRegex(image_api.Stopped, "未送出"):
                image_api.image_result(path, "1024x1536", "live", image_api.DEFAULT_MODEL, prompt="fixture")
            request.assert_not_called()
        self.assertFalse(path.with_suffix(".json").exists())

    def test_unknown_submission_is_never_sent_again_and_recovers_original(self):
        path = self.root / "image.png"
        model = image_api.DEFAULT_MODEL
        size = "1024x1536"
        png = image_api.fixture_png(size)
        with patch.dict(os.environ, {"OPENAI_API_KEY": "synthetic"}), patch.object(
            image_api, "request_png", side_effect=image_api.Stopped("unknown")
        ) as request:
            with self.assertRaisesRegex(image_api.Stopped, "unknown"):
                image_api.image_result(path, size, "live", model, prompt="fixture")
            self.assertEqual(json.loads(path.with_suffix(".json").read_text())["status"], "submitted")
            self.assertFalse(path.exists())
            with self.assertRaisesRegex(image_api.Stopped, "結果不明"):
                image_api.image_result(path, size, "live", model, prompt="fixture")
            with self.assertRaisesRegex(image_api.Stopped, "尺寸"):
                image_api.image_result(path, size, "live", model, recovered=image_api.fixture_png("1024x1024"))
            image_api.image_result(path, size, "live", model, recovered=png)
            original_mtime = path.stat().st_mtime_ns
            image_api.image_result(path, size, "live", model, prompt="fixture")
            self.assertEqual(path.stat().st_mtime_ns, original_mtime)
            request.assert_called_once()
        self.assertEqual(path.read_bytes(), png)

    def test_saved_png_completes_journal_after_interruption(self):
        path = self.root / "image.png"
        model = image_api.DEFAULT_MODEL
        size = "1024x1024"
        png = image_api.fixture_png(size)
        image_api.write_bytes(path, png)
        image_api.write_json(path.with_suffix(".json"), {
            "status": "submitted", "size": size, "mode": "mock", "model": model,
        })
        self.assertEqual(image_api.image_result(path, size, "mock", model), path)
        journal = json.loads(path.with_suffix(".json").read_text())
        self.assertEqual(journal["status"], "complete")
        self.assertEqual(journal["sha256"], image_api.sha256(png))

    def test_image_post_contract(self):
        response = {"data": [{"b64_json": base64.b64encode(b"fixture").decode()}]}
        with patch("urllib.request.OpenerDirector.open", return_value=io.BytesIO(json.dumps(response).encode())) as send:
            self.assertEqual(image_api.request_png("fixture", "1024x1024", "override", "synthetic"), b"fixture")
        request = send.call_args.args[0]
        self.assertEqual(request.full_url, image_api.IMAGE_URL)
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(json.loads(request.data), {
            "prompt": "fixture", "model": "override", "size": "1024x1024", "n": 1, "output_format": "png",
        })

    def test_codex_receives_image_flag_without_image_api_key(self):
        image = self.root / "scene.png"
        image.write_bytes(image_api.fixture_png("1024x1024"))

        def fake_cli(cmd, **options):
            output = Path(cmd[cmd.index("--output-last-message") + 1])
            self.assertEqual(Path(cmd[cmd.index("--image") + 1]).read_bytes(), image.read_bytes())
            self.assertNotIn("OPENAI_API_KEY", options["env"])
            self.assertEqual(options["input"], "scene prompt")
            output.write_text("saw fixture")
            return type("Result", (), {"returncode": 0})()

        with patch.dict(os.environ, {"OPENAI_API_KEY": "synthetic"}), patch(
            "subprocess.run", side_effect=fake_cli
        ):
            self.assertEqual(demo.codex_text("scene prompt", image), "saw fixture")


if __name__ == "__main__":
    unittest.main(verbosity=2)
