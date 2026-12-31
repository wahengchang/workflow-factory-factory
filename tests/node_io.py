"""Run the packaged node I/O examples through the installed Chainq and AWE."""

import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class NodeIO(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chainq = shutil.which("chainq")
        if cls.chainq is None:
            raise RuntimeError("Install @wahengchang2023/chainq@1.0.0 and add chainq to PATH.")
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        root = Path(temp.name)
        archive = root / "kit.zip"
        subprocess.run(
            [sys.executable, "-B", str(ROOT / "operations/release.py"), "pack", str(archive)],
            check=True, capture_output=True, text=True, timeout=30,
        )
        with zipfile.ZipFile(archive) as kit:
            kit.extractall(root)
        cls.examples = root / "factory-factory/examples/node-io"

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        home = self.root / "home"
        home.mkdir()
        # Use the installed tools, without reading the caller's home or credentials.
        self.env = {
            "PATH": os.environ["PATH"],
            "HOME": str(home),
            "PYTHONUTF8": "1",
            "NO_COLOR": "1",
        }

    def copy_example(self, name, dest=None):
        return shutil.copytree(self.examples / name, self.root / (dest or name))

    def call(self, command, flow, *args, success=True):
        result = subprocess.run(
            [self.chainq, command, str(flow), *args],
            cwd=flow, env=self.env, text=True, encoding="utf-8", capture_output=True, timeout=30,
        )
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result.stdout.strip()

    def run_state(self, flow, success=True):
        self.call("run", flow, "--no-cache", success=success)
        return json.loads(self.call("show", flow, "--json"))

    def test_text_uses_both_previous_outputs(self):
        flow = self.copy_example("text")
        self.assertIn("3 prompt steps", self.call("check", flow))
        cases = (
            ((), "600 件"),
            (("--var", "brief=現貨有 25 件，另有 400 件預計第 7 週到貨，目前尚未確認收貨。促銷會在第 6 週開始。"),
             "25 件"),
            (("--var", "brief=現貨未知，另有 400 件預計第 7 週到貨，目前尚未確認收貨。促銷會在第 6 週開始。"),
             "待確認"),
        )
        for args, commit in cases:
            with self.subTest(commit=commit):
                self.call("run", flow, "--no-cache", *args)
                summary = self.call("show", flow, "1.1", "--raw")
                decision = self.call("show", flow, "1.2", "--raw")
                self.assertEqual(self.call("show", flow, "1.2", "--prompt"), summary)
                self.assertEqual(self.call("show", flow, "1.3", "--prompt"), decision)
                self.assertIn(f"可先承諾：{commit}", decision)
                self.assertIn("400 件，預計第 7 週到貨，待收貨確認後才納入", decision)
                self.assertEqual(self.call("show", flow, "1.3", "--raw"), f"# 門市促銷通知\n\n{decision}")

    def test_json_fields_and_saved_file(self):
        flow = self.copy_example("json-files")
        self.assertIn("3 prompt steps", self.call("check", flow))
        config_path = flow / "awe.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        inventory = config["input"]["inventory"]
        for on_hand, received, csv_commit, markdown_commit in (
            (600, False, "600", "600 件"), (None, False, "", "待確認"), (600, True, "1000", "1000 件"),
        ):
            with self.subTest(on_hand=on_hand, received=received):
                inventory.update(on_hand=on_hand, receipt_confirmed=received)
                config_path.write_text(json.dumps(config), encoding="utf-8")
                state = self.run_state(flow)
                self.assertEqual(state["status"], "COMPLETED")
                validated = json.loads(self.call("show", flow, "1.1", "--formatted"))
                self.assertEqual(validated, inventory)
                self.assertIs(type(validated["incoming"]), int)
                self.assertIs(type(validated["on_hand"]), type(on_hand))
                self.assertIs(validated["receipt_confirmed"], received)
                self.assertEqual(json.loads(self.call("show", flow, "1.2", "--prompt")), validated)

                run_dir = flow.resolve() / ".awe/runs" / state["runId"]
                saved_csv = Path(state["steps"]["1.2"]["files"]["availability"]["path"])
                self.assertEqual(saved_csv.resolve(), run_dir / "artifacts/files/1-2/attempt-1/availability.csv")
                self.assertEqual(self.call("show", flow, "1.3", "--prompt"), str(saved_csv))
                self.assertEqual(saved_csv.read_bytes(), (flow / "work/availability.csv").read_bytes())
                with saved_csv.open(encoding="utf-8", newline="") as stream:
                    row, = csv.DictReader(stream)
                self.assertEqual(row["on_hand"], "" if on_hand is None else str(on_hand))
                self.assertEqual(row["commit_now"], csv_commit)
                self.assertEqual(row["incoming"], "400")
                plan = (flow / "work/plan.md").read_text(encoding="utf-8")
                self.assertIn(f"可先承諾：{markdown_commit}", plan)
                self.assertIn("促銷開始：第 6 週", plan)
                self.assertIn("已確認收貨" if received else "待收貨確認後才納入", plan)
                saved_plan = Path(state["steps"]["1.3"]["files"]["plan"]["path"])
                self.assertEqual(saved_plan.read_text(encoding="utf-8"), plan)

    def test_plan_reads_awe_copy_when_working_csv_has_changed(self):
        flow = self.copy_example("json-files")
        config_path = flow / "awe.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        # Simulate the working copy being overwritten after AWE saved it.
        (flow / "change_working_csv.py").write_text(
            "import runpy, sys\n"
            "from pathlib import Path\n"
            "Path('work/availability.csv').write_text('different file\\n')\n"
            "sys.argv.append('plan')\n"
            "runpy.run_path('demo.py', run_name='__main__')\n",
            encoding="utf-8",
        )
        config["run"] = "python3 -B change_working_csv.py"
        config_path.write_text(json.dumps(config), encoding="utf-8")
        state = self.run_state(flow)
        self.assertEqual((flow / "work/availability.csv").read_text(encoding="utf-8"), "different file\n")
        self.assertEqual(state["steps"]["1.3"]["status"], "COMPLETED")
        self.assertIn("可先承諾：600 件", self.call("show", flow, "1.3", "--raw"))

    def test_bad_type_stops_in_awe_formatter(self):
        flow = self.copy_example("json-files")
        config_path = flow / "awe.json"
        config = json.loads(config_path.read_text(encoding="utf-8"))
        config["input"]["inventory"]["on_hand"] = "600"
        config_path.write_text(json.dumps(config), encoding="utf-8")
        state = self.run_state(flow, success=False)
        formatter = state["steps"]["1.1"]["format"]
        self.assertEqual(formatter["error"]["code"], "OUTPUT_JSON_INVALID")
        self.assertIn("$.on_hand must be integer or null, got string", formatter["error"]["message"])
        self.assertEqual(set(state["steps"]), {"1.1"})
        self.assertFalse((flow / "work").exists())

    def test_missing_or_stale_csv_stops_before_plan(self):
        for error in ("OUTPUT_MISSING", "OUTPUT_STALE"):
            with self.subTest(error=error):
                flow = self.copy_example("json-files", dest=error)
                self.run_state(flow)
                csv_path = flow / "work/availability.csv"
                plan = flow / "work/plan.md"
                if error == "OUTPUT_MISSING":
                    csv_path.unlink()
                plan.write_text("previous plan\n", encoding="utf-8")
                config_path = flow / "awe.json"
                config = json.loads(config_path.read_text(encoding="utf-8"))
                config["executors"]["availability"] = 'python3 -B -c "print(123)"'
                config_path.write_text(json.dumps(config), encoding="utf-8")

                state = self.run_state(flow, success=False)
                self.assertEqual(state["steps"]["1.2"]["error"]["code"], error)
                self.assertNotIn("1.3", state["steps"])
                self.assertEqual(plan.read_text(encoding="utf-8"), "previous plan\n")


if __name__ == "__main__":
    unittest.main(verbosity=2)
