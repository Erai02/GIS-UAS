"""Buat dan verifikasi proyek QGIS Tahap 5 (maps/klojen-tahap5.qgz) dengan PyQGIS.

Menggunakan maps/klojen-tahap4.qgz sebagai dasar (tanpa menimpa Tahap 3 atau Tahap 4),
menyusun 17 grup layer sesuai spesifikasi Tahap 5, simbologi tutupan lahan konsisten,
path relatif, tanpa kredensial database terbuka, dan membuka ulang untuk verifikasi penuh.
"""
import json
import os
from pathlib import Path
from uuid import uuid4

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('GDAL_PAM_ENABLED', 'NO')

from qgis.core import (
    Qgis,
    QgsApplication,
    QgsCategorizedSymbolRenderer,
    QgsColorRampShader,
    QgsContrastEnhancement,
    QgsFillSymbol,
    QgsLineSymbol,
    QgsMarkerSymbol,
    QgsMultiBandColorRenderer,
    QgsPalettedRasterRenderer,
    QgsProject,
    QgsRasterLayer,
    QgsRasterShader,
    QgsReferencedRectangle,
    QgsRendererCategory,
    QgsSingleBandPseudoColorRenderer,
    QgsVectorLayer,
)
from qgis.PyQt.QtGui import QColor

ROOT = Path(__file__).resolve().parents[2]
MAPS = ROOT / 'maps'
DATA = ROOT / 'data/processed'
S2_NATIVE = DATA / 'sentinel-native-windows/S2B_T49MFM_20261011T024748_L2A'
SENTINEL = DATA / 'sentinel'
INDICES = DATA / 'indices'
GLCM = DATA / 'glcm/w5'
TRAINING = DATA / 'training'
LANDCOVER = DATA / 'landcover'
SURVEY = DATA / 'survey'

app = QgsApplication([], False)
if os.getenv('QGIS_PREFIX_PATH'):
    app.setPrefixPath(os.environ['QGIS_PREFIX_PATH'], True)
app.initQgis()

p = QgsProject.instance()
if not p.read(str(MAPS / 'klojen-tahap4.qgz')) or p.crs().postgisSrid() != 32749:
    raise RuntimeError('Gagal membaca proyek dasar maps/klojen-tahap4.qgz')

# Capture reference extent from existing kecamatan layer before reorganizing tree
kec_layers = p.mapLayersByName('kecamatan')
if not kec_layers:
    raise RuntimeError('Layer kecamatan tidak ditemukan pada proyek Tahap 4')
klojen_extent = kec_layers[0].extent()
klojen_extent.scale(1.12)

# Save references to existing base layers from Tahap 3/4 so we can place them in clean 17 groups
existing_by_name = {lay.name(): lay for lay in p.mapLayers().values()}

# Clear layer tree nodes (keep layer objects in project registry, then reorganize cleanly)
tree = p.layerTreeRoot()
# Build a fresh project on top of exact CRS & relative path settings while preserving all valid data sources
crs = p.crs()
p.clear()
p.setCrs(crs)
p.setTitle('Klojen — Tahap 4.1 & Tahap 5: Validasi Survei, Sentinel-2, GLCM, dan Tutupan Lahan')
# Relative paths
p.writeEntry('Paths', '/Absolute', False)

tree = p.layerTreeRoot()
groups = {}
group_names = [
    '1. Batas administrasi',
    '2. Jaringan jalan',
    '3. Persimpangan',
    '4. POI',
    '5. Kepadatan penduduk',
    '6. Survei lapangan',
    '7. Status validasi survei',
    '8. Sentinel-2 asli',
    '9. True Color Composite',
    '10. False Color Composite',
    '11. Indeks spektral',
    '12. GLCM',
    '13. Sampel pelatihan',
    '14. Sampel pengujian',
    '15. Klasifikasi Random Forest',
    '16. Klasifikasi SVM',
    '17. Tutupan lahan kandidat',
]
for gn in group_names:
    groups[gn] = tree.addGroup(gn)


def add_vec(gname: str, path: Path, layer_name: str, display: str, visible: bool = False, subset: str | None = None):
    uri = f'{path.as_posix()}|layername={layer_name}|option:IMMUTABLE=YES'
    lay = QgsVectorLayer(uri, display, 'ogr')
    if not lay.isValid():
        raise RuntimeError(f'Vector layer invalid: {display} ({uri})')
    if subset and not lay.setSubsetString(subset):
        raise RuntimeError(f'Subset gagal: {display}')
    lay.setReadOnly(True)
    p.addMapLayer(lay, False)
    groups[gname].addLayer(lay).setItemVisibilityChecked(visible)
    return lay


def add_ras(gname: str, path: Path, display: str, visible: bool = False):
    lay = QgsRasterLayer(path.as_posix(), display, 'gdal')
    if not lay.isValid():
        raise RuntimeError(f'Raster layer invalid: {display} ({path})')
    p.addMapLayer(lay, False)
    groups[gname].addLayer(lay).setItemVisibilityChecked(visible)
    return lay


def style_categorized_point(lay, field: str, items: list[tuple], size: str = '2.4'):
    cats = []
    for val, label, color in items:
        sym = QgsMarkerSymbol.createSimple({'name': 'circle', 'size': size, 'outline_width': '0.18', 'outline_color': '#ffffff'})
        sym.setColor(QColor(color))
        cats.append(QgsRendererCategory(val, sym, label))
    lay.setRenderer(QgsCategorizedSymbolRenderer(field, cats))


def style_landcover_raster(lay):
    classes = [
        QgsPalettedRasterRenderer.Class(1, QColor('#d9534f'), '1 · Area terbangun / kedap air'),
        QgsPalettedRasterRenderer.Class(2, QColor('#2e9e5b'), '2 · Vegetasi'),
        QgsPalettedRasterRenderer.Class(3, QColor('#c99a45'), '3 · Lahan terbuka'),
    ]
    lay.setRenderer(QgsPalettedRasterRenderer(lay.dataProvider(), 1, classes))


def style_pseudocolor(lay, stops: list[tuple[float, str, str]]):
    shader = QgsRasterShader()
    ramp = QgsColorRampShader()
    ramp.setColorRampType(QgsColorRampShader.Interpolated)
    ramp.setColorRampItemList([QgsColorRampShader.ColorRampItem(v, QColor(c), lbl) for v, c, lbl in stops])
    shader.setRasterShaderFunction(ramp)
    lay.setRenderer(QgsSingleBandPseudoColorRenderer(lay.dataProvider(), 1, shader))


def style_rgb_u8(lay):
    ren = QgsMultiBandColorRenderer(lay.dataProvider(), 1, 2, 3)
    for b_idx, set_ce in [(1, ren.setRedContrastEnhancement), (2, ren.setGreenContrastEnhancement), (3, ren.setBlueContrastEnhancement)]:
        ce = QgsContrastEnhancement(Qgis.DataType.Byte)
        ce.setMinimumValue(1)
        ce.setMaximumValue(255)
        ce.setContrastEnhancementAlgorithm(QgsContrastEnhancement.StretchToMinimumMaximum)
        set_ce(ce)
    lay.setRenderer(ren)


# 1. Batas administrasi
kec_l = add_vec('1. Batas administrasi', DATA / 'boundary-klojen.gpkg', 'kecamatan', 'Batas Kecamatan Klojen', visible=True)
kec_sym = QgsFillSymbol.createSimple({'color': '0,0,0,0', 'outline_color': '#f5c518', 'outline_width': '0.9'})
kec_l.renderer().setSymbol(kec_sym)
kel_l = add_vec('1. Batas administrasi', DATA / 'boundary-klojen.gpkg', 'kelurahan', 'Batas Kelurahan (11)', visible=True)
kel_sym = QgsFillSymbol.createSimple({'color': '0,0,0,0', 'outline_color': '#475569', 'outline_width': '0.35', 'outline_style': 'dash'})
kel_l.renderer().setSymbol(kel_sym)

# 2. Jaringan jalan
jln_l = add_vec('2. Jaringan jalan', DATA / 'osm-klojen.gpkg', 'jalan', 'Jaringan Jalan OSM (3.163)', visible=False)
jln_l.renderer().setSymbol(QgsLineSymbol.createSimple({'color': '#64748b', 'width': '0.28'}))

# 3. Persimpangan
smp_l = add_vec('3. Persimpangan', DATA / 'osm-klojen.gpkg', 'simpang', 'Persimpangan Jalan OSM (2.246)', visible=False)
smp_l.renderer().setSymbol(QgsMarkerSymbol.createSimple({'name': 'circle', 'size': '1.2', 'color': '#475569', 'outline_width': '0'}))

# 4. POI
poi_l = add_vec('4. POI', DATA / 'osm-klojen.gpkg', 'poi', 'POI OSM (1.788)', visible=False)
poi_l.renderer().setSymbol(QgsMarkerSymbol.createSimple({'name': 'diamond', 'size': '1.6', 'color': '#2563eb', 'outline_width': '0.1'}))

# 5. Kepadatan penduduk
pdd_l = add_vec('5. Kepadatan penduduk', DATA / 'penduduk-klojen-2025.gpkg', 'penduduk_kelurahan', 'Kepadatan Penduduk 2025 Sem I (11)', visible=False)

# 6. Survei lapangan
sv_all = add_vec('6. Survei lapangan', SURVEY / 'survei-validasi-t41.gpkg', 'survei_validasi_t41', 'Seluruh Titik Survei (101)', visible=False)
style_categorized_point(sv_all, 'surveyor', [('A', 'Surveyor A', '#0072B2'), ('B', 'Surveyor B', '#E69F00'), ('C', 'Surveyor C', '#009E73'), ('D', 'Surveyor D', '#CC79A7')])
seq_l = add_vec('6. Survei lapangan', SURVEY / 'garis-urutan-kunjungan-survei.gpkg', 'garis_urutan_kunjungan_survei', 'Garis Urutan Kunjungan Survei (Bukan GPS Track Asli)', visible=False)
seq_l.renderer().setSymbol(QgsLineSymbol.createSimple({'color': '#0ea5e9', 'width': '0.5', 'line_style': 'dot'}))

# 7. Status validasi survei
st_wp = add_vec('7. Status validasi survei', SURVEY / 'survei-validasi-t41.gpkg', 'survei_validasi_t41', 'Kandidat Evaluasi WP Inklusif T4.1 (95)', visible=True, subset='"layak_wp_inklusif" = 1')
st_wp.renderer().setSymbol(QgsMarkerSymbol.createSimple({'name': 'circle', 'size': '2.2', 'color': '#178463', 'outline_color': '#ffffff', 'outline_width': '0.2'}))
st_an = add_vec('7. Status validasi survei', SURVEY / 'survei-validasi-t41.gpkg', 'survei_validasi_t41', 'Anomali Identitas / Batas Kec (6)', visible=True, subset='"layak_wp_inklusif" = 0')
st_an.renderer().setSymbol(QgsMarkerSymbol.createSimple({'name': 'triangle', 'size': '2.8', 'color': '#dc2626', 'outline_color': '#ffffff', 'outline_width': '0.2'}))
st_adm = add_vec('7. Status validasi survei', SURVEY / 'survei-validasi-t41.gpkg', 'survei_validasi_t41', 'Status Atribut Administrasi T4.1', visible=False)
style_categorized_point(st_adm, 'valid_atribut_administrasi', [
    ('cocok_big_aman', 'Cocok BIG & aman', '#16a34a'),
    ('cocok_big_gps_sentuh_batas_kelurahan', 'Cocok BIG (GPS sentuh batas kelurahan)', '#eab308'),
    ('berbeda_kelurahan_pakai_big', 'Beda kelurahan form (pakai BIG)', '#f97316'),
    ('radius_gps_sentuh_batas_kecamatan', 'GPS sentuh batas kecamatan', '#dc2626'),
])

# 8. Sentinel-2 asli
for b, fn in [('B02 (10m)', 'B02_window_10m.tif'), ('B03 (10m)', 'B03_window_10m.tif'), ('B04 (10m)', 'B04_window_10m.tif'),
              ('B08 (10m)', 'B08_window_10m.tif'), ('B11 SWIR1 (20m)', 'B11_window_20m.tif'), ('B12 SWIR2 (20m)', 'B12_window_20m.tif'),
              ('SCL QA (20m)', 'SCL_window_20m.tif')]:
    fp = S2_NATIVE / fn
    if fp.is_file():
        add_ras('8. Sentinel-2 asli', fp, f'Sentinel-2B Asli {b}', visible=False)

# 9. True Color Composite
tcc_l = add_ras('9. True Color Composite', SENTINEL / 'tcc_klojen_10m.tif', 'True Color Composite (R=B04, G=B03, B=B02)', visible=True)
style_rgb_u8(tcc_l)

# 10. False Color Composite
fcc_l = add_ras('10. False Color Composite', SENTINEL / 'fcc_klojen_10m.tif', 'False Color Composite (R=B08, G=B04, B=B03)', visible=False)
style_rgb_u8(fcc_l)

# 11. Indeks spektral
ndvi_l = add_ras('11. Indeks spektral', INDICES / 'ndvi_10m.tif', 'NDVI (10m)', visible=False)
style_pseudocolor(ndvi_l, [(-0.2, '#8b4513', '-0.2'), (0.1, '#e5d8b0', '0.1'), (0.3, '#a6d96a', '0.3'), (0.6, '#1a9641', '0.6'), (0.9, '#00441b', '0.9')])
if (INDICES / 'ndbi_10m.tif').is_file():
    ndbi_l = add_ras('11. Indeks spektral', INDICES / 'ndbi_10m.tif', 'NDBI (10m dari B11 20m)', visible=False)
    style_pseudocolor(ndbi_l, [(-0.4, '#2166ac', '-0.4'), (0.0, '#f7f7f7', '0.0'), (0.2, '#f4a582', '0.2'), (0.5, '#b2182b', '0.5')])
ndwi_l = add_ras('11. Indeks spektral', INDICES / 'ndwi_10m.tif', 'NDWI (10m)', visible=False)
style_pseudocolor(ndwi_l, [(-0.6, '#b2182b', '-0.6'), (-0.2, '#f7f7f7', '-0.2'), (0.1, '#67a9cf', '0.1'), (0.5, '#053061', '0.5')])

# 12. GLCM
for gfeat, glabel in [('contrast', 'GLCM B08 5x5 Contrast'), ('homogeneity', 'GLCM B08 5x5 Homogeneity'),
                      ('energy', 'GLCM B08 5x5 Energy'), ('glcm_entropy', 'GLCM B08 5x5 Entropy Tekstur'),
                      ('correlation', 'GLCM B08 5x5 Correlation')]:
    gp = GLCM / f'glcm_b08_w5_{gfeat}.tif'
    if gp.is_file():
        add_ras('12. GLCM', gp, glabel, visible=False)

# 13. Sampel pelatihan
trn_l = add_vec('13. Sampel pelatihan', TRAINING / 'training_samples.gpkg', 'training_samples', 'Sampel Pelatihan (ESA WorldCover 2021 Weak Ref)', visible=False)
style_categorized_point(trn_l, 'class_code', [(1, '1 · Area terbangun', '#d9534f'), (2, '2 · Vegetasi', '#2e9e5b'), (3, '3 · Lahan terbuka', '#c99a45')], size='1.8')

# 14. Sampel pengujian
tst1 = add_vec('14. Sampel pengujian', SURVEY / 'survei-validasi-t41.gpkg', 'survei_validasi_t41', 'Sampel Uji Independen Tier 1 (GPS ≤10m)', visible=False, subset='"layak_uji_citra_tier1" = 1')
style_categorized_point(tst1, 'tutupan', [
    ('area terbangun atau permukaan kedap air', 'Area terbangun', '#d9534f'),
    ('vegetasi', 'Vegetasi', '#2e9e5b'),
    ('lahan terbuka', 'Lahan terbuka', '#c99a45'),
], size='3.0')
tst2 = add_vec('14. Sampel pengujian', SURVEY / 'survei-validasi-t41.gpkg', 'survei_validasi_t41', 'Sampel Uji Independen Tier 2 (Homogen ≤20m)', visible=False, subset='"layak_uji_citra_tier2" = 1')
style_categorized_point(tst2, 'tutupan', [
    ('area terbangun atau permukaan kedap air', 'Area terbangun', '#d9534f'),
    ('vegetasi', 'Vegetasi', '#2e9e5b'),
    ('lahan terbuka', 'Lahan terbuka', '#c99a45'),
], size='2.8')

# 15. Klasifikasi Random Forest
rf_l = add_ras('15. Klasifikasi Random Forest', LANDCOVER / 'landcover-random-forest.tif', 'Klasifikasi Tutupan Lahan — Random Forest (10m)', visible=False)
style_landcover_raster(rf_l)

# 16. Klasifikasi SVM
svm_l = add_ras('16. Klasifikasi SVM', LANDCOVER / 'landcover-svm.tif', 'Klasifikasi Tutupan Lahan — SVM RBF (10m)', visible=False)
style_landcover_raster(svm_l)

# 17. Tutupan lahan kandidat
cand_l = add_ras('17. Tutupan lahan kandidat', LANDCOVER / 'landcover-kandidat-c4.tif', 'Tutupan Lahan Kandidat C4 (Raster 10m)', visible=True)
style_landcover_raster(cand_l)
cand_l.renderer().setOpacity(0.72)

diff_l = add_ras('17. Tutupan lahan kandidat', LANDCOVER / 'landcover-diff-rf-vs-svm.tif', 'Perbedaan Prediksi RF vs SVM (1=Sama, 2=Beda)', visible=False)
diff_l.setRenderer(QgsPalettedRasterRenderer(diff_l.dataProvider(), 1, [
    QgsPalettedRasterRenderer.Class(1, QColor('#cbd5e1'), '1 · RF & SVM Sepakat'),
    QgsPalettedRasterRenderer.Class(2, QColor('#9333ea'), '2 · RF & SVM Berbeda'),
]))

if (LANDCOVER / 'tutupan-lahan-kandidat.gpkg').is_file():
    poly_l = add_vec('17. Tutupan lahan kandidat', LANDCOVER / 'tutupan-lahan-kandidat.gpkg', 'tutupan_lahan_kandidat', 'Tutupan Lahan Kandidat (Poligon)', visible=False)
    cats = []
    for code, lbl, col in [(1, '1 · Area terbangun', '#d9534f'), (2, '2 · Vegetasi', '#2e9e5b'), (3, '3 · Lahan terbuka', '#c99a45')]:
        s = QgsFillSymbol.createSimple({'color': col, 'outline_style': 'no'})
        cats.append(QgsRendererCategory(code, s, lbl))
    poly_l.setRenderer(QgsCategorizedSymbolRenderer('kode_kelas', cats))

p.viewSettings().setDefaultViewExtent(QgsReferencedRectangle(klojen_extent, p.crs()))

total_layers = len(p.mapLayers())
layer_names = sorted(lay.name() for lay in p.mapLayers().values())
tmp = MAPS / ('.tahap5-' + uuid4().hex + '.qgz')
target = MAPS / 'klojen-tahap5.qgz'


def verify_reopen(path: Path) -> None:
    p.clear()
    if not p.read(str(path)):
        raise RuntimeError(f'Gagal membuka ulang {path}')
    if p.crs().postgisSrid() != 32749:
        raise RuntimeError(f'CRS proyek bukan EPSG:32749: {p.crs().postgisSrid()}')
    if len(p.mapLayers()) != total_layers:
        raise RuntimeError(f'Jumlah layer berubah: {len(p.mapLayers())} vs {total_layers}')
    invalid = [lay.name() for lay in p.mapLayers().values() if not lay.isValid()]
    if invalid:
        raise RuntimeError(f'Layer invalid setelah dibuka ulang: {invalid}')
    # Ensure no embedded PostgreSQL password exists anywhere in project layer sources
    for lay in p.mapLayers().values():
        src = lay.source().lower()
        if 'password=' in src:
            raise RuntimeError(f'Password ditemukan dalam sumber layer: {lay.name()}')


try:
    if not p.write(str(tmp)):
        raise RuntimeError('Gagal menulis file sementara QGZ Tahap 5')
    verify_reopen(tmp)
    p.clear()
    os.replace(tmp, target)
    verify_reopen(target)
finally:
    p.clear()
    tmp.unlink(missing_ok=True)

qa = {
    'project': 'maps/klojen-tahap5.qgz',
    'epsg': 32749,
    'groups': len(group_names),
    'layers': total_layers,
    'all_valid_after_reopen': True,
    'no_embedded_db_password': True,
    'layer_names': layer_names,
}
(LANDCOVER / 'qa-qgis-tahap5.json').write_text(json.dumps(qa, indent=2, ensure_ascii=False), encoding='utf-8')
print(f'QGZ Tahap 5 OK: {len(group_names)} grup, {total_layers} layer valid (reopened & verified), EPSG:32749', flush=True)
