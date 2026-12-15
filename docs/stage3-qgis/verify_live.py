"""Baca proyek final dan layer DB di memori, tanpa menyimpan kredensial ke QGZ."""
import os
from pathlib import Path
from layers import PROJECT
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
os.environ['GDAL_PAM_ENABLED']='NO'
from qgis.core import Qgis, QgsApplication, QgsDataSourceUri, QgsProject, QgsVectorLayer

app=QgsApplication([],False)
if os.environ.get('QGIS_PREFIX_PATH'):
    app.setPrefixPath(os.environ['QGIS_PREFIX_PATH'],True)
app.initQgis()
pr=QgsProject.instance()
assert pr.read(str(PROJECT)) and pr.crs().authid()=='EPSG:32749'
assert len(pr.mapLayers())==11 and all(x.isValid() for x in pr.mapLayers().values())
pr.clear()
# Only parse the project's generated single-line PG settings. Never log the URI or password.
cfg=dict(line.split('=',1) for line in (PROJECT.parents[1]/'.env').read_text(encoding='utf-8-sig').splitlines() if line.startswith('PG') and '=' in line)
assert (cfg['PGHOST'],cfg['PGDATABASE'],cfg['PGUSER'])==('127.0.0.1','uas_gis_klojen','klojen_app')
os.environ.update(PGOPTIONS='-c default_transaction_read_only=on',PGPASSWORD=cfg['PGPASSWORD'],PGCONNECT_TIMEOUT='5')
for table,expected in {'batas_kecamatan':1,'batas_kelurahan':11,'jaringan_jalan':3163,'persimpangan_jalan':2246,'poi':1788,'kepadatan_penduduk':11,'titik_survei':0,'tutupan_lahan':0}.items():
    u=QgsDataSourceUri();u.setConnection(cfg['PGHOST'],cfg['PGPORT'],cfg['PGDATABASE'],cfg['PGUSER'],'');u.setDataSource('gis',table,'geom','','id')
    layer=QgsVectorLayer(u.uri(False),table,'postgres');assert layer.isValid() and layer.crs().authid()=='EPSG:32749',table
    layer.setReadOnly(True); count=0
    for feature in layer.getFeatures():
        assert feature.hasGeometry() and not feature.geometry().isEmpty(),table
        count+=1
    assert count==expected,(table,count);print(table,count,layer.crs().authid());del layer
os.environ.pop('PGPASSWORD');print('OK QGIS',Qgis.QGIS_VERSION,'final QGZ and live postgres provider');app.exitQgis()
