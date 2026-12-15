"""Read-only acceptance checks on the local artifacts (no database connection)."""
from pathlib import Path
from zipfile import ZipFile
import unittest
import xml.etree.ElementTree as ET
import json
import pandas as pd
import geopandas as gpd

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'data/processed/survey'

def project(stage):
    with ZipFile(ROOT / f'maps/klojen-tahap{stage}.qgz') as z:
        return ET.fromstring(z.read(next(n for n in z.namelist() if n.endswith('.qgs'))))

class Artifacts(unittest.TestCase):
    def test_holdouts(self):
        g = gpd.read_file(DATA/'survei-staging.gpkg', layer='survei_staging')
        ok = g.status.eq('valid')
        wp = pd.read_csv(DATA/'kohor-evaluasi-wp-kandidat.csv')
        lc = pd.read_csv(DATA/'reservasi-uji-tutupan-jangan-latih.csv')
        self.assertTrue(wp.uuid.is_unique and lc.uuid.is_unique)
        self.assertTrue(set(wp.uuid) == set(g.loc[ok & g.kesesuaian.str.strip().str.lower().isin(['rendah','sedang','tinggi']), 'uuid']), 'WP candidate membership differs')
        known = g.tutupan.str.strip().str.lower().isin(['vegetasi','lahan terbuka','area terbangun atau permukaan kedap air'])
        self.assertTrue(set(lc.uuid) == set(g.loc[ok & known & g.akurasi.between(0,10), 'uuid']), 'Land-cover reservation differs')

    def test_project(self):
        before, after = project(3), project(4)
        def layers(xml): return {n.findtext('id'):n for n in xml.findall('./projectlayers/maplayer')}
        base, final = layers(before), layers(after)
        self.assertTrue(base.keys() <= final.keys())
        self.assertEqual(len(final)-len(base), 7)
        new = [final[k] for k in final.keys()-base.keys()]
        self.assertTrue(all('uuid' not in n.findtext('datasource','').lower() for n in new), 'Use status, not embedded UUID snapshots')
        self.assertEqual(len(after.findall('.//layer-tree-group[@name="Tema observasi"]')),1)
        self.assertTrue(all(n.findtext('datasource','').startswith('../') for n in new))

if __name__ == '__main__': unittest.main()
