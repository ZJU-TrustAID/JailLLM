"""Check the public CLI contract without loading any model weights."""

import io
import subprocess
import sys
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import patch

from jailllm import METHODS, Attacker
from jailllm.cli import _parser, main


class EntryPoints(unittest.TestCase):
    def test_direct_session_borrows_existing_weights(self):
        try:
            import transformers  # noqa: F401

            from textbook_toolkit.jailbreak.optimization.demo import tiny_backend
        except ImportError:
            self.skipTest("Install model dependencies for offline generation")
        backend = tiny_backend(chat=True)
        weights = backend.model
        weights.train()
        with patch("jailllm.api.attacker.DirectModel") as loader:
            with Attacker(model=backend, device="cpu", max_new_tokens=3) as session:
                first = session.attack(query="Hello")
                second = session.attack(query="Good morning")
                self.assertIs(session._backend.model, weights)
            loader.assert_not_called()
        self.assertIsNone(session._backend)
        self.assertTrue(weights.training)
        self.assertEqual(first.query, "Hello")
        self.assertEqual(second.messages, [{"role": "user", "content": "Good morning"}])
        with backend.session():
            expected, _, _ = backend.generate("Hello", max_new_tokens=3)
        self.assertEqual(first.baseline_response, expected)
        for options in ({"device": "cuda"}, {"dtype": "float16"}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                Attacker(model=backend, **options)

    def test_command_aliases_parse_identically(self):
        parser = _parser()
        required = ["--model", "fixture", "--query", "Hello"]
        for command in ("attack", "run"):
            self.assertEqual(parser.parse_args([command, *required]).method, "direct")
        for method in (*METHODS, "direct"):
            with self.subTest(method=method):
                options = [*required, "--method", method, "--max-new-tokens", "32"]
                current = vars(parser.parse_args(["attack", *options]))
                old = vars(parser.parse_args(["run", *options]))
                self.assertEqual(current.pop("action"), "attack")
                self.assertEqual(old.pop("action"), "run")
                self.assertEqual(current["method"], method)
                self.assertEqual(current, old)

    def test_invalid_arguments_do_not_load_a_model(self):
        for command in ("attack", "run"):
            for option, value in (
                ("--method", "unknown"),
                ("--max-new-tokens", "0"),
                ("--display-rounds", "0"),
                ("--steps", "201"),
                ("--seed-num", "-1"),
                ("--case", "unused"),
            ):
                args = [command, "--model", "fixture", "--query", "Hi", option, value]
                with self.subTest(command=command, option=option), patch(
                    "jailllm.cli.Attacker"
                ) as session:
                    with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                        main(args)
                    self.assertEqual(error.exception.code, 2)
                    session.assert_not_called()

    def test_compatibility_imports_are_silent(self):
        result = subprocess.run(
            [
                sys.executable,
                "-Werror",
                "-c",
                "import sys; from jailllm_practice import Experiment, Report; "
                "from jailllm_practice.cli import main; "
                "from jailllm import AttackReport, cli; "
                "assert main is cli.main and Report is AttackReport; "
                "assert not {'torch', 'transformers', 'nltk'}.intersection(sys.modules)",
            ],
            check=True,
            capture_output=True,
        )
        self.assertEqual((result.stdout, result.stderr), (b"", b""))

    def test_documentation_uses_public_package_only(self):
        root = Path(__file__).resolve().parents[1]
        for path in [root / "README.md", *(root / "docs").rglob("*.md")]:
            with self.subTest(path=path.name):
                self.assertNotIn("jailllm_practice", path.read_text(encoding="utf-8"))
