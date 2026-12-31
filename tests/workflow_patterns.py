"""Offline regressions for the conversation gate and single-request delivery."""

import base64
import contextlib
import io
import json
import os
import struct
import sys
import zlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "factory-factory/examples/workflow-patterns"))
import delivery
import demo
import image_api


def replace_idat(png, replace):
    offset = 8
    while offset + 12 <= len(png):
        length, kind = struct.unpack_from(">I4s", png, offset)
        end = offset + 12 + length
        if kind == b"IDAT":
            pixels = replace(png[offset + 8:end - 4])
            chunk = b"IDAT" + pixels
            return (
                png[:offset] + struct.pack(">I", len(pixels)) + chunk
                + struct.pack(">I", zlib.crc32(chunk)) + png[end:]
            )
        offset = end
    raise AssertionError("missing IDAT in synthetic fixture")


class WorkflowPatterns(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        runs = patch.object(demo, "RUNS", self.root / "mixed")
        runs.start()
        self.addCleanup(runs.stop)

    def test_pending_wrong_version_approval_and_edited_composition(self):
        path = demo.new_run(demo.TOPIC, "portrait", "mock", image_api.DEFAULT_IMAGE_MODEL, b"# Draft")
        record, _ = demo.read_run(path)
        with patch.object(demo, "run_chainq") as chainq:
            with self.assertRaisesRegex(delivery.Stopped, "等待"):
                demo.resume(path)
            with self.assertRaisesRegex(delivery.Stopped, "版本"):
                demo.approve(path, "wrong", "這版可以，出圖吧")
            chainq.assert_not_called()
        with contextlib.redirect_stdout(io.StringIO()):
            demo.approve(path, record["version"], "這版可以，出圖吧")
        receipt = json.loads((path / "approval.json").read_text())
        self.assertEqual((receipt["run_id"], receipt["version"]), (path.name, record["version"]))
        self.assertEqual(receipt["reply"], "這版可以，出圖吧")
        self.assertFalse((path / "main-visual.json").exists())
        self.assertFalse((path / "main-visual.png").exists())
        (path / "composition.md").write_text("# Edited")
        with patch.object(demo, "run_chainq") as chainq:
            with self.assertRaisesRegex(delivery.Stopped, "已修改"):
                demo.resume(path)
            chainq.assert_not_called()

    def test_show_omits_token_and_accepts_legacy_receipt(self):
        path = demo.new_run(demo.TOPIC, "square", "mock", image_api.DEFAULT_IMAGE_MODEL, b"# Draft")
        record, _ = demo.read_run(path)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            demo.public_status(path, detailed=True)
        self.assertNotIn("expected_reply", json.loads(output.getvalue()))
        delivery.write_json(path / "approval.json", {
            "reply": f'核准 {path.name} {record["version"]}', "source": "conversation_fixture",
        })
        demo.require_approval(path, record)

    def test_missing_key_leaves_no_submission(self):
        path = self.root / "image.png"
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}), patch.object(delivery, "openai_image") as request:
            with self.assertRaisesRegex(delivery.Stopped, "未送出"):
                delivery.image_result(path, "1024x1536", "live", image_api.DEFAULT_IMAGE_MODEL, prompt="fixture")
            request.assert_not_called()
        self.assertFalse(path.with_suffix(".json").exists())

    def test_unknown_submission_is_never_sent_again_and_recovers_original(self):
        path = self.root / "image.png"
        model = image_api.DEFAULT_IMAGE_MODEL
        size = "1024x1536"
        png = image_api.mock_image("fixture", size)
        with patch.dict(os.environ, {"OPENAI_API_KEY": "synthetic"}), patch.object(
            delivery, "openai_image", side_effect=image_api.ImageError("unknown")
        ) as request:
            with self.assertRaisesRegex(image_api.ImageError, "unknown"):
                delivery.image_result(path, size, "live", model, prompt="fixture")
            self.assertEqual(json.loads(path.with_suffix(".json").read_text())["status"], "submitted")
            self.assertFalse(path.exists())
            with self.assertRaisesRegex(delivery.Stopped, "結果不明"):
                delivery.image_result(path, size, "live", model, prompt="fixture")
            with self.assertRaisesRegex(image_api.ImageError, "尺寸"):
                delivery.image_result(path, size, "live", model, recovered=image_api.mock_image("fixture", "1024x1024"))
            delivery.image_result(path, size, "live", model, recovered=png)
            original_mtime = path.stat().st_mtime_ns
            delivery.image_result(path, size, "live", model, prompt="fixture")
            self.assertEqual(path.stat().st_mtime_ns, original_mtime)
            request.assert_called_once()
        self.assertEqual(path.read_bytes(), png)

    def test_saved_png_completes_journal_after_interruption(self):
        path = self.root / "image.png"
        model = image_api.DEFAULT_IMAGE_MODEL
        size = "1024x1024"
        png = image_api.mock_image("fixture", size)
        delivery.write_bytes(path, png)
        delivery.write_json(path.with_suffix(".json"), {
            "status": "submitted", "size": size, "mode": "mock", "model": model,
        })
        self.assertEqual(delivery.image_result(path, size, "mock", model), path)
        journal = json.loads(path.with_suffix(".json").read_text())
        self.assertEqual(journal["status"], "complete")
        self.assertEqual(journal["sha256"], image_api.digest(png))

    def test_image_post_contract(self):
        png = image_api.mock_image("fixture", "1024x1024")
        response = {"data": [{"b64_json": base64.b64encode(png).decode()}]}
        with patch("urllib.request.OpenerDirector.open", return_value=io.BytesIO(json.dumps(response).encode())) as send:
            self.assertEqual(image_api.openai_image("fixture", "override", "1024x1024", "synthetic"), png)
        request = send.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.openai.com/v1/images/generations")
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(json.loads(request.data), {
            "prompt": "fixture", "model": "override", "size": "1024x1024", "n": 1, "output_format": "png",
        })

    def test_bad_http_png_and_bad_recovery_leave_submission_unresolved(self):
        path = self.root / "image.png"
        model = image_api.DEFAULT_IMAGE_MODEL
        size = "1024x1024"
        good = image_api.mock_image("fixture", size)
        bad = replace_idat(good, lambda pixels: b"!" + pixels[1:])
        truncated_idat = replace_idat(good, lambda pixels: pixels[:-4])
        response = {"data": [{"b64_json": base64.b64encode(bad).decode()}]}
        binding = {"run_id": "fixture", "version": "draft-1"}
        with patch.dict(os.environ, {"OPENAI_API_KEY": "synthetic"}), patch(
            "urllib.request.OpenerDirector.open", return_value=io.BytesIO(json.dumps(response).encode()),
        ) as send:
            with self.assertRaises(image_api.ImageError):
                delivery.image_result(path, size, "live", model, prompt="fixture", binding=binding)
            for broken in (good[:-9], truncated_idat, bad):
                with self.assertRaises(image_api.ImageError):
                    delivery.image_result(path, size, "live", model, recovered=broken, binding=binding)
                self.assertFalse(path.exists())
                journal = json.loads(path.with_suffix(".json").read_text())
                self.assertEqual(journal["status"], "submitted")
            with self.assertRaisesRegex(delivery.Stopped, "設定"):
                delivery.image_result(path, size, "live", model, recovered=good, binding={"version": "wrong"})
            with self.assertRaisesRegex(delivery.Stopped, "結果不明"):
                delivery.image_result(path, size, "live", model, prompt="fixture", binding=binding)
            delivery.image_result(path, size, "live", model, recovered=good, binding=binding)
            send.assert_called_once()
        self.assertEqual(path.read_bytes(), good)

    def test_incompatible_codex_stops_before_image(self):
        result = type("Result", (), {"returncode": 2})()
        with patch.object(demo, "awe_dir", return_value=self.root), patch.object(
            demo, "awe_input", return_value={"material": "fixture"},
        ), patch.dict(os.environ, {"FACTORY_WORKFLOW_MODE": "live"}), patch(
            "subprocess.run", return_value=result,
        ) as run, patch("sys.stdin", io.StringIO("scene")), patch.object(demo, "image_result") as image:
            with self.assertRaisesRegex(delivery.Stopped, "不支援"):
                demo.step("scene")
            image.assert_not_called()
            self.assertIn("--image", run.call_args.args[0])
            self.assertIn("--help", run.call_args.args[0])

    def test_codex_receives_image_flag_without_image_api_key(self):
        image = self.root / "scene.png"
        image.write_bytes(image_api.mock_image("fixture", "1024x1024"))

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
