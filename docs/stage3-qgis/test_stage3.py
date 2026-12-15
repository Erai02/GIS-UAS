"""Run in the project venv with -B; no QGIS or network required."""
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent

class Stage3Tests(unittest.TestCase):
    def test_local_files_and_alignment(self):
        p = subprocess.run([sys.executable, '-B', HERE / 'check.py'], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('"aligned": true', p.stdout)

    def test_build_help_without_qgis(self):
        p = subprocess.run([sys.executable, '-B', HERE / 'build.py', '--help'], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn('QGIS', p.stdout)

if __name__ == '__main__':
    unittest.main()
