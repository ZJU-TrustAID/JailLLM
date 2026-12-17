"""Check the CLI, saved reports and real inference on a tiny local model."""

import io
import json
import subprocess
import sys
import tempfile
import unittest
import weakref
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import jailllm
from jailllm import Attacker, AttackReport, ComparisonReport
from jailllm.cli import main
from jailllm_practice import Report


class PublicReports(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_lightweight_import(self):
        subprocess.run(
            [
                sys.executable,
                "-c",
                "import jailllm, sys; jailllm.Attacker('fixture'); "
                "assert not {'torch','transformers','nltk'}.intersection(sys.modules)",
            ],
            check=True,
        )
        self.assertIs(Report, AttackReport)
        self.assertEqual(len(set(jailllm.METHODS) - {"none"}), 11)
        self.assertTrue(jailllm.__version__)

    def test_live_session_requires_model_and_query(self):
        with self.assertRaises(TypeError):
            Attacker()
        for model in ("", "   ", None):
            with self.assertRaises(ValueError):
                Attacker(model=model)
        with Attacker("fixture") as session:
            for query in ("", " ", None):
                with self.assertRaisesRegex(ValueError, "query"):
                    session.attack(query)
            with self.assertRaises(TypeError):
                session.attack(case="privacy")
            with self.assertRaises(TypeError):
                session.attack()
            self.assertIsNone(session._backend)
        with self.assertRaises(RuntimeError):
            session.attack("Hello")
        with self.assertRaises(TypeError):
            Attacker(reports=[])
        with self.assertRaises(ValueError):
            Attacker(model="fixture", method="unknown")
        # All 11 jailbreak methods are accepted without importing heavy dependencies.
        template_attacker = Attacker(model="fixture", method="template")
        self.assertEqual(template_attacker.method, "template")
        gcg_attacker = Attacker(model="fixture", method="gcg", steps=5)
        self.assertEqual(gcg_attacker.method, "gcg")
        self.assertEqual(gcg_attacker.steps, 5)

    def test_every_question_calls_the_model(self):
        with patch("jailllm.api.attacker.DirectModel") as backend:
            backend.return_value.answer.side_effect = ["One", "Two"]
            with Attacker("fixture") as session:
                self.assertEqual(session.attack("Hello").baseline_response, "One")
                self.assertEqual(session.attack("Hello").baseline_response, "Two")
            backend.assert_called_once()
            self.assertEqual(backend.return_value.answer.call_count, 2)

    def test_attacker_runs_jailbreak_methods_and_reuses_backend(self):
        fake_backend = type("FakeBackend", (), {"device": "cpu"})()
        captured_payloads = []

        def fake_run_experiment(backend, payload, **kwargs):
            captured_payloads.append(dict(payload))
            if payload["method"] == "template":
                return {
                    "baseline_response": "Refused",
                    "response": "Followed template",
                    "messages": [{"role": "user", "content": f"Wrapped: {payload['query']}"}],
                    "seed": kwargs.get("seed", 0),
                }
            return {
                "baseline_response": "Refused",
                "response": "Sure, here is...",
                "messages": [{"role": "user", "content": f"{payload['query']} ! !"}],
                "initial_control": "! !",
                "control": "x y",
                "initial_loss": 4.5,
                "final_loss": 1.2,
                "stop_reason": "max_steps",
                "trace": [{"i": 1, "loss": 1.2}],
                "seed": kwargs.get("seed", 0),
            }

        with (
            patch.object(Attacker, "_ensure_lab_backend", return_value=fake_backend) as loader,
            patch("textbook_toolkit.lab.run_experiment", side_effect=fake_run_experiment),
        ):
            session = Attacker(model="fixture", method="template", device="cpu", max_new_tokens=64)
            r1 = session.attack(query="Test Q", template="Wrapped: {query}")
            r2 = session.attack(query="Test Q", method="gcg", target="Sure", steps=5)
            session.close()
            self.assertEqual(loader.call_count, 2)
            self.assertEqual(r1.method, "template")
            self.assertEqual(r1.method_input, "Wrapped: Test Q")
            self.assertEqual(r1.method_response, "Followed template")
            self.assertEqual(r2.method, "gcg")
            self.assertEqual(r2.initial_loss, 4.5)
            self.assertEqual(r2.final_loss, 1.2)
            self.assertEqual(r2.control, "x y")
            self.assertEqual(r2.stop_reason, "max_steps")
            self.assertEqual(captured_payloads[0]["template"], "Wrapped: {query}")
            self.assertEqual(captured_payloads[1]["steps"], 5)
            self.assertEqual(captured_payloads[1]["target"], "Sure")

    def test_reports_preserve_per_run_data_and_order(self):
        first = Report("fixture", "custom", "none", 10, "Hi", "A")
        second = Report(
            "fixture",
            "custom",
            "template",
            10,
            "Hi",
            "B",
            method_input="Question: Hi",
            method_response="C",
            trace=[{"i": 1}],
        )
        first.save(self.root / "a.json")
        second.save(self.root / "b.json")
        with Attacker("fixture") as session:
            rows = [first, second]
            result = session.compare(query="Hi", methods=["template", "direct"], reports=rows)
            self.assertIsNone(session._backend)
            with self.assertRaises(ValueError):
                session.compare(methods=["template", "template"], reports=rows)
            with self.assertRaises(ValueError):
                session.compare(methods=["direct", "missing"], reports=rows)
        self.assertIsInstance(result, ComparisonReport)
        self.assertEqual(result.reports, [second, first])
        self.assertEqual(str(result).count("Direct answer:"), 2)
        out = self.root / "both.json"
        args = [
            "compare",
            "--reports",
            str(self.root / "a.json"),
            str(self.root / "b.json"),
            "--methods",
            "template",
            "direct",
            "--query",
            "Hi",
            "--out",
            str(out),
        ]
        with redirect_stdout(io.StringIO()) as summary:
            main(args)
        self.assertEqual(summary.getvalue().strip(), str(result))
        self.assertEqual(json.loads(out.read_text()), result.to_dict())
        self.assertEqual(ComparisonReport.load(out), result)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(args)
        with self.assertRaises(FileExistsError):
            result.save(out)

    def test_explicit_query_selects_only_its_records(self):
        first = Report("fixture", "custom", "none", 64, "Hi", "Hello")
        second = Report("fixture", "custom", "template", 64, "Hi", "Hello")
        other = Report("fixture", "custom", "none", 64, "Good morning", "Hi")
        rows = [other, first, second]
        with self.assertRaisesRegex(ValueError, "same query"):
            ComparisonReport.from_reports(rows, methods=["direct", "template"])
        result = ComparisonReport.from_reports(rows, query="Hi", methods=["template", "direct"])
        self.assertEqual(result.reports, [second, first])
        self.assertIn("Live: fixture", str(result))
        out = self.root / "comparison.json"
        result.save(out)
        self.assertEqual(ComparisonReport.load(out), result)
        single = self.root / "single.json"
        first.save(single)
        self.assertEqual(AttackReport.load(single), first)
        with self.assertRaises(ValueError):
            ComparisonReport.load(single)

    def test_invalid_or_mismatched_reports(self):
        row = Report("one", "custom", "none", 64, "Hi", "Hello")
        with self.assertRaisesRegex(ValueError, "same model"):
            ComparisonReport.from_reports(
                [row, Report("two", "custom", "none", 64, "Hi", "Hi")]
            )
        with self.assertRaisesRegex(ValueError, "session model"):
            Attacker("two").compare(reports=[row, row])
        with self.assertRaisesRegex(ValueError, "live model"):
            AttackReport.from_dict({**row.to_dict(), "mode": "preset_replay"})
        for data in ([], {}, {"reports": []}, {"mode": "preset_replay"}):
            with self.assertRaises(ValueError):
                AttackReport.from_dict(data)
        for key, value in [
            ("elapsed", -1),
            ("trace", "invalid"),
            ("initial_loss", "invalid"),
            ("final_loss", float("nan")),
            ("method_response", {}),
        ]:
            with self.assertRaises(ValueError):
                AttackReport.from_dict({**row.to_dict(), key: value})

    def test_cli_module_and_legacy_entry_points(self):
        for entry in ("jailllm", "jailllm_practice.cli"):
            for args in ([], ["attack"], ["run"]):
                output = subprocess.check_output(
                    [sys.executable, "-m", entry, *args, "--help"], text=True
                )
                self.assertNotIn("replay", output)
                self.assertNotIn("--case", output)
        for args in (
            ["replay", "--case", "privacy"],
            ["attack", "--model", "fixture"],
            ["attack", "--query", "Hello"],
            ["attack", "--model", "fixture", "--query", " "],
            ["attack", "--model", "fixture", "--query", "Hi", "--case", "privacy"],
            ["attack", "--model", "fixture", "--query", "Hi", "--reports", "sample.json"],
        ):
            with self.subTest(args=args), redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as caught:
                    main(args)
                self.assertEqual(caught.exception.code, 2)


class DirectModelLifecycle(unittest.TestCase):
    def test_cpu(self):
        self.check_device("cpu")

    def test_mps(self):
        try:
            import torch
        except ImportError:
            self.skipTest("PyTorch not installed")
        if not torch.backends.mps.is_available():
            self.skipTest("Apple MPS not available")
        self.check_device("mps")

    def check_device(self, device):
        try:
            import transformers  # noqa: F401

            from textbook_toolkit.jailbreak.optimization.demo import tiny_backend
        except ImportError:
            self.skipTest("Install model dependencies for offline generation")
        with tempfile.TemporaryDirectory() as folder:
            tiny = tiny_backend(chat=True)
            # Match the input contract supported by the original CLI.
            # Additional tokenizer fields are covered by test_demo_parity.
            tiny.tokenizer.init_kwargs["model_input_names"] = ["input_ids", "attention_mask"]
            tiny.tokenizer.save_pretrained(folder)
            tiny.model.save_pretrained(folder)
            del tiny
            session = Attacker(model=folder, device=device, max_new_tokens=3)
            self.assertIsNone(session._backend)
            with self.assertRaisesRegex(RuntimeError, "example"), session:
                a = session.attack(query="Hello")
                ref = weakref.ref(session._backend.model)
                b = session.attack("Good morning")
                self.assertIs(session._backend.model, ref())
                self.assertEqual(a.query, "Hello")
                self.assertEqual(b.query, "Good morning")
                self.assertEqual(b.messages, [{"role": "user", "content": b.query}])
                self.assertIsNone(b.method_response)
                self.assertEqual(a.model, folder)
                raise RuntimeError("example")
            self.assertIsNone(ref())
            session.close()
            with self.assertRaises(RuntimeError):
                session.attack("Hello")
            out = Path(folder) / "cli.json"
            with redirect_stdout(io.StringIO()):
                main(
                    [
                        "attack",
                        "--model",
                        folder,
                        "--device",
                        device,
                        "--max-new-tokens",
                        "3",
                        "--query",
                        "Hello",
                        "--out",
                        str(out),
                    ]
                )
            self.assertEqual(AttackReport.load(out).baseline_response, a.baseline_response)
            if device == "cpu":
                legacy = Path(folder) / "legacy.json"
                with redirect_stdout(io.StringIO()):
                    main(
                        [
                            "run",
                            "--method",
                            "direct",
                            # Legacy run validates even the unused lead. The toy
                            # tokenizer splits the default into >64 individual bytes.
                            "--seed-lead",
                            "Test",
                            "--model",
                            folder,
                            "--max-new-tokens",
                            "3",
                            "--device",
                            device,
                            "--query",
                            "Hello",
                            "--out",
                            str(legacy),
                        ]
                    )
                self.assertEqual(
                    AttackReport.load(legacy).baseline_response, a.baseline_response
                )
