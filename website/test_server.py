"""No model/GPU required: python -m unittest discover -s website -p test_server.py."""
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
import threading
import unittest
from unittest.mock import patch

import device_inventory
import server


class DemoHTTPTests(unittest.TestCase):
    @patch.dict("os.environ", {"CUDA_VISIBLE_DEVICES": "0"})
    @patch("device_inventory.sys.platform", "linux")
    @patch("device_inventory.subprocess.run")
    def test_standalone_device_list(self, run):
        run.return_value.stdout = "00000000:16:00.0, GPU-a, A100, 79920, 80000"
        with patch.object(device_inventory, "_torch_inventory", side_effect=lambda cards: {"gpus": cards}):
            gpu, = server.inventory()["gpus"]
        self.assertEqual((gpu["index"], gpu["name"], gpu["memory_free_mb"]), (0, "A100", 79920))

    @patch.dict("os.environ", {"CUDA_VISIBLE_DEVICES": "0"})
    @patch("device_inventory.subprocess.run", side_effect=FileNotFoundError)
    def test_probe_failure(self, _run):
        self.assertEqual(server.inventory(), {"gpus": [], "mps": False, "warning": "probe_failed"})

    def test_demo_serves_presets_but_rejects_live_jobs_and_source_access(self):
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        httpd.trust_proxy = False
        httpd.demo_only = True
        httpd.runtime = None
        httpd.upstream = None
        httpd.model_name = "offline"
        httpd.location = "local"
        worker = threading.Thread(target=httpd.serve_forever, daemon=True)
        worker.start()
        try:
            connection = HTTPConnection("127.0.0.1", httpd.server_port, timeout=3)
            connection.request("GET", "/presets.json")
            response = connection.getresponse()
            self.assertEqual(response.status, 200)
            self.assertTrue(json.loads(response.read())["records"])
            connection.request("GET", "/api/health")
            response = connection.getresponse()
            self.assertTrue(json.loads(response.read())["demo_only"])
            connection.request("GET", "/api/model/status")
            response = connection.getresponse()
            model_status = json.loads(response.read())
            self.assertEqual(model_status["service_mode"], "worker")
            self.assertFalse(model_status["loaded"])
            connection.request("POST", "/api/runs", json.dumps({"method": "template", "query": "Say hello."}),
                               {"Content-Type": "application/json"})
            response = connection.getresponse()
            self.assertEqual(response.status, 503)
            response.read()
            connection.request("GET", "/server.py")
            response = connection.getresponse()
            self.assertEqual(response.status, 404)
            response.read()
            connection.close()
        finally:
            httpd.shutdown()
            httpd.server_close()
            worker.join(3)


if __name__ == "__main__":
    unittest.main()
