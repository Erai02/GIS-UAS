"""Uji instalasi lokal. Tidak memakai data survei, jaringan, atau koneksi DB."""
from importlib import import_module
from importlib.metadata import version
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if Path(sys.prefix).resolve() != (ROOT / '.venv').resolve():
    raise SystemExit('Gunakan interpreter .venv proyek.')

packages = {'numpy': 'numpy', 'pandas': 'pandas', 'scipy': 'scipy',
            'geopandas': 'geopandas', 'shapely': 'shapely', 'pyproj': 'pyproj',
            'rasterio': 'rasterio', 'scikit-image': 'skimage.feature',
            'scikit-learn': 'sklearn.decomposition', 'libpysal': 'libpysal.weights',
            'esda': 'esda.moran', 'statsmodels': 'statsmodels.stats.contingency_tables',
            'matplotlib': 'matplotlib', 'psycopg': 'psycopg',
            'SQLAlchemy': 'sqlalchemy', 'GeoAlchemy2': 'geoalchemy2',
            'python-dotenv': 'dotenv', 'openpyxl': 'openpyxl'}
for dist, mod in packages.items():
    import_module(mod)
    print(f'{dist}=={version(dist)}')

from pyproj import CRS
from rasterio.crs import CRS as RasterCRS
crs = CRS.from_epsg(32749)
assert crs.is_projected and crs.axis_info[0].unit_name == 'metre'
assert RasterCRS.from_epsg(32749).to_epsg() == 32749
print(f'OK: {len(packages)} imports; {crs.name}; unit: metre')
