"""Snapshot acceptance tests: temporary model files, no weights, network, or GPU."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import ModuleType
import unittest
from unittest.mock import Mock, patch

from textbook_toolkit import model_paths as paths


def populate(directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    for name in ("config.json", "tokenizer_config.json", "tokenizer.json"):
        (directory / name).write_text('{"test":true}', encoding="utf-8")
    (directory / "model.safetensors").write_bytes(b"test fixture")
    return directory


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.shared = base / "repo" / "models"
        self.personal = base / "account" / "models"
        self.repo = "Acme/Example"
        self.hf = ModuleType("huggingface_hub")
        self.hf.snapshot_download = Mock(side_effect=lambda **kw: populate(kw["local_dir"]))
        for change in (patch.object(paths, "default_models_root", return_value=self.shared),
                       patch.object(Path, "home", return_value=self.personal.parent),
                       patch.dict(sys.modules, huggingface_hub=self.hf),
                       patch.dict(os.environ, HF_HUB_OFFLINE="0")):
            change.start()
            self.addCleanup(change.stop)

    def test_lookup_does_not_create_files_download_once_then_reuse_offline(self):
        target = self.shared / self.repo
        self.assertEqual(paths.snapshot_status(self.repo), dict(repo=self.repo, local=False, target=str(target)))
        self.assertFalse(self.shared.exists())
        self.hf.snapshot_download.assert_not_called()
        self.assertEqual(paths.resolve_model_path(self.repo), str(target))
        with patch.dict(os.environ, HF_HUB_OFFLINE="1"):
            self.assertEqual(paths.resolve_model_path(self.repo), str(target))
        self.hf.snapshot_download.assert_called_once_with(repo_id=self.repo, revision="main", local_dir=str(target))

    def test_offline_reuses_both_layouts_in_both_roots(self):
        for index, base in enumerate((self.personal, self.shared)):
            for kind in ("flat", "nested"):
                name = f"Test-{index}-{kind}"
                repo = "Acme/" + name
                folder = populate(base / (repo if kind == "nested" else name))
                with patch.dict(os.environ, HF_HUB_OFFLINE="1"):
                    self.assertEqual(paths.snapshot_status(repo)["path"], str(folder))
                    self.assertEqual(paths.resolve_model_path(repo), str(folder))
                    self.assertEqual(paths.resolve_model_path(str(folder)), str(folder))
        self.hf.snapshot_download.assert_not_called()

    def test_incomplete_shared_snapshot_falls_back_to_complete_home_copy(self):
        shared = populate(self.shared / self.repo)
        (shared / "tokenizer_config.json").write_text("{}")
        home = populate(self.personal / self.repo)
        self.assertEqual(paths.resolve_model_path(self.repo), str(home))
        self.hf.snapshot_download.assert_not_called()

    def test_missing_shard_is_repaired_then_reused(self):
        target = populate(self.shared / self.repo)
        index = {"weight_map": {"weight": "part.bin"}}
        (target / "pytorch_model.bin.index.json").write_text(json.dumps(index))
        self.assertFalse(paths.snapshot_status(self.repo)["local"])
        self.hf.snapshot_download.side_effect = lambda **kw: (Path(kw["local_dir"]) / "part.bin").write_bytes(b"x")
        self.assertEqual(paths.resolve_model_path(self.repo), str(target))
        self.assertEqual(paths.resolve_model_path(self.repo), str(target))
        self.hf.snapshot_download.assert_called_once()

    def test_offline_missing_invalid_and_incomplete_download(self):
        with patch.dict(os.environ, HF_HUB_OFFLINE="1"), self.assertRaisesRegex(RuntimeError, "offline"):
            paths.resolve_model_path(self.repo)
        for bad in ("../Example", "Acme/../x", "Acme//Example"):
            self.assertNotIn("target", paths.snapshot_status(bad))
            with self.assertRaises(ValueError):
                paths.resolve_model_path(bad)
        self.hf.snapshot_download.assert_not_called()
        self.hf.snapshot_download.side_effect = None
        with self.assertRaisesRegex(RuntimeError, "Incomplete download"):
            paths.resolve_model_path(self.repo)

    def test_named_revision_never_reuses_main(self):
        populate(self.shared / self.repo)
        target = paths.local_model_directory(self.repo, "v2")
        self.assertEqual(paths.resolve_model_path(self.repo, "v2"), str(target))
        self.assertEqual(paths.resolve_model_path(self.repo, "v2"), str(target))
        self.hf.snapshot_download.assert_called_once()
