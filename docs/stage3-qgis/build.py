"""Build and reopen the local Klojen QGIS project with QGIS's bundled Python."""
import argparse
import os
import sys
import uuid

sys.dont_write_bytecode = True
from layers import DATA, EPSG, PROJECT, RASTERS, VECTORS


def build():
    from qgis.core import (Qgis, QgsApplication, QgsCoordinateReferenceSystem, QgsProject,
                           QgsRasterLayer, QgsReferencedRectangle, QgsVectorLayer)
    app = QgsApplication([], False)
    prefix = os.environ.get('QGIS_PREFIX_PATH')
    if prefix:
        QgsApplication.setPrefixPath(prefix, True)
    app.initQgis()
    pr = QgsProject.instance()
    crs = QgsCoordinateReferenceSystem.fromEpsgId(EPSG)
    pr.setCrs(crs)
    pr.setFilePathStorage(Qgis.FilePathType.Relative)
    pr.setTitle('Klojen — tahap 3')
    root = pr.layerTreeRoot()
    bounds = root.addGroup('Administrasi')
    thematic = root.addGroup('OSM dan penduduk')
    imagery = root.addGroup('Sentinel-2B L2A — jendela native')
    def add(layer, group, visible):
        if not layer.isValid() or layer.crs() != crs:
            raise RuntimeError('Invalid layer or CRS: ' + layer.name())
        pr.addMapLayer(layer, False)
        group.addLayer(layer).setItemVisibilityChecked(visible)
    for file, names in VECTORS.items():
        for name in names:
            layer = QgsVectorLayer(str(DATA / file) + '|layername=' + name, name, 'ogr')
            add(layer, bounds if name in ('kecamatan','kelurahan') else thematic, name == 'kecamatan')
            layer.setReadOnly(True)
            if name == 'kecamatan':
                from qgis.core import QgsFillSymbol
                layer.renderer().setSymbol(QgsFillSymbol.createSimple({'style':'no','outline_color':'255,190,0,255','outline_width':'0.45'}))
                extent = layer.extent()
                extent.scale(1.12)
                pr.viewSettings().setDefaultViewExtent(QgsReferencedRectangle(extent, crs))
    for band, path in RASTERS.items():
        add(QgsRasterLayer(str(path), band, 'gdal'), imagery, band == 'B04')
    names = sorted(x.name() for x in pr.mapLayers().values())
    # Stage beside the final file so relative paths survive publication. A hard link
    # creates the destination exclusively; no old project or backup is overwritten.
    tmp = PROJECT.with_name('.stage3-' + uuid.uuid4().hex + '.qgz')
    try:
        if not pr.write(str(tmp)):
            raise RuntimeError('Project write failed')
        pr.clear()
        if not pr.read(str(tmp)) or pr.crs() != crs or sorted(x.name() for x in pr.mapLayers().values()) != names or not all(x.isValid() for x in pr.mapLayers().values()):
            raise RuntimeError('Project reopen failed')
        pr.clear()
        os.link(tmp, PROJECT)
        print(f'QGIS {Qgis.QGIS_VERSION}: reopened {len(names)} valid layers, EPSG:{EPSG}; {PROJECT}')
    finally:
        tmp.unlink(missing_ok=True)
    # QGIS and Qt are process-scoped; clear provider objects before teardown.
    del layer
    app.exitQgis()


if __name__ == '__main__':
    argparse.ArgumentParser(description=__doc__).parse_args()
    if PROJECT.exists():
        sys.exit('Refusing to overwrite: ' + str(PROJECT))
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    os.environ.setdefault('GDAL_PAM_ENABLED', 'NO')
    build()
