"""Buat dan verifikasi proyek QGIS Tahap 11 (maps/klojen-tahap11.qgz) menggunakan PyQGIS.

Berbasis maps/klojen-tahap8.qgz (mempertahankan Tahap 3, 4, 5, 6–8), menambahkan 10 grup Tahap 9–11:
  27. Global Moran's I dan spatial lag
  28. LISA (Klaster FDR & Raw)
  29. Signifikansi LISA (p-value & q-value FDR)
  30. Ringkasan LISA per kelurahan
  31. PCA (Skor PC1 & PC2)
  32. Klaster PCA (PC1)
  33. Titik evaluasi klasifikasi (anonim, n=19)
  34. Titik evaluasi WP (anonim, n=95)
  35. Perbedaan prediksi dan observasi WP
  36. Kandidat lokasi rekomendasi (KND_01–KND_15)

Path relatif, CRS EPSG:32749, tanpa kredensial/password tertanam.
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
    QgsRendererCategory,
    QgsRendererRange,
    QgsSingleBandPseudoColorRenderer,
    QgsVectorLayer,
)
from qgis.PyQt.QtGui import QColor

ROOT = Path(__file__).resolve().parents[2]
MAPS = ROOT / 'maps'
STATS = ROOT / 'data/processed/spatial_stats'
EVAL = ROOT / 'data/processed/evaluation'
WP = ROOT / 'data/processed/wp'

app = QgsApplication([], False)
if os.getenv('QGIS_PREFIX_PATH'):
    app.setPrefixPath(os.environ['QGIS_PREFIX_PATH'], True)
app.initQgis()

p = QgsProject.instance()
if not p.read(str(MAPS / 'klojen-tahap8.qgz')) or p.crs().postgisSrid() != 32749:
    raise RuntimeError('Gagal membaca proyek dasar maps/klojen-tahap8.qgz')

tree = p.layerTreeRoot()
for node in tree.findLayers():
    name = node.name()
    if name in ('Batas Kecamatan Klojen', 'Batas Kelurahan (11)', 'True Color Composite (R=B04, G=B03, B=B02)'):
        node.setItemVisibilityChecked(True)
    else:
        node.setItemVisibilityChecked(False)

p.setTitle("Klojen — Tahap 9–11: Moran's I, LISA (FDR), PCA, Evaluasi Akurasi, dan Rekomendasi WebGIS")
p.writeEntry('Paths', '/Absolute', False)

new_group_names = [
    "27. Global Moran's I dan spatial lag",
    '28. LISA',
    '29. Signifikansi LISA',
    '30. Ringkasan LISA per kelurahan',
    '31. PCA',
    '32. Klaster PCA',
    '33. Titik evaluasi klasifikasi',
    '34. Titik evaluasi WP',
    '35. Perbedaan prediksi dan observasi',
    '36. Kandidat lokasi rekomendasi',
]
groups = {}
for idx, gn in enumerate(new_group_names):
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


def style_lisa_raster(lay, opacity: float = 0.85):
    classes = [
        QgsPalettedRasterRenderer.Class(0, QColor('#d1d5db'), '0 · Tidak signifikan'),
        QgsPalettedRasterRenderer.Class(1, QColor('#dc2626'), '1 · High-High (Hotspot)'),
        QgsPalettedRasterRenderer.Class(2, QColor('#2563eb'), '2 · Low-Low (Coldspot)'),
        QgsPalettedRasterRenderer.Class(3, QColor('#f472b6'), '3 · High-Low (Outlier)'),
        QgsPalettedRasterRenderer.Class(4, QColor('#93c5fd'), '4 · Low-High (Outlier)'),
    ]
    lay.setRenderer(QgsPalettedRasterRenderer(lay.dataProvider(), 1, classes))
    lay.renderer().setOpacity(opacity)


def style_pseudocolor(lay, stops: list[tuple[float, str, str]], opacity: float = 0.85):
    stats = lay.dataProvider().bandStatistics(1)
    vmin = float(stats.minimumValue) if stats.minimumValue == stats.minimumValue else float(stops[0][0])
    vmax = float(stats.maximumValue) if stats.maximumValue == stats.maximumValue else float(stops[-1][0])
    cmin = min(vmin, float(stops[0][0]))
    cmax = max(vmax, float(stops[-1][0]))

    shader = QgsRasterShader()
    ramp = QgsColorRampShader(cmin, cmax)
    ramp.setColorRampType(QgsColorRampShader.Interpolated)
    items = [QgsColorRampShader.ColorRampItem(val, QColor(hex_c), lbl) for val, hex_c, lbl in stops]
    ramp.setColorRampItemList(items)
    shader.setRasterShaderFunction(ramp)
    rend = QgsSingleBandPseudoColorRenderer(lay.dataProvider(), 1, shader)
    rend.setClassificationMin(cmin)
    rend.setClassificationMax(cmax)
    rend.setOpacity(opacity)
    lay.setRenderer(rend)


# 27. Global Moran's I & spatial lag (gunakan min/max aktual terhitung agar legenda tidak bernilai nan)
l_lag = add_ras("27. Global Moran's I dan spatial lag", STATS / 'moran-spatial-lag.tif', 'Spatial Lag Nilai V WP-AHP (W·z, Queen)', visible=False)
style_pseudocolor(l_lag, [(-3.55, '#1d4ed8', 'Lag Rendah (-3,55)'), (0.0, '#f8fafc', 'Netral (0,00)'), (2.10, '#b91c1c', 'Lag Tinggi (+2,10)')])
l_loci = add_ras("27. Global Moran's I dan spatial lag", STATS / 'lisa-local-I.tif', "Local Moran's I (Nilai I_i)", visible=False)
style_pseudocolor(l_loci, [(-0.93, '#2563eb', 'Negatif (-0,93)'), (0.0, '#f8fafc', 'Netral (0,00)'), (4.0, '#f97316', 'Positif (+4,00)'), (12.60, '#991b1b', 'Sangat Positif (+12,60)')])

# 28. LISA (Default visible: LISA FDR)
l_fdr = add_ras('28. LISA', STATS / 'lisa-cluster-fdr.tif', 'LISA Klaster Terkoreksi FDR (BH q < 0,05)', visible=True)
style_lisa_raster(l_fdr, opacity=0.85)
l_raw = add_ras('28. LISA', STATS / 'lisa-cluster-raw.tif', 'LISA Klaster Tanpa Koreksi (p < 0,05 — Referensi)', visible=False)
style_lisa_raster(l_raw, opacity=0.80)
l_z_fdr = add_vec('28. LISA', STATS / 'lisa-zona.gpkg', 'lisa_zona_fdr', 'Poligon Zona LISA (FDR)', visible=False)

# 29. Signifikansi LISA
l_qval = add_ras('29. Signifikansi LISA', STATS / 'lisa-qvalue-fdr.tif', 'LISA q-value (FDR Benjamini–Hochberg)', visible=False)
style_pseudocolor(l_qval, [(0.001, '#7f1d1d', 'q ≤ 0,001'), (0.05, '#f97316', 'q = 0,05'), (0.5, '#e2e8f0', 'q ≥ 0,50')])
l_pval = add_ras('29. Signifikansi LISA', STATS / 'lisa-pvalue.tif', 'LISA p-value Lokal (999 Permutasi)', visible=False)
style_pseudocolor(l_pval, [(0.001, '#7f1d1d', 'p = 0,001'), (0.05, '#f97316', 'p = 0,05'), (0.5, '#e2e8f0', 'p ≥ 0,50')])

# 30. Ringkasan LISA per kelurahan
l_lisa_kel = add_vec('30. Ringkasan LISA per kelurahan', STATS / 'tahap9_kelurahan_pca_lisa.gpkg', 'pca_lisa_kelurahan', 'Proporsi Hotspot LISA (HH %) per Kelurahan', visible=False)
ranges_hh = [
    QgsRendererRange(0.0, 5.0, QgsFillSymbol.createSimple({'color': '#f1f5f9', 'outline_color': '#334155', 'outline_width': '0.35'}), '0 – 5% HH'),
    QgsRendererRange(5.0, 15.0, QgsFillSymbol.createSimple({'color': '#fecaca', 'outline_color': '#334155', 'outline_width': '0.35'}), '5 – 15% HH'),
    QgsRendererRange(15.0, 30.0, QgsFillSymbol.createSimple({'color': '#f87171', 'outline_color': '#334155', 'outline_width': '0.35'}), '15 – 30% HH'),
    QgsRendererRange(30.0, 100.0, QgsFillSymbol.createSimple({'color': '#b91c1c', 'outline_color': '#334155', 'outline_width': '0.35'}), '> 30% HH'),
]
l_lisa_kel.setRenderer(QgsGraduatedSymbolRenderer('pct_fdr_hh', ranges_hh))

# 31. PCA
l_pca_sc = add_vec('31. PCA', STATS / 'tahap9_kelurahan_pca_lisa.gpkg', 'pca_lisa_kelurahan', 'Skor PC1 (11 Kelurahan)', visible=False)
ranges_pc1 = [
    QgsRendererRange(-5.0, -0.5, QgsFillSymbol.createSimple({'color': '#f97316', 'outline_color': '#0f172a', 'outline_width': '0.4'}), 'PC1 Rendah (< -0,5)'),
    QgsRendererRange(-0.5, 0.5, QgsFillSymbol.createSimple({'color': '#38bdf8', 'outline_color': '#0f172a', 'outline_width': '0.4'}), 'PC1 Menengah (-0,5 – 0,5)'),
    QgsRendererRange(0.5, 5.0, QgsFillSymbol.createSimple({'color': '#0f766e', 'outline_color': '#0f172a', 'outline_width': '0.4'}), 'PC1 Tinggi (> 0,5)'),
]
l_pca_sc.setRenderer(QgsGraduatedSymbolRenderer('PC1', ranges_pc1))

# 32. Klaster PCA
l_pca_cl = add_vec('32. Klaster PCA', STATS / 'tahap9_kelurahan_pca_lisa.gpkg', 'pca_lisa_kelurahan', 'Klaster PC1 (11 Kelurahan, k=3)', visible=False)
cats_pca = [
    QgsRendererCategory(1, QgsFillSymbol.createSimple({'color': '#f97316', 'outline_color': '#0f172a', 'outline_width': '0.45'}), 'PCA-1 (PC1 Rendah)'),
    QgsRendererCategory(2, QgsFillSymbol.createSimple({'color': '#0ea5e9', 'outline_color': '#0f172a', 'outline_width': '0.45'}), 'PCA-2 (PC1 Menengah)'),
    QgsRendererCategory(3, QgsFillSymbol.createSimple({'color': '#0f766e', 'outline_color': '#0f172a', 'outline_width': '0.45'}), 'PCA-3 (PC1 Tinggi)'),
]
l_pca_cl.setRenderer(QgsCategorizedSymbolRenderer('cluster_pc1_id', cats_pca))

# 33. Titik evaluasi klasifikasi (anonim, n=19)
l_ev_lc = add_vec('33. Titik evaluasi klasifikasi', EVAL / 'tahap10_eval_points.gpkg', 'eval_klasifikasi_citra_19', 'Titik Uji Klasifikasi Citra (n=19, Anonim)', visible=False)
l_ev_lc.setRenderer(QgsCategorizedSymbolRenderer('svm_correct', [
    QgsRendererCategory(True, QgsMarkerSymbol.createSimple({'name': 'circle', 'color': '#16a34a', 'outline_color': '#ffffff', 'size': '3.0'}), 'SVM Benar'),
    QgsRendererCategory(False, QgsMarkerSymbol.createSimple({'name': 'cross2', 'color': '#dc2626', 'outline_color': '#dc2626', 'size': '3.2'}), 'SVM Salah'),
]))

# 34. Titik evaluasi WP (anonim, n=95)
l_ev_wp = add_vec('34. Titik evaluasi WP', EVAL / 'tahap10_eval_points.gpkg', 'eval_wp_95', 'Titik Evaluasi WP (n=95, Anonim)', visible=False)
l_ev_wp.setRenderer(QgsCategorizedSymbolRenderer('ahp_sesuai', [
    QgsRendererCategory(True, QgsMarkerSymbol.createSimple({'name': 'circle', 'color': '#15803d', 'outline_color': '#ffffff', 'size': '2.6'}), 'WP-AHP Sesuai Survei'),
    QgsRendererCategory(False, QgsMarkerSymbol.createSimple({'name': 'triangle', 'color': '#ef4444', 'outline_color': '#7f1d1d', 'size': '2.8'}), 'WP-AHP Berbeda Survei'),
]))

# 35. Perbedaan prediksi dan observasi
l_ev_diff = add_vec('35. Perbedaan prediksi dan observasi', EVAL / 'tahap10_eval_points.gpkg', 'eval_wp_perbedaan_prediksi', 'Kasus Perbedaan Prediksi WP-AHP vs Survei', visible=False)
l_ev_diff.setRenderer(QgsCategorizedSymbolRenderer('selisih_kelas_ahp', [
    QgsRendererCategory(-2, QgsMarkerSymbol.createSimple({'name': 'triangle', 'color': '#7f1d1d', 'size': '3.2'}), 'Under-predict (-2 kelas)'),
    QgsRendererCategory(-1, QgsMarkerSymbol.createSimple({'name': 'triangle', 'color': '#f97316', 'size': '2.8'}), 'Under-predict (-1 kelas)'),
    QgsRendererCategory(1, QgsMarkerSymbol.createSimple({'name': 'diamond', 'color': '#2563eb', 'size': '2.8'}), 'Over-predict (+1 kelas)'),
    QgsRendererCategory(2, QgsMarkerSymbol.createSimple({'name': 'diamond', 'color': '#1e3a8a', 'size': '3.2'}), 'Over-predict (+2 kelas)'),
]))

# 36. Kandidat lokasi rekomendasi (Default visible)
l_knd = add_vec('36. Kandidat lokasi rekomendasi', WP / 'prep_tahap12_kandidat_15_lokasi.gpkg', 'kandidat_15_lokasi', '15 Kandidat Lokasi Rekomendasi (KND_01–KND_15)', visible=True)
l_knd.renderer().setSymbol(QgsMarkerSymbol.createSimple({'name': 'circle', 'color': '#2563eb', 'outline_color': '#ffffff', 'outline_width': '0.5', 'size': '3.8'}))

# Repair any inherited pseudocolor renderers whose classificationMin/Max are NaN
for lay in p.mapLayers().values():
    r = lay.renderer() if hasattr(lay, 'renderer') else None
    if isinstance(r, QgsSingleBandPseudoColorRenderer):
        cmin, cmax = r.classificationMin(), r.classificationMax()
        if cmin != cmin or cmax != cmax:
            st = lay.dataProvider().bandStatistics(1)
            fn = r.shader().rasterShaderFunction() if r.shader() else None
            items = fn.colorRampItemList() if isinstance(fn, QgsColorRampShader) else []
            lo = min([st.minimumValue] + [it.value for it in items]) if items else st.minimumValue
            hi = max([st.maximumValue] + [it.value for it in items]) if items else st.maximumValue
            if isinstance(fn, QgsColorRampShader):
                fn.setMinimumValue(float(lo))
                fn.setMaximumValue(float(hi))
            r.setClassificationMin(float(lo))
            r.setClassificationMax(float(hi))

out_qgz = MAPS / 'klojen-tahap11.qgz'
tmp_qgz = MAPS / f'.klojen-tahap11.{uuid4().hex}.qgz'
if not p.write(str(tmp_qgz)):
    raise RuntimeError('Gagal menulis proyek QGIS Tahap 11')
os.replace(tmp_qgz, out_qgz)

# Reload & verify cleanly
p2 = QgsProject.instance()
p2.clear()
if not p2.read(str(out_qgz)):
    raise RuntimeError('Gagal membuka ulang maps/klojen-tahap11.qgz')

layers_all = list(p2.mapLayers().values())
invalid = [l.name() for l in layers_all if not l.isValid()]
bad_crs = [l.name() for l in layers_all if l.crs().postgisSrid() != 32749]
pwd_leak = [l.name() for l in layers_all if 'password=' in l.source().lower()]
nan_renderers = []
for l in layers_all:
    r = l.renderer() if hasattr(l, 'renderer') else None
    if isinstance(r, QgsSingleBandPseudoColorRenderer):
        cmin, cmax = r.classificationMin(), r.classificationMax()
        if cmin != cmin or cmax != cmax:
            nan_renderers.append(l.name())

qa = {
    'project': out_qgz.relative_to(ROOT).as_posix(),
    'crs_epsg': p2.crs().postgisSrid(),
    'relative_paths': not p2.readBoolEntry('Paths', '/Absolute', True)[0],
    'total_groups': len(p2.layerTreeRoot().findGroups()),
    'total_layers': len(layers_all),
    'valid_layers': len(layers_all) - len(invalid),
    'invalid_layers': invalid,
    'non_32749_layers': bad_crs,
    'password_leaks': pwd_leak,
    'nan_pseudocolor_renderers': nan_renderers,
    'all_ok': (len(invalid) == 0 and len(bad_crs) == 0 and len(pwd_leak) == 0 and len(nan_renderers) == 0 and p2.crs().postgisSrid() == 32749),
}
qa_path = STATS / 'qa-qgis-tahap11.json'
qa_path.write_text(json.dumps(qa, indent=2, ensure_ascii=False), encoding='utf-8')
print('QGIS Tahap 11 QA:', json.dumps(qa, ensure_ascii=False))
app.exitQgis()
if not qa['all_ok']:
    raise SystemExit(1)
