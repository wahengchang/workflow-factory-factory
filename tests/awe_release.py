"""Offline release regressions for PNG validation and the PR B image boundary."""

import base64
import io
import json
import os
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

KIT = Path(__file__).resolve().parents[1] / "factory-factory/examples/awe"
sys.path.insert(0, str(KIT))

import image_api
import step
import trial
from image_api import ImageError, mock_image, openai_image, verify_png
from local import TrialError, digest, read_json, save_json


def replace_idat(data, change):
    offset = 8
    while data[offset + 4:offset + 8] != b"IDAT":
        offset += struct.unpack_from(">I", data, offset)[0] + 12
    end = offset + 8 + struct.unpack_from(">I", data, offset)[0]
    chunk = b"IDAT" + change(data[offset + 8:end])
    return (data[:offset] + struct.pack(">I", len(chunk) - 4) + chunk
            + struct.pack(">I", zlib.crc32(chunk)) + data[end + 4:])


class Images(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.square = mock_image("synthetic square", "1024x1024")
        self.portrait = mock_image("synthetic portrait", "1024x1536")
        self.invalid = {
            "wrong_size": self.portrait,
            "bad_pixels": replace_idat(self.square, lambda data: b"broken zlib" + data[11:]),
            "missing_zlib_trailer": replace_idat(self.square, lambda data: data[:-4]),
            "zlib_checksum": replace_idat(self.square, lambda data: data[:-1] + bytes([data[-1] ^ 1])),
            "truncated_file": self.square[:-12],
        }

    def state(self, status):
        return {
            "run_id": "synthetic", "flow": "hybrid", "status": status,
            "composition_sha256": digest(b"composition\n"), "size": "1024x1024",
            "model": "gpt-image-2.6-sunburst", "mock_image": False,
            "approval": {"composition_sha256": digest(b"composition\n")},
        }

    def transport(self, data):
        response = {"data": [{"b64_json": base64.b64encode(data).decode()}]}
        return io.BytesIO(json.dumps(response).encode())

    def test_fixtures_decode_and_invalid_images_fail(self):
        for fixture in sorted((KIT / "fixtures").glob("*.png")):
            size = fixture.name.split("-")[0]
            data = fixture.read_bytes()
            self.assertEqual(verify_png(data, size), digest(data))
        for name, data in self.invalid.items():
            with self.subTest(name=name), self.assertRaises(ImageError):
                verify_png(data, "1024x1024")

    def test_http_checks_the_response_before_returning(self):
        for name, data in {"valid": self.square, **self.invalid}.items():
            with self.subTest(name=name), patch.object(image_api.urllib.request, "build_opener") as factory:
                call = factory.return_value.open
                call.return_value = self.transport(data)
                args = ("fixture prompt", "override-model", "1024x1024", "fixture-key")
                if name == "valid":
                    self.assertEqual(openai_image(*args), self.square)
                else:
                    with self.assertRaises(ImageError):
                        openai_image(*args)
                call.assert_called_once()
                request = call.call_args.args[0]
                self.assertEqual(request.full_url, "https://api.openai.com/v1/images/generations")
                self.assertEqual(request.get_method(), "POST")
                self.assertEqual(json.loads(request.data), {
                    "model": "override-model", "prompt": "fixture prompt",
                    "size": "1024x1024", "output_format": "png", "n": 1,
                })

    def test_pr_approval_and_unknown_image_do_not_create_or_replace_artifacts(self):
        root = self.root
        (root / "composition.md").write_bytes(b"composition\n")
        state = self.state("awaiting")
        save_json(root / "trial.json", state)
        output = root / "visual.png"
        journal = root / "image-request.json"
        with patch.object(image_api.urllib.request, "build_opener") as factory:
            call = factory.return_value.open
            call.return_value = self.transport(self.invalid["bad_pixels"])
            with self.assertRaisesRegex(TrialError, "先核准"):
                step.render(root, "square", "prompt")
            factory.assert_not_called()
            self.assertFalse(journal.exists())

            state["status"] = "approved"
            save_json(root / "trial.json", state)
            with self.assertRaisesRegex(TrialError, "尺寸"):
                step.render(root, "portrait", "prompt")
            with patch.dict(os.environ, {}, clear=True), self.assertRaisesRegex(TrialError, "OPENAI_API_KEY"):
                step.render(root, "square", "prompt")
            factory.assert_not_called()
            self.assertFalse(journal.exists())

            with patch.dict(os.environ, {"OPENAI_API_KEY": "fixture-key"}, clear=True):
                with self.assertRaises(ImageError):
                    step.render(root, "square", "prompt")
                self.assertTrue(journal.is_file())
                self.assertFalse(output.exists())
                self.assertNotEqual(read_json(root / "trial.json")["status"], "done")
                with self.assertRaisesRegex(TrialError, "結果不明"):
                    step.render(root, "square", "prompt")
            call.assert_called_once()

        source = root / "recovered.png"
        for name, data in self.invalid.items():
            with self.subTest(name=name):
                source.write_bytes(data)
                with self.assertRaises(ImageError):
                    trial.recover(root, state, source)
                self.assertFalse(output.exists())
                self.assertEqual(read_json(root / "trial.json")["status"], "approved")
        source.write_bytes(self.square)
        trial.recover(root, state, source)
        self.assertEqual(read_json(root / "trial.json")["status"], "done")
        original = (output.read_bytes(), output.stat().st_mtime_ns)
        with self.assertRaises(TrialError):
            trial.recover(root, state, source)
        with patch.object(trial, "github") as github:
            trial.resume(root, state)
            github.assert_not_called()
        self.assertEqual((output.read_bytes(), output.stat().st_mtime_ns), original)


if __name__ == "__main__":
    unittest.main()
