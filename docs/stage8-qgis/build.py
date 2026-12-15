"""Buat dan verifikasi proyek QGIS Tahap 8 (maps/klojen-tahap8.qgz) dengan PyQGIS.

Berbasis maps/klojen-tahap5.qgz (mempertahankan Tahap 3, 4, 5), menambahkan 9 grup Tahap 6-8:
1. Raster mentah C1–C5
2. Raster skor C1–C5
3. Weighted Product AHP (tampilan default aktif: Merah=Rendah, Kuning=Sedang, Hijau=Tinggi)
4. Weighted Product Entropy
5. Perbandingan AHP dan Entropy
6. Skenario sensitivitas (10 skenario)
7. Frekuensi perubahan kelas (0–10 + zona Tinggi stabil)
8. Zona kesesuaian PostGIS (GeoPackage mirror + 15 lokasi kandidat)
9. Ringkasan kelas per kelurahan (11 kelurahan PCA)
"""
import json
import os
from pathlib import Path
from uuid import uuid4

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('GDAL_PAM_ENABLED', 'NO')

from qgis.core import (
    QgsApplication,
    QgsCategorizedSymbolRenderer,
    QgsColorRampShader,
    QgsFillSymbol,
    QgsGraduatedSymbolRenderer,
    QgsMarkerSymbol,
    QgsPalettedRasterRenderer,
    QgsProject,
    QgsRasterLayer,
    QgsRasterShader,
    QgsReferencedRectangle,
    QgsRendererCategory,
    QgsRendererRange,
    QgsSingleBandPseudoColorRenderer,
    QgsVectorLayer,
)
from qgis.PyQt.QtGui import QColor

ROOT = Path(__file__).resolve().parents[2]
MAPS = ROOT / 'maps'
CRIT = ROOT / 'data/processed/criteria'
WP = ROOT / 'data/processed/wp'

app = QgsApplication([], False)
if os.getenv('QGIS_PREFIX_PATH'):
    app.setPrefixPath(os.environ['QGIS_PREFIX_PATH'], True)
app.initQgis()

p = QgsProject.instance()
if not p.read(str(MAPS / 'klojen-tahap5.qgz')) or p.crs().postgisSrid() != 32749:
    raise RuntimeError('Gagal membaca proyek dasar maps/klojen-tahap5.qgz')

# Turn off Tutupan lahan kandidat & survei default so WP-AHP baseline is primary default view (keep boundaries & TCC)
tree = p.layerTreeRoot()
for node in tree.findLayers():
    name = node.name()
    if name in ('Batas Kecamatan Klojen', 'Batas Kelurahan (11)', 'True Color Composite (R=B04, G=B03, B=B02)'):
        node.setItemVisibilityChecked(True)
    else:
        node.setItemVisibilityChecked(False)

p.setTitle('Klojen — Tahap 6–8: Kriteria C1–C5, Weighted Product (AHP & Entropy), dan Sensitivitas')
p.writeEntry('Paths', '/Absolute', False)

new_group_names = [
    '18. Raster mentah C1–C5',
    '19. Raster skor C1–C5',
    '20. Weighted Product AHP',
    '21. Weighted Product Entropy',
    '22. Perbandingan AHP dan Entropy',
    '23. Skenario sensitivitas',
    '24. Frekuensi perubahan kelas',
    '25. Zona kesesuaian PostGIS',
    '26. Ringkasan kelas per kelurahan',
]
groups = {}
for idx, gn in enumerate(new_group_names):
    # Insert at top of tree in logical reading order so WP-AHP & Tahap 6-8 are immediately accessible
    groups[gn] = tree.insertGroup(idx, gn)


def add_ras(gname: str, path: Path, display: str, visible: bool = False):
    lay = QgsRasterLayer(path.as_posix(), display, 'gdal')
    if not lay.isValid():
        raise RuntimeError(f'Raster invalid: {display} ({path})')
    p.addMapLayer(lay, False)
    groups[gname].addLayer(lay).setItemVisibilityChecked(visible)
    return lay


def add_vec(gname: str, path: Path, layer_name: str, display: str, visible: bool = False):
    uri = f'{path.as_posix()}|layername={layer_name}|option:IMMUTABLE=YES'
    lay = QgsVectorLayer(uri, display, 'ogr')
    if not lay.isValid():
        raise RuntimeError(f'Vector invalid: {display} ({uri})')
    lay.setReadOnly(True)
    p.addMapLayer(lay, False)
    groups[gname].addLayer(lay).setItemVisibilityChecked(visible)
    return lay


def style_score_1_5(lay):
    classes = [
        QgsPalettedRasterRenderer.Class(1, QColor('#d7191c'), '1 · Sangat tidak sesuai'),
        QgsPalettedRasterRenderer.Class(2, QColor('#fdae61'), '2 · Tidak sesuai'),
        QgsPalettedRasterRenderer.Class(3, QColor('#ffffbf'), '3 · Cukup sesuai'),
        QgsPalettedRasterRenderer.Class(4, QColor('#a6d96a'), '4 · Sesuai'),
        QgsPalettedRasterRenderer.Class(5, QColor('#1a9641'), '5 · Sangat sesuai'),
    ]
    lay.setRenderer(QgsPalettedRasterRenderer(lay.dataProvider(), 1, classes))


def style_wp_3class(lay, opacity: float = 0.85):
    classes = [
        QgsPalettedRasterRenderer.Class(1, QColor('#d73027'), '1 · Rendah'),
        QgsPalettedRasterRenderer.Class(2, QColor('#fee08b'), '2 · Sedang'),
        QgsPalettedRasterRenderer.Class(3, QColor('#1a9850'), '3 · Tinggi'),
    ]
    ren = QgsPalettedRasterRenderer(lay.dataProvider(), 1, classes)
    ren.setOpacity(opacity)
    lay.setRenderer(ren)


def style_pseudocolor(lay, stops: list[tuple[float, str, str]]):
    shader = QgsRasterShader()
    ramp = QgsColorRampShader()
    ramp.setColorRampType(QgsColorRampShader.Interpolated)
    ramp.setColorRampItemList([QgsColorRampShader.ColorRampItem(v, QColor(c), lbl) for v, c, lbl in stops])
    shader.setRasterShaderFunction(ramp)
    lay.setRenderer(QgsSingleBandPseudoColorRenderer(lay.dataProvider(), 1, shader))


# 18. Raster mentah C1-C5
for fn, lbl in [
    ('c1_raw_dist_m.tif', 'C1 Mentah — Jarak Pusat Aktivitas (m)'),
    ('c2_raw_density_km2.tif', 'C2 Mentah — Kepadatan Penduduk (jiwa/km²)'),
    ('c3_raw_dist_m.tif', 'C3 Mentah — Jarak Jalan Bermotor (m)'),
    ('c4_raw_landcover_class.tif', 'C4 Mentah — Kelas Tutupan Lahan SVM'),
    ('c5_raw_dist_m.tif', 'C5 Mentah — Jarak Persimpangan (m)'),
]:
    add_ras('18. Raster mentah C1–C5', CRIT / 'raw' / fn, lbl, visible=False)

# 19. Raster skor C1-C5
for i, lbl in [
    (1, 'C1 Skor (1–5) — Pusat Aktivitas'),
    (2, 'C2 Skor (1–5) — Kepadatan Penduduk'),
    (3, 'C3 Skor (1–5) — Aksesibilitas Jalan'),
    (4, 'C4 Skor (1–5) — Tutupan Lahan'),
    (5, 'C5 Skor (1–5) — Jarak Persimpangan'),
]:
    l = add_ras('19. Raster skor C1–C5', CRIT / 'scored' / f'c{i}_score.tif', lbl, visible=False)
    style_score_1_5(l)

# 20. Weighted Product AHP (PRIMARY DEFAULT VISIBLE!)
wp_ahp_cls = add_ras('20. Weighted Product AHP', WP / 'ahp/wp-ahp-class.tif', 'Kesesuaian WP-AHP Baseline (1=Rendah, 2=Sedang, 3=Tinggi)', visible=True)
style_wp_3class(wp_ahp_cls, opacity=0.82)
wp_ahp_s = add_ras('20. Weighted Product AHP', WP / 'ahp/wp-ahp-S.tif', 'WP-AHP Nilai S (float64)', visible=False)
style_pseudocolor(wp_ahp_s, [(1.2, '#d73027', '1.2'), (2.5, '#fdae61', '2.5'), (3.5, '#ffffbf', '3.5'), (4.5, '#1a9850', '4.5')])
add_ras('20. Weighted Product AHP', WP / 'ahp/wp-ahp-V.tif', 'WP-AHP Nilai V (float64)', visible=False)

# 21. Weighted Product Entropy
wp_ent_cls = add_ras('21. Weighted Product Entropy', WP / 'entropy/wp-entropy-class.tif', 'Kesesuaian WP-Entropy (Ambang Baseline Tetap)', visible=False)
style_wp_3class(wp_ent_cls, opacity=0.82)
add_ras('21. Weighted Product Entropy', WP / 'entropy/wp-entropy-S.tif', 'WP-Entropy Nilai S (float64)', visible=False)
add_ras('21. Weighted Product Entropy', WP / 'entropy/wp-entropy-V.tif', 'WP-Entropy Nilai V (float64)', visible=False)

# 22. Perbandingan AHP dan Entropy
chg = add_ras('22. Perbandingan AHP dan Entropy', WP / 'comparison/wp-ahp-entropy-class-change.tif', 'Perbedaan Kelas WP-AHP vs WP-Entropy', visible=False)
chg.setRenderer(QgsPalettedRasterRenderer(chg.dataProvider(), 1, [
    QgsPalettedRasterRenderer.Class(1, QColor('#cbd5e1'), '1 · Kelas sama'),
    QgsPalettedRasterRenderer.Class(2, QColor('#2563eb'), '2 · Naik di Entropy'),
    QgsPalettedRasterRenderer.Class(3, QColor('#dc2626'), '3 · Turun di Entropy'),
]))

# 23. Skenario sensitivitas (all 10 OAT scenarios)
sens_m = json.loads((WP / 'sensitivity/sensitivity_manifest.json').read_text(encoding='utf-8'))
for sc in sens_m['scenarios']:
    sl = add_ras('23. Skenario sensitivitas', ROOT / sc['class_raster'], f"Sensitivitas {sc['scenario']} (berubah {sc['changed_pct']:.2f}%)", visible=False)
    style_wp_3class(sl, opacity=0.82)

# 24. Frekuensi perubahan kelas
freq_l = add_ras('24. Frekuensi perubahan kelas', WP / 'sensitivity/wp-sensitivity-change-frequency.tif', 'Frekuensi Perubahan Kelas (0–10 Skenario)', visible=False)
style_pseudocolor(freq_l, [(0, '#f1f5f9', '0 (Stabil)'), (1, '#fde68a', '1'), (3, '#fb923c', '3'), (6, '#ef4444', '6'), (10, '#7f1d1d', '10')])
sh_l = add_ras('24. Frekuensi perubahan kelas', WP / 'sensitivity/wp-stable-high-zones.tif', 'Zona Kelas Tinggi Stabil (0/10 Perubahan)', visible=False)
sh_l.setRenderer(QgsPalettedRasterRenderer(sh_l.dataProvider(), 1, [
    QgsPalettedRasterRenderer.Class(1, QColor('#15803d'), '1 · Kelas Tinggi Stabil (0/10)'),
    QgsPalettedRasterRenderer.Class(2, QColor('#e2e8f0'), '2 · Lainnya'),
]))

# 25. Zona kesesuaian PostGIS (GeoPackage mirror + 15 kandidat lokasi)
z_ahp = add_vec('25. Zona kesesuaian PostGIS', WP / 'ahp/wp-ahp-zona.gpkg', 'wp_hasil_ahp', 'Zona Kesesuaian WP-AHP (Poligon)', visible=False)
z_cats = []
for code, lbl, col in [(1, '1 · Rendah', '#d73027'), (2, '2 · Sedang', '#fee08b'), (3, '3 · Tinggi', '#1a9850')]:
    z_cats.append(QgsRendererCategory(code, QgsFillSymbol.createSimple({'color': col, 'outline_style': 'no'}), lbl))
z_ahp.setRenderer(QgsCategorizedSymbolRenderer('kode_kelas', z_cats))

loc15 = add_vec('25. Zona kesesuaian PostGIS', WP / 'prep_tahap12_kandidat_15_lokasi.gpkg', 'kandidat_15_lokasi', 'Kandidat Awal 15 Lokasi Kelas Tinggi (Tahap 12)', visible=True)
loc15.renderer().setSymbol(QgsMarkerSymbol.createSimple({'name': 'star', 'size': '4.0', 'color': '#1d4ed8', 'outline_color': '#ffffff', 'outline_width': '0.3'}))

# 26. Ringkasan kelas per kelurahan
kel_pca = add_vec('26. Ringkasan kelas per kelurahan', WP / 'prep_tahap9_pca_kelurahan.gpkg', 'pca_kelurahan', 'Ringkasan Kesesuaian & Indikator PCA (11 Kelurahan)', visible=False)
ranges = [
    QgsRendererRange(0.0, 25.0, QgsFillSymbol.createSimple({'color': '#fee5d9', 'outline_color': '#475569', 'outline_width': '0.3'}), '< 25% Tinggi'),
    QgsRendererRange(25.0, 45.0, QgsFillSymbol.createSimple({'color': '#fcae91', 'outline_color': '#475569', 'outline_width': '0.3'}), '25–45% Tinggi'),
    QgsRendererRange(45.0, 65.0, QgsFillSymbol.createSimple({'color': '#74c476', 'outline_color': '#475569', 'outline_width': '0.3'}), '45–65% Tinggi'),
    QgsRendererRange(65.0, 100.0, QgsFillSymbol.createSimple({'color': '#006d2c', 'outline_color': '#475569', 'outline_width': '0.3'}), '> 65% Tinggi'),
]
kel_pca.setRenderer(QgsGraduatedSymbolRenderer('pct_kelas_tinggi', ranges))

# Set default view extent to Kecamatan Klojen
kec_l = p.mapLayersByName('Batas Kecamatan Klojen')[0]
ext = kec_l.extent()
ext.scale(1.12)
p.viewSettings().setDefaultViewExtent(QgsReferencedRectangle(ext, p.crs()))

total_layers = len(p.mapLayers())
tmp = MAPS / ('.tahap8-' + uuid4().hex + '.qgz')
target = MAPS / 'klojen-tahap8.qgz'


def verify_reopen(path: Path) -> None:
    p.clear()
    if not p.read(str(path)):
        raise RuntimeError(f'Gagal membuka ulang {path}')
    if p.crs().postgisSrid() != 32749:
        raise RuntimeError(f'CRS proyek bukan EPSG:32749')
    if len(p.mapLayers()) != total_layers:
        raise RuntimeError(f'Jumlah layer berubah: {len(p.mapLayers())} vs {total_layers}')
    bad = [lay.name() for lay in p.mapLayers().values() if not lay.isValid()]
    if bad:
        raise RuntimeError(f'Layer invalid setelah dibuka ulang: {bad}')
    for lay in p.mapLayers().values():
        if 'password=' in lay.source().lower():
            raise RuntimeError(f'Password ditemukan pada sumber layer: {lay.name()}')


try:
    if not p.write(str(tmp)):
        raise RuntimeError('Gagal menulis QGZ sementara')
    verify_reopen(tmp)
    p.clear()
    os.replace(tmp, target)
    verify_reopen(target)
finally:
    p.clear()
    tmp.unlink(missing_ok=True)

qa = {
    'project': 'maps/klojen-tahap8.qgz',
    'epsg': 32749,
    'total_groups': 26,
    'new_tahap8_groups': len(new_group_names),
    'total_layers': total_layers,
    'all_valid_after_reopen': True,
    'no_embedded_db_password': True,
}
(WP / 'qa-qgis-tahap8.json').write_text(json.dumps(qa, indent=2, ensure_ascii=False), encoding='utf-8')
print(f'QGZ Tahap 8 OK: 26 grup (9 grup baru Tahap 6–8), {total_layers} layer valid (reopened & verified), EPSG:32749', flush=True)
