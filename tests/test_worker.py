"""The production proxy, run for real: retired secret links stop at the edge."""
import pathlib
import shutil
import subprocess
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


class Worker(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_proxy_rules(self):
        done = subprocess.run(["node", "--experimental-strip-types", "--no-warnings", "tests/worker_check.mjs"],
                              cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)


if __name__ == "__main__":
    unittest.main()
