"""Offline checks for the source-grounded AWE article entry point."""
import hashlib
import json
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "factory-factory/examples/source-grounded-article"))

import assemble
import engine
import fetch
import run
from run import model


def sources():
    return [dict(id="S1", url="https://example.org/rules", status="ok", truncated=False,
                 blocks={"P2": "The report runs every week."})]


def claim(block="P2", quote="runs every week", source="S1"):
    return dict(id="C1", source=source, block=block, quote=quote, text="The report is weekly.")


def selection():
    return dict(selected=dict(question="How often?", core_claims=["C1"], narrowed=False))


def draft():
    return dict(title="Reporting cadence", body="Publish each week. [C1]\n\n[Checklist](artifact-1.md)",
                artifacts=[dict(content="# Checklist\n\n- Publish the report.")],
                quality={key: dict(verdict="met", reason="fixture") for key in run.QUALITY})


class ArticleWorkflow(unittest.TestCase):
    def test_locator_normalization_keeps_source_and_exact_quote(self):
        for block, quote, accepted in [
            ("P2", "runs every week", True),
            ("S1:P2", "runs every week", True),
            ("S2:P2", "runs every week", False),
            ("S1:P2", "runs every day", False),
        ]:
            with self.subTest(block=block, quote=quote):
                checked = model.verify_ledger(dict(claims=[claim(block, quote)]), sources())["claims"]
                self.assertEqual(bool(checked), accepted)
                if accepted:
                    self.assertEqual(checked[0]["block"], "P2")

    def test_unanswered_item_narrows_selected_topic(self):
        item = dict(id="T1", answerable=True, core_claims=["C1"],
                    items=[dict(item="cadence", answered_by=["C1"])])
        chosen = model.select(dict(requested_items=["cadence", "budget"], candidates=[item]),
                              {"C1"}, "A", "seed")["selected"]
        self.assertTrue(chosen["narrowed"])
        self.assertEqual(chosen["missing_items"], ["budget"])

    def test_source_selection_keeps_evidence_after_old_cutoff(self):
        evidence = "A late notice explains how to confirm the reservation."
        blocks = ["Filler text. " * 50] * 60 + [evidence]
        self.assertGreater(sum(map(len, blocks)), 30000)
        with patch.object(fetch, "get", return_value=fetch.Captured(blocks)):
            captured = fetch.snapshot("Please explain how to confirm the reservation.\nhttps://example.org/rules")
        self.assertFalse(captured[1]["truncated"])
        self.assertIn(evidence, captured[1]["blocks"].values())

    def test_redirect_is_checked_before_second_connection(self):
        first = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
        second = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 443))]
        with patch.object(fetch.socket, "getaddrinfo", side_effect=[first, second]), \
                patch.object(fetch.http.client, "HTTPSConnection") as connect:
            response = connect.return_value.getresponse.return_value
            response.status = 302
            response.getheader.return_value = "https://127.0.0.1/"
            with self.assertRaisesRegex(ValueError, "non-public"):
                fetch.request_page("https://example.org/rules")
            connect.assert_called_once_with("example.org", 443, timeout=30)
            pinned = connect.return_value._create_connection
            with patch.object(fetch.socket, "create_connection") as socket_connect:
                pinned(("example.org", 443), 30, None)
                socket_connect.assert_called_once_with(("93.184.216.34", 443), 30, None)

    def test_incomplete_capture_is_limited_and_rejects_absence_claim(self):
        data = sources()
        data[0]["truncated"] = True
        plan = assemble.assemble(data, dict(claims=[claim()]), selection(), draft())
        self.assertEqual(plan["status"], "limited")
        self.assertEqual(engine.check(plan)[0], [])
        plan["body"] += "\nThe source does not say who reviews it."
        self.assertIn("H1", engine.check(plan)[0])

    def test_invalid_artifact_links_and_html_are_rejected(self):
        plan = assemble.assemble(sources(), dict(claims=[claim()]), selection(), draft())
        plan["body"] = "Weekly. [C1] [Checklist](artifact-2.md)"
        self.assertIn("H3", engine.check(plan)[0])
        plan["body"] = "Weekly. [C1] [Checklist](artifact-1.md)"
        plan["title"] = "A report <img src=https://example.org/rules>"
        self.assertIn("H5", engine.check(plan)[0])

    def test_runner_delivers_ready_and_downgrades_low_score(self):
        responses = {
            "1.1": dict(claims=[claim(source="IN", block="L1")]),
            "1.3": selection(),
            "3.3": draft(),
        }

        def chainq(_command, _run, action, _name, *args):
            return json.dumps(responses[args[0]]) if action == "show" else ""

        for score, status in [(4, "ready"), (2, "limited")]:
            with self.subTest(status=status), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                input_path = root / "input.md"
                input_path.write_text("The report runs every week.\n", encoding="utf-8")
                output = root / "delivery"
                with patch.object(run, "chainq", side_effect=chainq), patch.object(
                    model, "call", return_value=json.dumps({key: score for key in run.QUALITY})
                ):
                    self.assertEqual(run.run_article(input_path, output)["status"], status)
                    with self.assertRaises(FileExistsError):
                        run.run_article(input_path, output)
                self.assertEqual(sorted(path.name for path in output.iterdir()), ["article.md", "artifact-1.md"])
                article = (output / "article.md").read_text(encoding="utf-8")
                self.assertIn(f"status: {status}\n", article)
                self.assertIn("[Checklist](artifact-1.md)", article)
                self.assertIn(hashlib.sha256((output / "artifact-1.md").read_bytes()).hexdigest(), article)
                self.assertTrue((root / "delivery.run" / "review.json").is_file())

    def test_runner_stops_without_answer_or_executor(self):
        for lookup, status, failed in [({}, "limited", True), (
            {"1.3": dict(selected=None), "1.1": dict(claims=[])}, "blocked", False
        )]:
            with self.subTest(status=status), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                input_path = root / "input.md"
                input_path.write_text("An unresolved request.\n", encoding="utf-8")
                output = root / "delivery"

                def chainq(_command, _run, action, _name, *args):
                    if not lookup:
                        return None
                    if action == "show":
                        return json.dumps(lookup[args[0]])
                    return ""

                with patch.object(run, "chainq", side_effect=chainq), patch.object(model, "call") as model_call:
                    result = run.run_article(input_path, output)
                    model_call.assert_not_called()
                self.assertEqual((result["status"], result["execution_failed"]), (status, failed))
                self.assertEqual([p.name for p in output.iterdir()], ["article.md"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
