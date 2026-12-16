"""Tahap 13 — Pembuatan Empat Peta Layout A3 Final (PDF A3 + PNG 300 DPI + maps/klojen-peta-final.qgz).

Menghasilkan 4 layout A3 Portrait (297 x 420 mm) profesional menggunakan PyQGIS Print Layout:
  1. maps/final/01-peta-kesesuaian-A3.{pdf,png}      (WP-AHP + 15 Kandidat KND_01–KND_15)
  2. maps/final/02-peta-sensitivitas-A3.{pdf,png}    (Frekuensi perubahan kelas 0–10, OAT ±20%)
  3. maps/final/03-peta-LISA-A3.{pdf,png}            (LISA terkoreksi FDR Benjamini–Hochberg)
  4. maps/final/04-peta-tutupan-lahan-A3.{pdf,png}   (Tutupan lahan baseline SVM C4, Sentinel-2B)

Seluruh 14 elemen kartografi wajib (judul, peta utama, grid koordinat UTM 49S, legenda bersih,
arah utara, skala grafis & numerik, inset lokasi, batas administrasi, sumber/tahun data, CRS,
metode & statistik aktual, identitas kelompok, keterangan/status validasi) terpasang tanpa overlap.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from uuid import uuid4

# Use native Windows Qt font engine (offscreen without fontdir renders tofu rectangles on Windows!)
os.environ['QT_QPA_FONTDIR'] = r'C:\Windows\Fonts'
os.environ.setdefault('QT_QPA_PLATFORM', 'windows')
os.environ.setdefault('GDAL_PAM_ENABLED', 'NO')

from qgis.core import (
    QgsApplication,
    QgsCategorizedSymbolRenderer,
    QgsFillSymbol,
    QgsLayoutExporter,
    QgsLayoutItemLabel,
    QgsLayoutItemLegend,
    QgsLayoutItemMap,
    QgsLayoutItemMapGrid,
    QgsLayoutItemMapOverview,
    QgsLayoutItemPage,
    QgsLayoutItemPolygon,
    QgsLayoutItemScaleBar,
    QgsLayoutItemShape,
    QgsLayoutMeasurement,
    QgsLayoutPoint,
    QgsLayoutSize,
    QgsLegendStyle,
    QgsLineSymbol,
    QgsMapLayerLegendUtils,
    QgsMarkerSymbol,
    QgsPalettedRasterRenderer,
    QgsPalLayerSettings,
    QgsPrintLayout,
    QgsProject,
    QgsRasterLayer,
    QgsRectangle,
    QgsRendererCategory,
    QgsTextBufferSettings,
    QgsTextFormat,
    QgsUnitTypes,
    QgsVectorLayer,
    QgsVectorLayerSimpleLabeling,
)
from qgis.PyQt.QtCore import QPointF, Qt
from qgis.PyQt.QtGui import QColor, QFont, QPolygonF

ROOT = Path(__file__).resolve().parents[2]
MAPS = ROOT / 'maps'
FINAL_DIR = MAPS / 'final'
FINAL_DIR.mkdir(parents=True, exist_ok=True)

app = QgsApplication([], False)
if os.getenv('QGIS_PREFIX_PATH'):
    app.setPrefixPath(os.environ['QGIS_PREFIX_PATH'], True)
app.initQgis()

p = QgsProject.instance()
if not p.read(str(MAPS / 'klojen-tahap11.qgz')) or p.crs().postgisSrid() != 32749:
    raise RuntimeError('Gagal membaca proyek dasar maps/klojen-tahap11.qgz')

p.setTitle('Klojen — Tahap 13: Empat Peta Kartografi A3 Final (UAS SIG 2026)')
p.writeEntry('Paths', '/Absolute', False)

# Build dedicated, crystal-clear cartographic layers for the 4 A3 layouts
carto_group = p.layerTreeRoot().insertGroup(0, '00. Layer Kartografi A3 Final')


def add_carto_ras(path: Path, name: str) -> QgsRasterLayer:
    lay = QgsRasterLayer(path.as_posix(), name, 'gdal')
    if not lay.isValid():
        raise RuntimeError(f'Raster tidak valid: {path}')
    p.addMapLayer(lay, False)
    carto_group.addLayer(lay).setItemVisibilityChecked(False)
    return lay


def add_carto_vec(path: Path, layer_name: str, name: str) -> QgsVectorLayer:
    uri = f'{path.as_posix()}|layername={layer_name}|option:IMMUTABLE=YES'
    lay = QgsVectorLayer(uri, name, 'ogr')
    if not lay.isValid():
        raise RuntimeError(f'Vektor tidak valid: {uri}')
    lay.setReadOnly(True)
    p.addMapLayer(lay, False)
    carto_group.addLayer(lay).setItemVisibilityChecked(False)
    return lay


# 1. Context & Boundaries
lay_tcc = add_carto_ras(ROOT / 'data/processed/sentinel/tcc_klojen_10m.tif', 'Citra Sentinel-2B True Color (Konteks)')
lay_kota = add_carto_vec(ROOT / 'data/processed/boundary-kota-malang.gpkg', 'kecamatan_kota_malang', 'Kecamatan di Kota Malang (BIG 2026)')
sym_other = QgsFillSymbol.createSimple({'color': '#e2e8f0', 'outline_color': '#64748b', 'outline_width': '0.3'})
sym_klojen_hi = QgsFillSymbol.createSimple({'color': '#ef4444', 'outline_color': '#7f1d1d', 'outline_width': '0.6'})
lay_kota.setRenderer(QgsCategorizedSymbolRenderer('is_klojen', [
    QgsRendererCategory(0, sym_other, 'Kecamatan Lain (Kota Malang)'),
    QgsRendererCategory(1, sym_klojen_hi, 'Kecamatan Klojen (Lokasi Kajian)'),
]))
kota_lbl = QgsPalLayerSettings()
kota_lbl.fieldName = 'NAMOBJ'
kota_fmt = QgsTextFormat()
kota_fmt.setFont(QFont('Arial', 6, QFont.Bold))
kota_fmt.setSize(6.2)
kota_fmt.setColor(QColor('#0f172a'))
kbuf = QgsTextBufferSettings()
kbuf.setEnabled(True)
kbuf.setSize(0.7)
kbuf.setColor(QColor('#ffffff'))
kota_fmt.setBuffer(kbuf)
kota_lbl.setFormat(kota_fmt)
lay_kota.setLabeling(QgsVectorLayerSimpleLabeling(kota_lbl))
lay_kota.setLabelsEnabled(True)

lay_kec = add_carto_vec(ROOT / 'data/processed/boundary-klojen.gpkg', 'kecamatan', 'Batas Kecamatan Klojen')
lay_kec.renderer().setSymbol(QgsFillSymbol.createSimple({
    'color': '0,0,0,0', 'outline_color': '#0f172a', 'outline_width': '0.95', 'outline_style': 'solid',
}))

lay_kel = add_carto_vec(ROOT / 'data/processed/boundary-klojen.gpkg', 'kelurahan', 'Batas Kelurahan (11)')
lay_kel.renderer().setSymbol(QgsFillSymbol.createSimple({
    'color': '0,0,0,0', 'outline_color': '#334155', 'outline_width': '0.35', 'outline_style': 'dash',
}))
# Clean haloed kelurahan labels
kel_lbl = QgsPalLayerSettings()
kel_lbl.fieldName = 'kelurahan'
kel_fmt = QgsTextFormat()
kel_fmt.setFont(QFont('Arial', 8, QFont.Bold))
kel_fmt.setSize(7.5)
kel_fmt.setColor(QColor('#0f172a'))
buf = QgsTextBufferSettings()
buf.setEnabled(True)
buf.setSize(0.9)
buf.setColor(QColor('#ffffff'))
kel_fmt.setBuffer(buf)
kel_lbl.setFormat(kel_fmt)
lay_kel.setLabeling(QgsVectorLayerSimpleLabeling(kel_lbl))
lay_kel.setLabelsEnabled(True)

# 2. Candidate 15 Locations (Blue circles + crisp KND_XX labels)
lay_knd = add_carto_vec(ROOT / 'data/processed/wp/prep_tahap12_kandidat_15_lokasi.gpkg', 'kandidat_15_lokasi', '15 Kandidat (KND_01–KND_15)')
lay_knd.renderer().setSymbol(QgsMarkerSymbol.createSimple({
    'name': 'circle', 'color': '#2563eb', 'outline_color': '#ffffff', 'outline_width': '0.55', 'size': '3.6',
}))
knd_lbl = QgsPalLayerSettings()
knd_lbl.fieldName = 'kode_lokasi'
knd_lbl.dist = 2.0
knd_fmt = QgsTextFormat()
knd_fmt.setFont(QFont('Arial', 7, QFont.Bold))
knd_fmt.setSize(7.0)
knd_fmt.setColor(QColor('#1e3a8a'))
knd_buf = QgsTextBufferSettings()
knd_buf.setEnabled(True)
knd_buf.setSize(1.0)
knd_buf.setColor(QColor('#ffffff'))
knd_fmt.setBuffer(knd_buf)
knd_lbl.setFormat(knd_fmt)
lay_knd.setLabeling(QgsVectorLayerSimpleLabeling(knd_lbl))
lay_knd.setLabelsEnabled(True)

# 3. Thematic Rasters with crisp paletted renderers (concise labels that fit cleanly in 78 mm sidebar)
lay_wp = add_carto_ras(ROOT / 'data/processed/wp/ahp/wp-ahp-class.tif', 'Kesesuaian WP-AHP')
lay_wp.setRenderer(QgsPalettedRasterRenderer(lay_wp.dataProvider(), 1, [
    QgsPalettedRasterRenderer.Class(1, QColor('#d73027'), 'Rendah (54,74 ha · 6,3%)'),
    QgsPalettedRasterRenderer.Class(2, QColor('#fee08b'), 'Sedang (438,86 ha · 50,2%)'),
    QgsPalettedRasterRenderer.Class(3, QColor('#1a9850'), 'Tinggi (380,61 ha · 43,5%)'),
]))

lay_sens = add_carto_ras(ROOT / 'data/processed/wp/sensitivity/wp-sensitivity-change-frequency.tif', 'Frekuensi Ubah (0–10)')
lay_sens.setRenderer(QgsPalettedRasterRenderer(lay_sens.dataProvider(), 1, [
    QgsPalettedRasterRenderer.Class(0, QColor('#0f766e'), '0 · Stabil penuh (89,4%)'),
    QgsPalettedRasterRenderer.Class(1, QColor('#a3e635'), '1 · Sensitif ringan (1/10)'),
    QgsPalettedRasterRenderer.Class(2, QColor('#facc15'), '2 · Sensitif ringan (2/10)'),
    QgsPalettedRasterRenderer.Class(3, QColor('#fb923c'), '3 · Sensitif sedang (3/10)'),
    QgsPalettedRasterRenderer.Class(4, QColor('#ea580c'), '4 · Sensitif tinggi (4/10)'),
    QgsPalettedRasterRenderer.Class(5, QColor('#991b1b'), '5–10 · Sangat sensitif'),
]))

lay_lisa = add_carto_ras(ROOT / 'data/processed/spatial_stats/lisa-cluster-fdr.tif', 'Klaster LISA (FDR q<0,05)')
lay_lisa.setRenderer(QgsPalettedRasterRenderer(lay_lisa.dataProvider(), 1, [
    QgsPalettedRasterRenderer.Class(1, QColor('#dc2626'), 'High-High / Hotspot (16,4%)'),
    QgsPalettedRasterRenderer.Class(2, QColor('#2563eb'), 'Low-Low / Coldspot (14,4%)'),
    QgsPalettedRasterRenderer.Class(3, QColor('#f472b6'), 'High-Low / Outlier (0,05%)'),
    QgsPalettedRasterRenderer.Class(4, QColor('#93c5fd'), 'Low-High / Outlier (0,08%)'),
    QgsPalettedRasterRenderer.Class(0, QColor('#e2e8f0'), 'Tidak signifikan (69,1%)'),
]))

lay_lc = add_carto_ras(ROOT / 'data/processed/landcover/landcover-kandidat-c4.tif', 'Tutupan Lahan SVM (C4)')
lay_lc.setRenderer(QgsPalettedRasterRenderer(lay_lc.dataProvider(), 1, [
    QgsPalettedRasterRenderer.Class(1, QColor('#dc2626'), 'Terbangun (725,24 ha · 83,0%)'),
    QgsPalettedRasterRenderer.Class(2, QColor('#16a34a'), 'Vegetasi (144,38 ha · 16,5%)'),
    QgsPalettedRasterRenderer.Class(3, QColor('#eab308'), 'Lahan Terbuka (4,59 ha · 0,5%)'),
]))

# Extent for Kecamatan Klojen main map and Kota Malang 5-kecamatan inset
klojen_ext = lay_kec.extent()
main_extent = QgsRectangle(
    klojen_ext.xMinimum() - 120.0,
    klojen_ext.yMinimum() - 120.0,
    klojen_ext.xMaximum() + 120.0,
    klojen_ext.yMaximum() + 120.0,
)
kota_ext = lay_kota.extent()
inset_extent = QgsRectangle(
    kota_ext.xMinimum() - 600.0,
    kota_ext.yMinimum() - 600.0,
    kota_ext.xMaximum() + 600.0,
    kota_ext.yMaximum() + 600.0,
)


def add_box(layout: QgsPrintLayout, x: float, y: float, w: float, h: float, fill: str = '#ffffff', stroke: str = '#334155', sw: float = 0.35):
    rect = QgsLayoutItemShape(layout)
    rect.setShapeType(QgsLayoutItemShape.Rectangle)
    rect.attemptMove(QgsLayoutPoint(x, y, QgsUnitTypes.LayoutMillimeters))
    rect.attemptResize(QgsLayoutSize(w, h, QgsUnitTypes.LayoutMillimeters))
    sym = QgsFillSymbol.createSimple({'color': fill, 'outline_color': stroke, 'outline_width': str(sw)})
    rect.setSymbol(sym)
    layout.addLayoutItem(rect)
    return rect


def add_label(layout: QgsPrintLayout, text: str, x: float, y: float, w: float, h: float, size: float = 9.0, bold: bool = False, color: str = '#0f172a', halign=Qt.AlignLeft, valign=Qt.AlignTop):
    lbl = QgsLayoutItemLabel(layout)
    lbl.setText(text)
    font = QFont('Arial', int(round(size)))
    font.setPointSizeF(size)
    font.setBold(bold)
    lbl.setFont(font)
    lbl.setFontColor(QColor(color))
    lbl.setHAlign(halign)
    lbl.setVAlign(valign)
    lbl.setMarginX(1.5)
    lbl.setMarginY(1.0)
    lbl.attemptMove(QgsLayoutPoint(x, y, QgsUnitTypes.LayoutMillimeters))
    lbl.attemptResize(QgsLayoutSize(w, h, QgsUnitTypes.LayoutMillimeters))
    layout.addLayoutItem(lbl)
    return lbl


def add_north_arrow(layout: QgsPrintLayout, cx: float, cy: float):
    # Clean black/white geometric vector north arrow (guaranteed crisp at 300 DPI without external SVG dependency)
    poly_l = QPolygonF([QPointF(cx, cy - 8.5), QPointF(cx - 4.2, cy + 5.5), QPointF(cx, cy + 2.2)])
    item_l = QgsLayoutItemPolygon(poly_l, layout)
    item_l.setSymbol(QgsFillSymbol.createSimple({'color': '#0f172a', 'outline_color': '#0f172a', 'outline_width': '0.2'}))
    layout.addLayoutItem(item_l)

    poly_r = QPolygonF([QPointF(cx, cy - 8.5), QPointF(cx + 4.2, cy + 5.5), QPointF(cx, cy + 2.2)])
    item_r = QgsLayoutItemPolygon(poly_r, layout)
    item_r.setSymbol(QgsFillSymbol.createSimple({'color': '#ffffff', 'outline_color': '#0f172a', 'outline_width': '0.25'}))
    layout.addLayoutItem(item_r)

    add_label(layout, 'U', cx - 4.0, cy - 14.2, 8.0, 5.5, size=10.5, bold=True, halign=Qt.AlignHCenter, valign=Qt.AlignVCenter)


def build_a3_layout(spec: dict) -> dict:
    mgr = p.layoutManager()
    existing = mgr.layoutByName(spec['layout_name'])
    if existing:
        mgr.removeLayout(existing)

    layout = QgsPrintLayout(p)
    layout.initializeDefaults()
    layout.setName(spec['layout_name'])

    # A3 Portrait: 297 x 420 mm
    page = layout.pageCollection().page(0)
    page.setPageSize(QgsLayoutSize(297.0, 420.0, QgsUnitTypes.LayoutMillimeters))

    # Outer neatline
    add_box(layout, 7.0, 7.0, 283.0, 406.0, fill='#ffffff', stroke='#0f172a', sw=0.6)

    # Top Title Banner (283 x 24 mm)
    add_box(layout, 7.0, 7.0, 283.0, 24.0, fill='#0f172a', stroke='#0f172a', sw=0.5)
    add_label(layout, spec['badge'], 11.0, 8.8, 120.0, 5.5, size=8.5, bold=True, color='#5eead4')
    add_label(layout, spec['title'], 11.0, 14.5, 225.0, 8.5, size=15.0, bold=True, color='#ffffff')
    add_label(layout, spec['subtitle'], 11.0, 23.0, 225.0, 6.5, size=9.2, bold=False, color='#cbd5e1')
    add_label(layout, 'UAS SISTEM INFORMASI GEOGRAFIS\nKECAMATAN KLOJEN · KOTA MALANG\n2026', 236.0, 10.5, 51.0, 18.0, size=8.0, bold=True, color='#e2e8f0', halign=Qt.AlignRight, valign=Qt.AlignVCenter)

    # Main Map Frame (left: x=17..205 -> 188 mm wide, y=41..399 -> 358 mm tall; leaves 10 mm for UTM grid labels)
    m_x, m_y, m_w, m_h = 17.5, 41.0, 186.0, 358.0
    m_item = QgsLayoutItemMap(layout)
    m_item.attemptMove(QgsLayoutPoint(m_x, m_y, QgsUnitTypes.LayoutMillimeters))
    m_item.attemptResize(QgsLayoutSize(m_w, m_h, QgsUnitTypes.LayoutMillimeters))
    m_item.setCrs(p.crs())
    m_item.setLayers(spec['map_layers'])
    m_item.setKeepLayerSet(True)
    m_item.zoomToExtent(main_extent)
    m_item.setFrameEnabled(True)
    m_item.setFrameStrokeWidth(QgsLayoutMeasurement(0.45, QgsUnitTypes.LayoutMillimeters))
    m_item.setFrameStrokeColor(QColor('#0f172a'))

    # UTM 49S Coordinate Grid every 1000 m (clean, non-crowded)
    grid = QgsLayoutItemMapGrid('Grid UTM 49S', m_item)
    grid.setEnabled(True)
    grid.setIntervalX(1000.0)
    grid.setIntervalY(1000.0)
    grid.setStyle(QgsLayoutItemMapGrid.Cross)
    grid.setCrossLength(2.2)
    grid.setFrameStyle(QgsLayoutItemMapGrid.ExteriorTicks)
    grid.setFrameWidth(1.5)
    grid.setAnnotationEnabled(True)
    grid.setAnnotationFormat(QgsLayoutItemMapGrid.Decimal)
    grid.setAnnotationPrecision(0)
    gfmt = QgsTextFormat()
    gfmt.setFont(QFont('Arial', 7))
    gfmt.setSize(7.0)
    gfmt.setColor(QColor('#334155'))
    grid.setAnnotationTextFormat(gfmt)
    grid.setAnnotationDisplay(QgsLayoutItemMapGrid.ShowAll, QgsLayoutItemMapGrid.Left)
    grid.setAnnotationDisplay(QgsLayoutItemMapGrid.ShowAll, QgsLayoutItemMapGrid.Top)
    grid.setAnnotationDisplay(QgsLayoutItemMapGrid.ShowAll, QgsLayoutItemMapGrid.Bottom)
    grid.setAnnotationDisplay(QgsLayoutItemMapGrid.HideAll, QgsLayoutItemMapGrid.Right)
    grid.setAnnotationDirection(QgsLayoutItemMapGrid.Vertical, QgsLayoutItemMapGrid.Left)
    grid.setAnnotationFrameDistance(1.2)
    m_item.grids().addGrid(grid)
    layout.addLayoutItem(m_item)

    # Right Sidebar (x=208.5..286.5 -> width 78 mm, y=35..409 -> height 374 mm)
    sx, sw = 208.5, 78.0

    # Box 1: North Arrow + Scale Bar (y=35..63, h=28)
    add_box(layout, sx, 35.0, sw, 28.0, fill='#f8fafc', stroke='#cbd5e1', sw=0.35)
    add_north_arrow(layout, sx + 11.5, 51.0)
    scale_num = int(round(m_item.scale() / 100.0) * 100)
    add_label(layout, f'SKALA 1 : {scale_num:,}'.replace(',', '.'), sx + 22.0, 37.5, 54.0, 6.0, size=9.2, bold=True, halign=Qt.AlignHCenter)
    sbar = QgsLayoutItemScaleBar(layout)
    sbar.setLinkedMap(m_item)
    sbar.setStyle('Single Box')
    sbar.setUnits(QgsUnitTypes.DistanceMeters)
    sbar.setUnitsPerSegment(400.0)
    sbar.setNumberOfSegments(2)
    sbar.setNumberOfSegmentsLeft(0)
    sbar.setUnitLabel('m')
    sbar.setHeight(2.6)
    sbar.setFont(QFont('Arial', 8))
    sbar.attemptMove(QgsLayoutPoint(sx + 21.0, 45.0, QgsUnitTypes.LayoutMillimeters))
    layout.addLayoutItem(sbar)

    # Box 2: Legend (y=66..162, h=96) — clean, tight, ZERO "Band 1" technical clutter
    add_box(layout, sx, 66.0, sw, 96.0, fill='#ffffff', stroke='#cbd5e1', sw=0.35)
    add_box(layout, sx, 66.0, sw, 7.2, fill='#e2e8f0', stroke='#cbd5e1', sw=0.3)
    add_label(layout, 'LEGENDA', sx + 2.0, 66.8, sw - 4.0, 5.8, size=8.8, bold=True)

    leg = QgsLayoutItemLegend(layout)
    leg.setLinkedMap(m_item)
    leg.setAutoUpdateModel(False)
    root_node = leg.model().rootGroup()
    root_node.clear()
    for lyr in spec['legend_layers']:
        lnode = root_node.addLayer(lyr)
        # Filter out technical "Band 1: ..." / "(Gray)" subnodes on paletted rasters
        if isinstance(lyr, QgsRasterLayer):
            leg.model().refreshLayerLegend(lnode)
            nodes = leg.model().layerLegendNodes(lnode)
            keep_idx = [
                idx for idx, nd in enumerate(nodes)
                if not str(nd.data(Qt.DisplayRole) or '').strip().lower().startswith('band ')
            ]
            if keep_idx and len(keep_idx) < len(nodes):
                QgsMapLayerLegendUtils.setLegendNodeOrder(lnode, keep_idx)
                leg.model().refreshLayerLegend(lnode)
    leg.setTitle('')
    leg.setSymbolWidth(5.4)
    leg.setSymbolHeight(3.2)
    leg.setStyleFont(QgsLegendStyle.Subgroup, QFont('Arial', 8, QFont.Bold))
    leg.setStyleFont(QgsLegendStyle.SymbolLabel, QFont('Arial', 8))
    leg.setWrapString('\n')
    leg.setBoxSpace(1.2)
    leg.attemptMove(QgsLayoutPoint(sx + 1.5, 74.2, QgsUnitTypes.LayoutMillimeters))
    leg.attemptResize(QgsLayoutSize(sw - 3.0, 86.0, QgsUnitTypes.LayoutMillimeters))
    layout.addLayoutItem(leg)

    # Box 3: Inset Location Map — Kecamatan Klojen dalam Kota Malang (y=165..238, h=73)
    add_box(layout, sx, 165.0, sw, 73.0, fill='#ffffff', stroke='#cbd5e1', sw=0.35)
    add_box(layout, sx, 165.0, sw, 7.2, fill='#e2e8f0', stroke='#cbd5e1', sw=0.3)
    add_label(layout, 'INSET: KEC. KLOJEN DALAM KOTA MALANG', sx + 2.0, 165.8, sw - 4.0, 5.8, size=8.0, bold=True)

    inset = QgsLayoutItemMap(layout)
    inset.attemptMove(QgsLayoutPoint(sx + 2.5, 174.0, QgsUnitTypes.LayoutMillimeters))
    inset.attemptResize(QgsLayoutSize(sw - 5.0, 56.5, QgsUnitTypes.LayoutMillimeters))
    inset.setCrs(p.crs())
    inset.setLayers([lay_kota])
    inset.setKeepLayerSet(True)
    inset.zoomToExtent(inset_extent)
    inset.setBackgroundColor(QColor('#f8fafc'))
    inset.setFrameEnabled(True)
    inset.setFrameStrokeWidth(QgsLayoutMeasurement(0.3, QgsUnitTypes.LayoutMillimeters))
    layout.addLayoutItem(inset)
    add_label(layout, 'Merah: Kec. Klojen · Abu: 4 Kec. lain (Sumber: BIG 2026)', sx + 2.0, 231.5, sw - 4.0, 5.5, size=6.6, color='#475569', halign=Qt.AlignHCenter)

    # Box 4: Method & Actual Statistics (y=241..333, h=92, font 8.0 pt legible for A3 print)
    add_box(layout, sx, 241.0, sw, 92.0, fill='#f8fafc', stroke='#cbd5e1', sw=0.35)
    add_box(layout, sx, 241.0, sw, 7.2, fill='#e2e8f0', stroke='#cbd5e1', sw=0.3)
    add_label(layout, 'METODE & STATISTIK AKTUAL', sx + 2.0, 241.8, sw - 4.0, 5.8, size=8.5, bold=True)
    add_label(layout, spec['stats_text'], sx + 1.5, 249.5, sw - 3.0, 82.0, size=8.0, bold=False)

    # Box 5: Projection, Sources & Team Identity (y=336..409, h=73, font 7.3 pt crisp above bottom margin)
    add_box(layout, sx, 336.0, sw, 73.0, fill='#ffffff', stroke='#cbd5e1', sw=0.35)
    add_box(layout, sx, 336.0, sw, 7.2, fill='#e2e8f0', stroke='#cbd5e1', sw=0.3)
    add_label(layout, 'SUMBER DATA & IDENTITAS', sx + 2.0, 336.8, sw - 4.0, 5.8, size=8.5, bold=True)
    meta_text = (
        'Sistem Koordinat: WGS 84 / UTM Zone 49S (EPSG:32749)\n'
        'Grid Analisis: 10 × 10 m (87.421 piksel = 874,21 ha)\n'
        'Sumber Data:\n'
        '• Batas Administrasi Kec. & Kota Malang: BIG (2026)\n'
        '• Jaringan Jalan, Simpang & POI: OpenStreetMap (2026)\n'
        '• Kepadatan Penduduk: BPS/Disdukcapil Malang (2026)\n'
        '• Citra Satelit: Copernicus Sentinel-2B L2A (11 Okt 2026)\n'
        '• Referensi Latih C4: ESA WorldCover 2021 v200\n'
        'Tim Peneliti (Objek #3 UAS SIG 2026):\n'
        'Erai Bagusalim · Firman Fadilah Noor\n'
        'Hafiz Fiqul Ahmad · Farah Aufa Huwaidah\n'
        'Dibuat dengan QGIS 3.44 LTR & Python/PostGIS (16 Des 2026).'
    )
    add_label(layout, meta_text, sx + 1.5, 344.5, sw - 3.0, 63.5, size=7.3, bold=False)

    mgr.addLayout(layout)

    # Export PDF A3 & PNG 300 DPI
    exporter = QgsLayoutExporter(layout)
    pdf_path = FINAL_DIR / f"{spec['stem']}.pdf"
    png_path = FINAL_DIR / f"{spec['stem']}.png"

    pdf_settings = QgsLayoutExporter.PdfExportSettings()
    pdf_settings.dpi = 300
    res_pdf = exporter.exportToPdf(str(pdf_path), pdf_settings)
    if res_pdf != QgsLayoutExporter.Success:
        raise RuntimeError(f'Gagal ekspor PDF {pdf_path}: kode={res_pdf}')

    img_settings = QgsLayoutExporter.ImageExportSettings()
    img_settings.dpi = 300
    res_img = exporter.exportToImage(str(png_path), img_settings)
    if res_img != QgsLayoutExporter.Success:
        raise RuntimeError(f'Gagal ekspor PNG {png_path}: kode={res_img}')

    return {
        'layout': spec['layout_name'],
        'pdf': pdf_path.relative_to(ROOT).as_posix(),
        'pdf_bytes': pdf_path.stat().st_size,
        'png': png_path.relative_to(ROOT).as_posix(),
        'png_bytes': png_path.stat().st_size,
        'scale': f'1:{scale_num}',
    }


specs = [
    {
        'layout_name': '01_Peta_Kesesuaian_WP_AHP_A3',
        'stem': '01-peta-kesesuaian-A3',
        'badge': 'PETA 01 / 04 · FORMAT A3 (297 × 420 mm)',
        'title': 'PETA KESESUAIAN LOKASI TITIK JEMPUT TRANSPORTASI DARING',
        'subtitle': 'Metode Weighted Product Berbasis Bobot AHP Kelompok (Baseline Utama Sementara)',
        'map_layers': [lay_knd, lay_kec, lay_kel, lay_wp, lay_tcc],
        'legend_layers': [lay_knd, lay_kec, lay_kel, lay_wp],
        'stats_text': (
            'Metode: Weighted Product (WP) atas 5 raster skor C1–C5 (1–5).\n'
            'Bobot AHP Kelompok (4 narasumber, CR gabungan = 0,091319;\n'
            'matriks individual N1–N4 > 0,10 sebagai keterbatasan):\n'
            'C1=0,2080 · C2=0,1358 · C3=0,2973 · C4=0,1864 · C5=0,1725.\n'
            'Klasifikasi Equal Interval V:\n'
            '• Tinggi : 380,61 ha (43,54% · 38.061 sel)\n'
            '• Sedang : 438,86 ha (50,20% · 43.886 sel)\n'
            '• Rendah : 54,74 ha (6,26% · 5.474 sel)\n'
            '15 Kandidat (KND_01–KND_15): zona Tinggi stabil (0/10 ubah).\n'
            'Status: Kandidat awal model menunggu penilaian narasumber\n'
            'Tahap 12 (0 penilaian). Bukan penetapan izin berhenti resmi.'
        ),
    },
    {
        'layout_name': '02_Peta_Sensitivitas_WP_A3',
        'stem': '02-peta-sensitivitas-A3',
        'badge': 'PETA 02 / 04 · FORMAT A3 (297 × 420 mm)',
        'title': 'PETA ANALISIS SENSITIVITAS WEIGHTED PRODUCT',
        'subtitle': 'Frekuensi Perpindahan Kelas (0–10 Skenario Perubahan Bobot OAT ±20%)',
        'map_layers': [lay_kec, lay_kel, lay_sens, lay_tcc],
        'legend_layers': [lay_kec, lay_kel, lay_sens],
        'stats_text': (
            'Metode: One-At-a-Time (OAT) ±20% pada tiap bobot C1–C5\n'
            'sebelum re-normalisasi (10 skenario) dengan ambang kelas\n'
            'baseline WP-AHP dikunci tetap.\n'
            'Ringkasan Stabilitas (87.421 sel valid):\n'
            '• Zona Stabil (0/10 berubah) : 78.191 sel (781,91 ha · 89,44%)\n'
            '• Zona Sensitif (≥1/10 ubah) : 9.230 sel (92,30 ha · 10,56%)\n'
            '• Zona Tinggi Stabil Penuh   : 34.954 sel (349,54 ha)\n'
            '• Frekuensi maksimum teramati: 5 dari 10 skenario.\n'
            'Peringkat Sensitivitas Rata-rata Kriteria:\n'
            '1. C2 (2,87%) · 2. C5 (2,84%) · 3. C1 (2,84%; maks 4,11%\n'
            'pada C1−20%) · 4. C4 (2,53%) · 5. C3 (2,36%).'
        ),
    },
    {
        'layout_name': '03_Peta_LISA_FDR_A3',
        'stem': '03-peta-LISA-A3',
        'badge': 'PETA 03 / 04 · FORMAT A3 (297 × 420 mm)',
        'title': "PETA AUTOKORELASI SPASIAL LOKAL (LOCAL MORAN'S I / LISA)",
        'subtitle': 'Klaster Hotspot & Coldspot Nilai V WP-AHP Terkoreksi FDR (Benjamini–Hochberg)',
        'map_layers': [lay_kec, lay_kel, lay_lisa, lay_tcc],
        'legend_layers': [lay_kec, lay_kel, lay_lisa],
        'stats_text': (
            'Variabel: Vektor V WP-AHP (n = 87.421 sel valid, 10 m).\n'
            'Matriks Bobot: Queen contiguity sparse (row-standardized,\n'
            'rata-rata 7,94 tetangga, 0 pulau).\n'
            'Inferensi: 999 conditional permutation (seed = 42, α = 0,05)\n'
            'dengan koreksi pengujian berganda FDR Benjamini–Hochberg.\n'
            "Global Moran's I = 0,852645 (E[I] = -0,000011, Z = 501,30,\n"
            'p_perm = 0,0010 -> autokorelasi positif signifikan).\n'
            'Signifikan: 36.902 sel (42,21%) raw -> 27.037 sel (30,93%) FDR.\n'
            '• Hotspot (HH): 143,25 ha (tertinggi Sukoharjo 42,48%)\n'
            '• Coldspot (LL): 125,95 ha (tertinggi Oro-Oro Dowo 30,16%)\n'
            '• Spatial Outliers (HL+LH): 1,17 ha (0,13%).'
        ),
    },
    {
        'layout_name': '04_Peta_Tutupan_Lahan_SVM_A3',
        'stem': '04-peta-tutupan-lahan-A3',
        'badge': 'PETA 04 / 04 · FORMAT A3 (297 × 420 mm)',
        'title': 'PETA KLASIFIKASI TUTUPAN LAHAN (KRITERIA C4)',
        'subtitle': 'Citra Sentinel-2B Level-2A + Tekstur GLCM 5×5 — Model Baseline SVM (tahap5-svm-v1)',
        'map_layers': [lay_kec, lay_kel, lay_lc, lay_tcc],
        'legend_layers': [lay_kec, lay_kel, lay_lc],
        'stats_text': (
            'Citra: Sentinel-2B L2A (S2B_T49MFM_20261011T024748_L2A,\n'
            'akuisisi 11 Oktober 2026, resolusi grid 10 m).\n'
            'Fitur (16): B02, B03, B04, B08, B11, B12, NDVI, NDBI, NDWI,\n'
            'dan 7 fitur tekstur GLCM 5×5 pada B08.\n'
            'Model: Support Vector Machine RBF (tahap5-svm-v1, weak label\n'
            'ESA WorldCover 2021 dengan eksklusi ≥66,5 m dari survei).\n'
            'Distribusi Luas (874,21 ha):\n'
            '• Terbangun: 725,24 ha (82,96%) · Vegetasi: 144,38 ha (16,52%)\n'
            '• Lahan Terbuka: 4,59 ha (0,53%).\n'
            'Uji Lapangan Independen Sementara (konfirmasi foto 0/101):\n'
            'Tier 1 (n=15): OA=73,33%, κ=0,25 · Tier 2 (n=19): OA=73,68%.\n'
            'Kelas 3 (Lahan Terbuka): 0 sampel aktual (PA tak terestimasi).'
        ),
    },
]

results = [build_a3_layout(s) for s in specs]

out_qgz = MAPS / 'klojen-peta-final.qgz'
tmp_qgz = MAPS / f'.klojen-peta-final.{uuid4().hex}.qgz'
p.setFileName(str(out_qgz))
p.writeEntry('Paths', '/Absolute', False)
if not p.write(str(tmp_qgz)):
    raise RuntimeError('Gagal menyimpan maps/klojen-peta-final.qgz')

# Pastikan tidak ada path absolut workspace tersisa di XML .qgs (100% portabel antar komputer)
import zipfile as _zf
_tmp_rel = MAPS / f'.klojen-peta-final-rel.{uuid4().hex}.qgz'
_root_fwd = ROOT.resolve().as_posix().rstrip('/') + '/'
_root_bwd = str(ROOT.resolve()).rstrip('\\') + '\\'
with _zf.ZipFile(tmp_qgz, 'r') as _zin, _zf.ZipFile(_tmp_rel, 'w', _zf.ZIP_DEFLATED) as _zout:
    for _info in _zin.infolist():
        _raw = _zin.read(_info.filename)
        if _info.filename.endswith('.qgs'):
            _txt = _raw.decode('utf-8')
            _txt = _txt.replace(_root_fwd, '../').replace(_root_bwd, '../')
            _raw = _txt.encode('utf-8')
        _zout.writestr(_info, _raw)
tmp_qgz.unlink(missing_ok=True)
os.replace(_tmp_rel, out_qgz)

manifest = {
    'project': out_qgz.relative_to(ROOT).as_posix(),
    'paper_size': 'A3 Portrait (297 x 420 mm)',
    'dpi': 300,
    'crs': 'EPSG:32749',
    'maps': results,
}
(FINAL_DIR / 'a3_maps_manifest.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding='utf-8')
print('Tahap 13 A3 Maps OK:', json.dumps(manifest, ensure_ascii=False))
app.exitQgis()
