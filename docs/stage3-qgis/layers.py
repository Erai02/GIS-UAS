"""Fixed project inputs; no configuration or credentials read."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / 'data' / 'processed'
SCENE = 'S2B_T49MFM_20261011T024748_L2A'
WINDOW = DATA / 'sentinel-native-windows' / SCENE
RAW = ROOT / 'data' / 'raw' / 'sentinel' / SCENE
ITEM = 'https://earth-search.aws.element84.com/v1/collections/sentinel-2-c1-l2a/items/' + SCENE
EPSG = 32749
VECTORS = {
    'boundary-klojen.gpkg': {'kecamatan': 1, 'kelurahan': 11},
    'osm-klojen.gpkg': {'jalan': 3163, 'simpang': 2246, 'poi': 1788},
    'penduduk-klojen-2025.gpkg': {'penduduk_kelurahan': 11},
}
RASTERS = {b: WINDOW / (b + '_window_10m.tif') for b in ('B02', 'B03', 'B04', 'B08')}
RASTERS['SCL'] = WINDOW / 'SCL_window_20m.tif'
PROJECT = ROOT / 'maps' / 'klojen-tahap3.qgz'
