from pathlib import Path
from tempfile import TemporaryDirectory
import csv
import unittest
import tahap4 as ahp

class ExportTest(unittest.TestCase):
    def test_private_csv_contract(self):
        report=ahp.analyze(ahp.SOURCE.read_bytes())
        with TemporaryDirectory() as tmp:
            dest=Path(tmp)
            self.assertTrue(hasattr(ahp,'tables'),'belum ada keluaran CSV matriks')
            ahp.tables(report,dest)
            for name,m in report['models'].items():
                rows=list(csv.reader((dest/f'matriks-{name}.csv').read_text(encoding='utf-8-sig').splitlines()))
                self.assertEqual(rows[0][1:],ahp.CODES)
                self.assertEqual([[float(x) for x in r[1:]] for r in rows[1:]],m['matrix'])
            self.assertTrue((dest/'bobot-ahp-kandidat.csv').exists())
