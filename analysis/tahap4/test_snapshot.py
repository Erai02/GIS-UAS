from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[2]
class TestSnapshot(unittest.TestCase):
    def test_backup_preserves_survey(self):
        script=ROOT/'database/snapshot_tahap4.py'
        self.assertTrue(script.is_file(), 'snapshot tahap 4 belum tersedia')
        self.assertNotIn('--exclude-table-data',script.read_text(encoding='utf8'))
