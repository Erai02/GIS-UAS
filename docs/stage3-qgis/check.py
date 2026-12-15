"""Read-only inventory and grid check. --remote uses GET for STAC JSON and HEAD for TIFFs."""
import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import rasterio
from shapely.geometry import box

from layers import DATA, EPSG, ITEM, RASTERS, RAW, SCENE, VECTORS, WINDOW


def require(ok, message):
    if not ok:
        raise ValueError(message)


def local():
    vectors, rasters = [], []
    for file, layers in VECTORS.items():
        for name, count in layers.items():
            df = gpd.read_file(DATA / file, layer=name)
            require(df.crs and df.crs.to_epsg() == EPSG and len(df) == count, name + ': unexpected CRS/count')
            require(not df.geometry.isna().any() and not df.geometry.is_empty.any() and df.geometry.is_valid.all(), name + ': missing or invalid geometry')
            if name == 'kecamatan':
                aoi = df.geometry.iloc[0]
            vectors.append(dict(file=str(DATA / file), layer=name, features=len(df)))
    m = json.loads((WINDOW / 'manifest.json').read_bytes())
    require(m['item'] == SCENE, 'manifest scene mismatch')
    bounds = [675220, 9113660, 682440, 9122560]
    require(box(*bounds).covers(aoi), 'AOI outside raster extent')
    for band, path in RASTERS.items():
        size = 20 if band == 'SCL' else 10
        with rasterio.open(path) as src:
            t = src.transform
            require(src.crs.to_epsg() == EPSG and list(src.bounds) == bounds and (t.a,t.b,t.c,t.d,t.e,t.f) == (size,0,bounds[0],0,-size,bounds[3]), band + ': grid mismatch')
            h = hashlib.sha256(path.read_bytes()).hexdigest()
            require(h == m['native_windows'][band]['sha256'], band + ': hash mismatch')
            rasters.append(dict(file=str(path), shape_rows_cols=src.shape, pixel_m=size, sha256=h))
    swir = {}
    for band, alias in [('B11','swir16'), ('B12','swir22')]:
        pattern = re.compile(r'(?:^|[^a-z0-9])(?:' + band + '|' + alias + r')(?:$|[^a-z0-9])', re.I)
        swir[band] = [str(p) for base in (RAW,WINDOW) for p in base.rglob('*') if p.is_file() and p.suffix.lower() in {'.tif','.tiff','.jp2','.vrt','.bin'} and pattern.search(str(p.relative_to(base)))]
    return dict(scene=SCENE, epsg=EPSG, vectors=vectors, rasters=rasters, bounds=bounds, aligned=True, aoi_covered=True, local_swir_files=swir)


def remote():
    import requests
    r = requests.get(ITEM, timeout=20)
    r.raise_for_status()
    item = r.json()
    require(item['id'] == SCENE and item['collection'] == 'sentinel-2-c1-l2a', 'wrong item')
    result = {}
    for key, band in [('swir16','B11'), ('swir22','B12')]:
        asset = item['assets'][key]
        require(asset['eo:bands'][0]['name'] == band and asset['gsd'] == 20, 'unexpected STAC mapping')
        url = asset['href']
        require(url.startswith('https://e84-earth-search-sentinel-data.s3.us-west-2.amazonaws.com/') and url.endswith('/' + SCENE + '/' + band + '.tif'), 'unexpected asset URL')
        head = requests.head(url, timeout=20)
        require(head.status_code == 200 and int(head.headers.get('Content-Length',0)) > 0, band + ': HEAD not verified: ' + str(head.status_code))
        result[band] = dict(key=key, gsd_m=asset['gsd'], url=url, head=head.status_code, bytes=int(head.headers['Content-Length']))
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--remote', action='store_true')
    args = p.parse_args()
    result = local()
    if args.remote:
        result['stac_item'] = ITEM
        result['remote_swir'] = remote()
    result['checked_utc'] = datetime.now(timezone.utc).isoformat()
    print(json.dumps(result, indent=2))
