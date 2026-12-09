import hashlib
import json
from pathlib import Path
import selectors
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent


class LiveFileCheck(unittest.TestCase):
    def test_checks_actual_changed_bytes_in_one_process(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            artifact = path / "sample-artifact.txt"
            shutil.copyfile(ROOT / artifact.name, artifact)
            args = [ROOT / "expected-ledger.json", "--trusted-head", ROOT / "trusted-head.txt", "--root", path]
            with subprocess.Popen([sys.executable, ROOT / 'verify_on_request.py', *args], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True) as process, selectors.DefaultSelector() as ready:
                ready.register(process.stdout, selectors.EVENT_READ)
                try:
                    def invoke(command):
                        process.stdin.write(command + "\n")
                        process.stdin.flush()
                        self.assertTrue(ready.select(timeout=4), "no reply during open pipe")
                        return json.loads(process.stdout.readline())

                    original = artifact.read_bytes()
                    first = invoke('check')
                    artifact.write_bytes(original + b"modified")
                    second = invoke('check')
                    artifact.write_bytes(original)
                    self.assertEqual(first, invoke('check'))
                    self.assertIn("error", invoke("typo"))
                    self.assertEqual(first["decision"]["status"], "approve")
                    self.assertTrue(first["verified"])
                    self.assertFalse(second["verified"])
                    self.assertIn("artifact inventory differs", second["why"])
                    process.stdin.close()
                    self.assertEqual(process.wait(timeout=4), 0)
                finally:
                    if process.poll() is None:
                        process.kill()
