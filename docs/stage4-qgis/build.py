"""Buat dan buka kembali salinan QGIS privat tanpa kredensial."""
import csv, json, os
from pathlib import Path
from uuid import uuid4
os.environ.setdefault('QT_QPA_PLATFORM','offscreen');os.environ.setdefault('GDAL_PAM_ENABLED','NO')
from qgis.core import (QgsApplication,QgsProject,QgsVectorLayer,QgsMarkerSymbol,QgsRendererCategory,QgsCategorizedSymbolRenderer,QgsReferencedRectangle,QgsExpression)
from qgis.PyQt.QtGui import QColor
root=Path(__file__).resolve().parents[2]; maps=root/'maps'; data=root/'data/processed/survey'
app=QgsApplication([],False)
if os.getenv('QGIS_PREFIX_PATH'):app.setPrefixPath(os.environ['QGIS_PREFIX_PATH'],True)
app.initQgis(); p=QgsProject.instance()
if not p.read(str(maps/'klojen-tahap3.qgz')) or p.crs().postgisSrid()!=32749: raise RuntimeError('Proyek sumber gagal')
base=len(p.mapLayers()); p.setTitle('Klojen — pemeriksaan survei Tahap 4'); group=p.layerTreeRoot().insertGroup(0,'Survei lapangan — privat')
status_group=group.addGroup('Status teknis'); theme=group.addGroup('Tema observasi')
with (data/'survei-validation.csv').open(encoding='utf-8-sig') as f: counts,=csv.DictReader(f)
expr="status = 'valid'"
def layer(name,subset=None):
    lay=QgsVectorLayer((data/'survei-staging.gpkg').as_posix()+'|layername=survei_staging|option:IMMUTABLE=YES', name,'ogr');assert lay.isValid() and lay.crs()==p.crs()
    if subset and not lay.setSubsetString(subset):raise RuntimeError('Filter gagal')
    lay.setReadOnly(True);p.addMapLayer(lay,False);return lay

def add(lay,on=False,parent=theme):parent.addLayer(lay).setItemVisibilityChecked(on)
def style(lay,attr,items):
    cats=[]
    for val,label,color in items:
        s=QgsMarkerSymbol.createSimple({'name':'circle','size':'2.4','outline_width':'0.18','outline_color':'#ffffff'});s.setColor(QColor(color));cats.append(QgsRendererCategory(val,s,label))
    lay.setRenderer(QgsCategorizedSymbolRenderer(attr,cats))
good=layer('Kandidat lolos teknis (bukan bukti final)',expr);good.renderer().symbol().setColor(QColor('#178463'));add(good,True,status_group)
review=layer('Perlu pemeriksaan',"status = 'review'");review.renderer().symbol().setColor(QColor('#c94831'));add(review,True,status_group)
allp=layer('Seluruh pengiriman (staging)');add(allp,parent=group)
assert (good.featureCount(),review.featureCount(),allp.featureCount())==tuple(int(counts[k]) for k in ('valid','review','total'))
for field,title,colors in [('surveyor','Surveyor',['#0072B2','#E69F00','#009E73','#CC79A7']),('kesesuaian','Kesesuaian aktual',['#b33c33','#e5a740','#32855c']),('tutupan','Tutupan lahan aktual',['#815f43','#ce9c30','#747c84','#26805c'])]:
    l=layer(title);idx=l.fields().indexFromName(field);assert idx>=0
    vals={'surveyor':list('ABCD'),'kesesuaian':['rendah','sedang','tinggi'],
          'tutupan':['lahan terbuka','tidak dapat dipastikan','area terbangun atau permukaan kedap air','vegetasi']}[field]
    attr=field if field=='surveyor' else f'lower(trim("{field}"))'
    style(l,attr,[(v,v,colors[i]) for i,v in enumerate(vals)]+[(None,'Lain / tidak tersedia','#aaaaaa')]);add(l)
l=layer('Ketidakpastian GPS (m)');assert l.fields().indexFromName('akurasi')>=0
style(l,'CASE WHEN "akurasi" IS NULL THEN 0 WHEN "akurasi" <= 10 THEN 1 WHEN "akurasi" <= 20 THEN 2 WHEN "akurasi" <= 50 THEN 3 ELSE 4 END',[(0,'Tidak ada','#888888'),(1,'≤10 m','#277a62'),(2,'>10–20 m','#86ad52'),(3,'>20–50 m','#d7932c'),(4,'>50 m','#b93d31')]);add(l)
b=p.mapLayersByName('kecamatan')[0].extent();b.scale(1.12);p.viewSettings().setDefaultViewExtent(QgsReferencedRectangle(b,p.crs())); expected={x.name():x.featureCount() for x in group.findLayers() for x in [x.layer()]};n=base+len(expected)
tmp=maps/('.tahap4-'+uuid4().hex+'.qgz');target=maps/'klojen-tahap4.qgz'
def reopen(path):
    p.clear()
    if not p.read(str(path)) or len(p.mapLayers())!=n or p.crs().postgisSrid()!=32749 or not all(lay.isValid() for lay in p.mapLayers().values()):
        raise RuntimeError('Gagal membuka salinan lengkap')
    for name,count in expected.items():
        lay,=p.mapLayersByName(name)
        if not lay.readOnly() or lay.crs()!=p.crs() or lay.featureCount()!=count:
            raise RuntimeError('Pemeriksaan layer gagal: '+name)
try:
    if not p.write(str(tmp)):raise RuntimeError('Gagal menulis QGZ')
    reopen(tmp);p.clear();os.replace(tmp,target);reopen(target)
finally:
    p.clear();tmp.unlink(missing_ok=True)
print('QGZ OK:',n,'layer; staging',expected['Seluruh pengiriman (staging)'],'kandidat',counts['valid'],flush=True)
(data/'qa-qgis.json').write_text(json.dumps({'layers':n,'features':expected,'epsg':32749,'reopened':True},ensure_ascii=False,indent=2),encoding='utf8')
