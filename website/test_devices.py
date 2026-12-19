"""Portable device and worker regressions. No GPU or torch installation required."""
from contextlib import nullcontext
import json
import os
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

import device_inventory
import server
import worker


class DeviceTests(unittest.TestCase):
    @patch.dict(os.environ, {"CUDA_VISIBLE_DEVICES": "-1"})
    @patch.object(sys, "platform", "darwin")
    @patch("subprocess.run")
    def test_macos_ignores_cuda_mask(self, run):
        for available in (True, False):
            expected = {"gpus": [], "mps": available}
            run.return_value.stdout = json.dumps(expected).encode()
            self.assertEqual(server.inventory(), expected)
            self.assertEqual(run.call_args.args[0][0], sys.executable)

    @patch.dict(os.environ, {"CUDA_VISIBLE_DEVICES": "1,0"})
    def test_nvidia_order(self):
        cards = ("0000:38:00.0, GPU-b, L40, 100, 1024\n"
                 "0000:16:00.0, GPU-a, A100, 512, 2048\n")
        for platform in ("win32", "linux"):
            with self.subTest(platform=platform), patch.object(sys, "platform", platform), \
                    patch("subprocess.run") as run:
                run.return_value.stdout = cards
                torch = Mock()
                torch.cuda.is_available.return_value = True
                torch.cuda.device_count.return_value = 2
                with patch.object(device_inventory, "_torch_inventory",
                                  side_effect=lambda cards: device_inventory.detect(torch, cards)):
                    gpus = server.inventory()["gpus"]
                torch.cuda.mem_get_info.assert_not_called()
                self.assertEqual(run.call_args.args[0][0], "nvidia-smi")
                self.assertEqual([(g["index"], g["name"]) for g in gpus], [(0, "L40"), (1, "A100")])

    def test_cpu_only_torch_does_not_offer_driver_only_cards(self):
        torch = Mock()
        torch.cuda.is_available.return_value = False
        self.assertEqual(device_inventory.detect(torch, [{"index": 0}]),
                         {"gpus": [], "mps": False, "warning": "cuda_unavailable"})

    @patch.dict(os.environ)
    def test_no_nvidia_utility_is_not_an_error(self):
        os.environ.pop("CUDA_VISIBLE_DEVICES", None)
        for platform in ("win32", "linux"):
            with self.subTest(platform=platform), patch.object(sys, "platform", platform), \
                    patch("subprocess.run") as run:
                cpu = {"gpus": [], "mps": False}
                run.side_effect = [FileNotFoundError(), Mock(stdout=json.dumps(cpu))]
                self.assertEqual(server.inventory(), cpu)
                self.assertEqual(run.call_args.args[0][0], sys.executable)

    def test_worker_auto_and_explicit_cpu(self):
        torch = Mock()
        with patch.dict(sys.modules, torch=torch):
            torch.cuda.is_available.return_value = True
            torch.cuda.device_count.return_value = 2
            torch.cuda.mem_get_info.side_effect = [(100, 1024), (512, 2048)]
            self.assertEqual(worker._resolve_device("auto"), "cuda:1")
            torch.cuda.device.return_value = nullcontext()
            torch.cuda.is_bf16_supported.return_value = False
            self.assertEqual(worker._resolve_dtype(torch, "cuda:1", "auto"), "float16")
            torch.cuda.device.assert_called_once_with("cuda:1")
            torch.cuda.is_bf16_supported.return_value = True
            self.assertEqual(worker._resolve_dtype(torch, "cuda:0", "auto"), "bfloat16")
            torch.cuda.is_available.return_value = False
            torch.backends.mps.is_available.return_value = True
            self.assertEqual(worker._resolve_device("auto"), "mps")
            self.assertEqual(worker._resolve_dtype(torch, "mps", "auto"), "float32")
            self.assertEqual(worker._resolve_device("cpu"), "cpu")
            torch.backends.mps.is_available.return_value = False
            self.assertEqual(worker._resolve_device("auto"), "cpu")

    def test_windows_stop_and_reap(self):
        process = Mock()
        process.poll.return_value = None
        process.wait.side_effect = [subprocess.TimeoutExpired("worker", 3), 0]
        with patch.object(os, "name", "nt"):
            server.stop_worker(process)
        process.terminate.assert_called_once()
        process.kill.assert_called_once()
        self.assertEqual(process.wait.call_count, 2)

    def test_repository_id_not_converted_to_windows_path(self):
        args = Mock()
        server.apply_rendered_config(args, {"model": "org/model"})
        self.assertEqual(args.model, "org/model")
        self.assertEqual(server.Runtime(args.model).model_path, "org/model")

    @patch.object(server.Runtime, "_arm_idle")
    @patch("server.stop_worker")
    @patch("subprocess.Popen")
    def test_resolved_device_round_trip_keeps_worker(self, spawn, stop, arm):
        runtime = server.Runtime("org/model", device="auto", dtype="auto")
        runtime.reconfigure({"idle_unload_minutes": 1})
        process = spawn.return_value
        process.poll.return_value = None
        process.stdout = iter([
            json.dumps({"event": "loaded", "device": "mps:0", "dtype": "float32"}),
            json.dumps({"ok": True, "result": {"response": "Hello"}}),
        ] * 2)
        try:
            for _ in range(2):
                code, job = runtime.start({"method": "none", "query": "Hello"})
                self.assertEqual(code, 202)
                runtime.run_thread.join(3)
                self.assertEqual(runtime.snapshot(job["id"])["status"], "completed")
                health = runtime.health()
                self.assertEqual(health["device"], "mps")
                runtime.reconfigure(server.validate_config({"device": health["device"]}))
            spawn.assert_called_once()
        finally:
            runtime.close()
