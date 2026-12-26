import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class ConcurrencyTests(unittest.TestCase):
    def test_simultaneous_purchases_bids_and_finalization(self):
        with tempfile.TemporaryDirectory() as directory:
            worker = Path(__file__).with_name('concurrency_worker.py')
            result = subprocess.run(
                [sys.executable, str(worker), str(Path(directory) / 'test.sqlite')],
                capture_output=True, text=True, timeout=60
            )
            self.assertEqual(result.returncode, 0, result.stderr)
