import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent


class CliTest(unittest.TestCase):
    def invoke(self, *args):
        return subprocess.run([sys.executable, "main.py", *map(str, args)], cwd=ROOT,
                              capture_output=True, text=True, timeout=10)

    def file(self, raw):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        target = Path(temp.name) / "input.json"
        target.write_text(json.dumps(raw), encoding="utf-8")
        return target

    def fixture(self, name):
        return json.loads((ROOT / name).read_text(encoding="utf-8"))

    def result(self, code, *args):
        out = self.invoke(*args)
        self.assertEqual(out.returncode, code, out.stderr)
        return json.loads(out.stdout)

    def test_build_is_reproducible(self):
        actual = self.result(0, "build", "plan.json")
        self.assertEqual(actual, self.fixture("expected-ledger.json"))
        self.assertEqual(actual["head"], (ROOT / "trusted-head.txt").read_text().strip())

    def test_trusted_pin_and_artifact_verify(self):
        verified = self.result(0, "verify", "expected-ledger.json", "--trusted-head", "trusted-head.txt")
        self.assertTrue(verified["verified"])
        self.assertEqual(verified["decision"]["status"], "approve")

    def test_quality_gate_fails_closed_on_missing_required_check(self):
        data = self.fixture("plan.json")
        del data["checks"]["sbom-reviewed"]
        out = self.result(1, "build", self.file(data))
        self.assertEqual(out["entries"][-1]["data"]["unsatisfied_checks"], ["sbom-reviewed"])

    def test_changed_ledger_rejected(self):
        data = self.fixture("expected-ledger.json")
        data["entries"][0]["data"][0]["bytes"] = 0
        out = self.invoke("verify", self.file(data), "--trusted-head", "trusted-head.txt")
        self.assertEqual(out.returncode, 2)
        self.assertIn("chain mismatch", out.stderr)

    def test_attacker_recomputed_chain_cannot_change_trusted_pin(self):
        data = self.fixture("plan.json")
        data["checks"]["additional-independent-signoff"] = "pass"
        recomputed = self.result(0, "build", self.file(data))
        out = self.invoke("verify", self.file(recomputed), "--trusted-head", "trusted-head.txt")
        self.assertEqual(out.returncode, 2)
        self.assertIn("trusted pin", out.stderr)

    def test_artifact_byte_change_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "sample-artifact.txt").write_bytes(b"tampered")
            out = self.invoke("verify", "expected-ledger.json", "--trusted-head", "trusted-head.txt",
                              "--root", tmp)
            self.assertEqual(out.returncode, 2)
            self.assertIn("inventory differs", out.stderr)

    def test_parent_paths_are_rejected(self):
        data = self.fixture("plan.json")
        data["artifacts"] = ["../no-access"]
        out = self.invoke("build", self.file(data))
        self.assertEqual(out.returncode, 2)
        self.assertIn("relative path", out.stderr)
