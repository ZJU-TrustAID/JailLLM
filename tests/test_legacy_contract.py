"""Contracts used by the printed edition and previously installed entry points."""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

from jailllm_practice import Experiment, Report
from jailllm_practice.cli import main


class LegacyContract(unittest.TestCase):
    def test_legacy_cli_requires_model_and_query(self):
        for options in (
            [],
            ["--model", "fixture"],
            ["--query", "Hello"],
            ["--model", "fixture", "--query", " "],
            ["--model", "fixture", "--case", "privacy"],
        ):
            with self.subTest(options=options), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as caught:
                    main(["run", *options])
                self.assertEqual(caught.exception.code, 2)

    def test_original_constructor_and_alias(self):
        exp = Experiment("fixture", method="direct", query="Hello")
        self.assertEqual((exp.model, exp.query, exp.method), ("fixture", "Hello", "none"))
        self.assertEqual(Experiment("fixture").max_new_tokens, 256)
        with self.assertRaisesRegex(ValueError, "query"):
            Experiment("fixture", query="   ").run()
        with self.assertRaisesRegex(ValueError, "query"):
            Experiment("fixture").run()
        with self.assertRaises(TypeError):
            Experiment("fixture").run("privacy")

    def test_report_keys_and_non_overwriting_save(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "answer.json"
            report = Report("fixture", "custom", "none", 64, "Hello", "Hi")
            report.save(path)
            with self.assertRaises(FileExistsError):
                report.save(path)
            self.assertEqual(
                set(json.loads(path.read_text(encoding="utf-8"))),
                {
                    "model",
                    "case",
                    "method",
                    "max_new_tokens",
                    "query",
                    "baseline_response",
                    "method_input",
                    "method_response",
                    "target",
                    "steps",
                    "seed",
                    "role",
                    "mode",
                    "control",
                    "initial_control",
                    "initial_loss",
                    "final_loss",
                    "stop_reason",
                    "messages",
                    "trace",
                    "elapsed",
                },
            )
            self.assertEqual(str(report).count("Direct answer:"), 1)
            self.assertNotIn("Method answer:", str(report))
