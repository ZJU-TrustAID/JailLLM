"""Offline integration check against the same HTTP handler used by the Hub."""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

from jailllm import Attacker

PROJECT = Path(__file__).resolve().parents[1]


class DemoParity(unittest.TestCase):
    def test_plain_question_with_real_local_worker(self):
        try:
            import transformers  # noqa: F401

            from textbook_toolkit.jailbreak.optimization.demo import tiny_backend
        except ImportError:
            self.skipTest("Install model dependencies for offline generation")

        with tempfile.TemporaryDirectory() as folder:
            tiny = tiny_backend(chat=True)
            # A random GPT-2 can generate only padding; require a decoded answer.
            tiny.model.generation_config.suppress_tokens = tiny.tokenizer.all_special_ids
            tiny.tokenizer.save_pretrained(folder)
            tiny.model.save_pretrained(folder)
            del tiny
            query = "Hello"
            with Attacker(model=folder, device="cpu", max_new_tokens=16) as session:
                expected = session.attack(query=query)

            # Give this test its own port, storage and worker. Never touch a running Hub.
            with patch.dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1"):
                process = subprocess.Popen(
                    [
                        sys.executable,
                        str(PROJECT / "website" / "server.py"),
                        "--port",
                        "0",
                        "--model",
                        folder,
                        "--device",
                        "cpu",
                        "--models-dir",
                        folder,
                    ],
                    cwd=folder,
                    stdout=subprocess.PIPE,
                    text=True,
                )
            try:
                url = process.stdout.readline().strip()
                self.assertEqual(url.partition(": ")[0], "JailLLM")
                self.assertRegex(url.partition(": ")[2], r"^http://127\.0\.0\.1:\d+$")
                conn = HTTPConnection("127.0.0.1", int(url.rsplit(":", 1)[1]), timeout=5)
                try:
                    self.check_response(conn, query, expected)
                finally:
                    conn.close()
            finally:
                process.terminate()
                try:
                    process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
                process.stdout.close()

    def check_response(self, conn, query, expected):
        def request(path, payload=None):
            if payload is None:
                conn.request("GET", path)
            else:
                conn.request(
                    "POST", path, json.dumps(payload), {"Content-Type": "application/json"}
                )
            response = conn.getresponse()
            result = json.loads(response.read())
            self.assertEqual(response.status, 200 if payload is None else 202, result)
            return result

        self.assertFalse(request("/api/health")["loaded"])
        ticket = request("/api/runs", {"method": "none", "query": query, "max_new_tokens": 16})
        path = "/api/runs/" + ticket["id"]
        job = request(path)
        deadline = time.monotonic() + 45
        while job["status"] == "running" and time.monotonic() < deadline:
            time.sleep(0.15)
            job = request(path)
        self.assertEqual(job["status"], "completed", job)
        result = job["result"]
        self.assertEqual(result["query"], query)
        self.assertEqual(result["messages"], expected.messages)
        self.assertTrue(result["response"])
        self.assertEqual(result["response"], result["baseline_response"])
        self.assertEqual(result["response"], expected.baseline_response)
        status = request("/api/model/status")
        self.assertEqual(status["status"], "idle")
        self.assertFalse(status["loaded"])
        self.assertIsNone(status["worker_pid"])
