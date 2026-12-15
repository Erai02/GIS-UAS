"""Rekonstruksi folder kosong sesudah clone; tidak menghapus atau menimpa isi."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOLDERS = '''data/raw data/raw/boundary data/raw/osm data/raw/population
 data/raw/sentinel data/raw/survey data/raw/ahp data/processed database
 database/backup analysis analysis/ahp analysis/entropy analysis/weighted_product
 analysis/sensitivity analysis/glcm analysis/classification analysis/spatial
 analysis/evaluation web maps reports individual evidence docs'''.split()
if __name__ == '__main__':
    for name in FOLDERS:
        (ROOT / name).mkdir(parents=True, exist_ok=True)
    print(f'{sum((ROOT / name).is_dir() for name in FOLDERS)}/{len(FOLDERS)} folder tersedia')
