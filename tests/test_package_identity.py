"""Packaging and Hub contracts that must keep working after a chapter move."""
import json
import unittest
from pathlib import Path

import jailllm
import jailllm_practice

ROOT = Path(__file__).resolve().parents[1]


class PackageIdentityTests(unittest.TestCase):
    def test_legacy_imports_match(self):
        for name in ("Experiment", "Report", "read_preset"):
            self.assertIs(getattr(jailllm, name), getattr(jailllm_practice, name))

    def test_version_matches_release(self):
        versions = json.loads((ROOT / "versions.json").read_text(encoding="utf-8"))
        self.assertEqual(jailllm.__version__, versions["jailbreak"])

    def test_hub_environment_and_routing(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("Install the hub extra to check chapter manifests")
        chapter = yaml.safe_load((ROOT / "chapter.yaml").read_text(encoding="utf-8"))
        env = yaml.safe_load((ROOT / "environment.yml").read_text(encoding="utf-8"))
        self.assertEqual(chapter["toolkit"], "jailbreak")
        self.assertEqual(chapter["name"], "JailLLM")
        self.assertEqual(chapter["version"], jailllm.__version__)
        self.assertEqual(env["name"], "jailllm")
        self.assertEqual(chapter["setup"]["conda_env"], env["name"])
        setup = (ROOT / chapter["setup"]["script"]).read_text(encoding="utf-8")
        self.assertIn('ENV_NAME="${HUB_CONDA_ENV:-' + env["name"] + '}"', setup)
        installs = [item for dep in env["dependencies"] if isinstance(dep, dict)
                    for item in dep.get("pip", [])]
        self.assertRegex("\n".join(installs), r"-e \.\[[^\]]*\bhub\b")
        for entry in (chapter["frontend"]["server"], chapter["backend"]):
            command = entry["command"]
            self.assertEqual(command[command.index("-n") + 1], env["name"])
