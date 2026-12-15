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
    @patch("device_inventory.shutil.which", return_value=None)
    def test_standalone_device_list(self, _which):
        from unittest.mock import Mock

        torch = Mock()
        torch.backends.mps.is_available.return_value = False
        torch.cuda.is_available.return_value = False
        self.assertEqual(device_inventory.detect(torch), {"gpus": [], "mps": False})
        torch.backends.mps.is_available.return_value = True
        self.assertTrue(device_inventory.detect(torch)["mps"])
        torch.backends.mps.is_available.return_value = False
        torch.cuda.is_available.return_value = True
        torch.cuda.device_count.return_value = 2
        torch.cuda.get_device_name.side_effect = ["A100", "L40"]
        torch.cuda.mem_get_info.side_effect = [(79920 << 20, 80000 << 20), (45044 << 20, 46068 << 20)]
        gpus = device_inventory.detect(torch)["gpus"]
        self.assertEqual([(g["index"], g["name"], g["memory_free_mb"]) for g in gpus],
                         [(0, "A100", 79920), (1, "L40", 45044)])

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
