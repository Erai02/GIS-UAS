"""Uji kontrak CLI luring; jalankan dengan interpreter proyek."""
import json
from pathlib import Path
import subprocess
import sys
import unittest

CLI = Path(__file__).with_name('import_public.py')


class Tahap3(unittest.TestCase):
    def test_mode_required(self):
        p = subprocess.run([sys.executable, str(CLI)], capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)

    def test_load_matches_typed_ddl_and_serializes_without_db(self):
        import re
        from shapely import from_wkb
        from psycopg.adapt import Transformer, PyFormat
        import import_public as imp
        ddl = (CLI.parent/'schema.sql').read_text(encoding='utf-8')
        cat, frames, _ = imp.load()
        tx = Transformer()
        for t, g in frames.items():
            body = ddl.split('CREATE TABLE gis.'+t+' (',1)[1].split('\n);',1)[0]
            types = dict(re.findall(r'^    (\w+) (double precision|text|integer|bigint)\b', body, re.M))
            self.assertEqual(set(types), {'id','metadata_id','source_fid',*imp.columns(g)})
            for c in imp.columns(g):
                dtype = g[c].dtype.kind
                self.assertIn(types[c], {'i': ('integer','bigint'), 'O': ('text',), 'f': ('double precision',)}[dtype])
            for row in imp.records(g):
                self.assertEqual(from_wkb(row[-1]), g.geometry.loc[row[0]])
                tx.dump_sequence(row, [PyFormat.AUTO]*len(row))
        with self.assertRaises(imp.Invalid):
            imp.verified(cat['poi']['berkas'], '0'*64)

    def test_offline_snapshot(self):
        p = subprocess.run([sys.executable, str(CLI), '--offline'], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        r = json.loads(p.stdout)
        self.assertEqual(r['baris'], dict(batas_kecamatan=1, batas_kelurahan=11, jaringan_jalan=3163,
            persimpangan_jalan=2246, poi=1788, kepadatan_penduduk=11, titik_survei=0, tutupan_lahan=0))
        self.assertEqual(r['jumlah_penduduk_jiwa'], 100705)
        self.assertEqual(sorted(r['aset_sentinel']), ['B02', 'B03', 'B04', 'B08', 'SCL'])
        self.assertFalse(r['koneksi_db'])


if __name__ == '__main__':
    unittest.main()
