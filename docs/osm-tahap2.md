# OSM tahap 2 — Kecamatan Klojen

**Status: ketiga layer sudah dipotong atau diseleksi terhadap poligon Kecamatan Klojen, Kota Malang (35.73.02), bukan sekadar bbox.** Masker: `data/processed/boundary-klojen.gpkg`, layer `kecamatan` (satu poligon, 8,741 km² setelah pembulatan). Semua keluaran berada di `data/processed/osm-klojen.gpkg`, EPSG:32749 (WGS 84 / UTM zona 49S, meter).

| Layer | Hasil | Pemakaian |
|---|---:|---|
| `jalan` | 3.163 way, 244,535 km | C3: `motor=1` memilih 2.351 way calon akses kendaraan; panjang dihitung **sesudah** clip. Satu way dapat menjadi multipart. Total panjang mencakup jalur nonmotor dan dua arah jalan terpisah, bukan panjang koridor unik. |
| `simpang` | 2.246 node | C5: simpang topologis dengan sedikitnya tiga tetangga berbeda. Identitas asli tersimpan sebagai `osm_node_id`. |
| `poi` | 1.788 objek | C1: lokasi aktivitas menurut tag; `osm_key` membedakan node/way/relation bernomor sama. Hitungan objek peta, **bukan** jumlah institusi atau pintu masuk. |

### Sumber, waktu dan arsip

Data jalan, node dan POI: **© OpenStreetMap contributors**, [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/); sertakan [atribusi OSM](https://www.openstreetmap.org/copyright) pada peta dan distribusi. Sumber unduhan yang berhasil adalah **OSM API v0.6 `/map`**, bukan Overpass. [Contoh permintaan asli](https://api.openstreetmap.org/api/0.6/map?bbox=112.60800%2C-8.00300%2C112.62000%2C-7.98875). Dua belas respons XML asli (69.182.032 byte) tersimpan di `data/raw/osm/klojen-*.osm`. Setiap berkas dilengkapi `.meta.json` berisi URL persis, bbox, waktu penerimaan UTC, tanggal HTTP, ukuran, lisensi, dan SHA-256. Unduhan utama: **15 Desember 2026, 04:38:42–04:39:14 UTC** (waktu akhir dibulatkan). Ini waktu akuisisi, bukan waktu survei atau satu snapshot atomik; cap waktu dan versi per elemen tersedia di XML. Arsip diberi atribut Windows *read-only*, bukan media WORM. Jangan ubah arsip saat memperbarui produk.

Bbox gabungan (barat, selatan, timur, utara; WGS 84): **112.608, −8.003, 112.644, −7.946**. Dasar pemilihan sebelum batas akhir tersedia: [daftar resmi 11 kelurahan](https://kecklojen.malangkota.go.id/profil/) dicocokkan dengan [11 relasi OSM di Nominatim](https://nominatim.openstreetmap.org/lookup?osm_ids=R19979079%2CR19979080%2CR19979081%2CR19979082%2CR19979083%2CR19985151%2CR19985152%2CR19986541%2CR19986542%2CR19986579%2CR19988649&format=jsonv2). Gabungan extent mereka 112.6125225, −7.9993779, 112.6396723, −7.9498654. Bbox ekstraksi memberi margin di keempat sisi; pengujian terpisah memastikan seluruh poligon proyek juga tercakup. Respons Nominatim: `bukti-11-kelurahan.json`, 04:38:16 UTC, SHA-256 `bddf8ed1d7790efcf4d9a04e28bbacb8378aa93974e26522da1765e601898d90`. Kelurahan Klojen sendiri bukan kecamatan.

### Derivasi dan batas interpretasi

- **Jalan.** Way bertag `highway`, sedikitnya dua node, kecuali `area=yes`; koordinat lon/lat benar-benar diproyeksikan, lalu garis diiris dengan poligon batas. `motor` adalah asumsi dari kelas dan hierarki tag `motorcar`/`motorcycle` → `motor_vehicle` → `vehicle` → `access`. Sedikitnya satu moda tidak bertag `no/private`. Jalan layanan termasuk; kaki, tangga dan sepeda tidak membentuk simpang kendaraan. Tag kosong bukan bukti izin menjemput. Pembatasan waktu, gerbang, arah manuver, `destination` dan izin khusus tidak dievaluasi. Gunakan atribut jalan dan cek lapangan sebelum merekomendasikan penjemputan.
- **Simpang.** Dibangun **sebelum clip** dari pasangan node berurutan pada way `motor=1`, sebagai graf tak berarah. Tetangga dideduplikasi menurut ID, bukan koordinat atau jumlah way. Simpul asli kemudian dipilih dengan `covers`. Jadi tekukan dan pemisah way berderajat dua, titik irisan buatan di batas, serta persilangan layang tanpa node bersama tidak menjadi simpang. `derajat`, `tetangga`, `jumlah_way` dan `way_ids` memungkinkan audit ke XML. Bundaran/jalan terbagi dapat menghasilkan beberapa simpul nyata untuk satu simpang fisik; kesalahan konektivitas sumber tidak dibetulkan.
- **POI.** Klasifikasi berbasis tag, satu kategori utama per objek; aturan dan prioritas lengkap ada di lampiran. Tidak menebak fungsi dari nama. Jika tag fungsi tidak cocok, jenis bangunan tertentu dapat dijadikan proksi (`proksi_bangunan=1`, 237 objek). Node dipertahankan; area diwakili titik di dalam komponen terluas setelah memperhitungkan lubang, garis oleh titik tengah panjangnya, relasi `stop_area` oleh anggota stop/platform pertama yang tersedia. Seleksi wilayah dilakukan terhadap titik wakil, **bukan** setiap tapak yang menyentuh batas. Titik bukan jaminan lokasi gerbang atau titik jemput. Kampus, gedung, halte, serta POI node dan poligon dapat merepresentasikan kegiatan yang sama; lakukan konsolidasi jika menghitung jumlah fasilitas. Kelengkapan OSM dan status operasi belum diuji di lapangan.

| Kategori POI | Objek | Kategori POI | Objek |
|---|---:|---|---:|
| Sekolah | 233 | Perguruan tinggi | 34 |
| Pasar | 9 | Mal | 8 |
| Kantor | 88 | Kesehatan | 197 |
| Stasiun/terminal | 4 | Halte/peron | 22 |
| Pertokoan | 299 | Makan/minum | 266 |
| Ibadah | 147 | Wisata/akomodasi | 91 |
| Rekreasi/olahraga | 221 | Layanan lain | 169 |

### Hasil QA

- Hash 12 XML cocok sebelum diproses. Setelah deduplikasi lintas petak: 240.544 node, 53.887 way, 312 relasi; tidak ada konflik versi antarpetak. Satu relasi kandidat kampus (`20149488`) tidak lengkap dalam ekstrak petak. [Respons relasi lengkap](https://api.openstreetmap.org/api/0.6/relation/20149488/full) diarsipkan terpisah (`cek-relasi-20149488.osm`, metadata pendamping, 04:41:33 UTC); geometri cincin luarnya teruji terpisah dari kecamatan sehingga tidak menambah POI di dalam batas.
- GeoPackage dibuka kembali: jumlah dan kunci unik sesuai tabel, ketiga CRS EPSG:32749, seluruh geometri valid, tidak kosong, tidak null, tercakup masker (toleransi numerik 0,000001 m). Tiga indeks spasial RTree terdaftar; `PRAGMA integrity_check` mengembalikan `ok`. SHA-256 WKB masker yang digunakan: `016fa6bd6c55441b96f3a7c06f8f40a76cf076e5b26cbb7c5903ad4311d391e8`.
- Derajat simpang: 2.080 berderajat 3; 162 berderajat 4; tiga berderajat 5; satu berderajat 7. Ada 515 POI tanpa nama; nama kosong dipertahankan. Tidak ada verifikasi terhadap sensus POI atau arus lalu lintas. Untuk raster jarak yang boleh mempertimbangkan tujuan di luar kecamatan, gunakan arsip bermargin dan potong **raster hasil**, bukan hanya fitur yang sudah dipotong, agar jarak di tepi tidak membesar.


## Lampiran: reproduksi dari arsip lokal

Jalankan dari akar proyek dengan `.venv/Scripts/python`. Skrip memerlukan salinan input dan folder keluaran tanpa `osm-klojen.gpkg`; tidak menimpa produk lama.

```python
from pathlib import Path
import xml.etree.ElementTree as ET,json,hashlib,collections
raw=Path('data/raw/osm');proc=Path('data/processed');nodes={};ways={};rels={}; mixed=set()
for p in sorted(raw.glob('klojen-*.osm')):
 b=p.read_bytes();assert hashlib.sha256(b).hexdigest()==json.loads(p.with_suffix('.meta.json').read_text())['sha256']; root=ET.fromstring(b)
 for el in root:
  typ=el.tag
  if typ not in ('node','way','relation'):continue
  i=int(el.get('id'));v=int(el.get('version'));pool={'node':nodes,'way':ways,'relation':rels}[typ];old=pool.get(i)
  if old and v!=old[0]:mixed.add((typ,i))
  if old and old[0]>=v:continue
  t={a.get('k'):a.get('v') for a in el.findall('tag')}
  val=(float(el.get('lon')),float(el.get('lat'))) if typ=='node' else [int(n.get('ref')) for n in el.findall('nd')] if typ=='way' else [(m.get('type'),int(m.get('ref')),m.get('role')) for m in el.findall('member')]
  pool[i]=(v,t,val)
import shapely as sh,geopandas as gpd,sqlite3
from shapely.geometry import Point,LineString,Polygon,box,MultiLineString
from shapely.ops import polygonize,unary_union
from pyproj import Transformer
from collections import defaultdict,Counter
bpath=proc/'boundary-klojen.gpkg'; bound=gpd.read_file(bpath,layer='kecamatan');assert len(bound)==1 and bound.iloc[0]['kode_kec']=='35.73.02';mask=bound.to_crs(32749).geometry.iloc[0]; assert mask.is_valid and box(112.608,-8.003,112.644,-7.946).covers(bound.to_crs(4326).geometry.iloc[0]);tr=Transformer.from_crs(4326,32749,always_xy=True); coords={i:tr.transform(*n[2]) for i,n in nodes.items()};roads=[];cross=[];pois=[]; adj=defaultdict(set);inc=defaultdict(set);skip=Counter()
traffic=set('motorway trunk primary secondary tertiary motorway_link trunk_link primary_link secondary_link tertiary_link unclassified residential living_street service road track'.split());blocked={'no','private'}
def parts(g,kind):
 if g.is_empty:return []
 if g.geom_type==kind:return [g]
 return [p for c in getattr(g,'geoms',[]) for p in parts(c,kind)]
for i,(v,t,ns) in ways.items():
 h=t.get('highway');
 if not h or t.get('area')=='yes' or len(ns)<2:continue
 ok=h in traffic and any(next((t[k] for k in (mode,'motor_vehicle','vehicle','access') if k in t),'yes') not in blocked for mode in ('motorcar','motorcycle'))
 if ok:
  for a,b in zip(ns,ns[1:]):
   if a==b:continue
   adj[a].add(b);adj[b].add(a);inc[a].add(i);inc[b].add(i)
 g=LineString([coords[n] for n in ns]); pcs=parts(g.intersection(mask),'LineString');
 if not pcs:continue
 gg=MultiLineString(pcs); roads.append(dict(osm_way_id=i,versi=v,nama=t.get('name'),**{k:t.get(k) for k in ('highway','service','access','motor_vehicle','motorcycle','motorcar','oneway','bridge','tunnel','layer','lanes','maxspeed','surface')},motor=int(ok),panjang_m=gg.length,geometry=gg))
for i,nb in adj.items():
 if len(nb)>=3 and mask.covers(p:=Point(coords[i])):cross.append(dict(osm_node_id=i,derajat=len(nb),jumlah_way=len(inc[i]),way_ids=','.join(map(str,sorted(inc[i]))),tetangga=','.join(map(str,sorted(nb))),geometry=p))
def classify(t):
 a=t.get('amenity','');b=t.get('building','');shop=t.get('shop','');rail=t.get('railway','');pt=t.get('public_transport','');h=t.get('healthcare','')
 for hit,cat,key in [(a in ('university','college'),'perguruan_tinggi','amenity'),(a in ('school','kindergarten','prep_school','music_school','language_school','driving_school'),'sekolah','amenity'),(a=='marketplace','pasar','amenity'),(shop in ('mall','shopping_centre'),'mal','shop'),(a in ('hospital','clinic','doctors','dentist','pharmacy','nursing_home'),'kesehatan','amenity'),(bool(h and h!='no'),'kesehatan','healthcare'),(rail in ('station','halt'),'stasiun_terminal','railway'),(a in ('bus_station','ferry_terminal'),'stasiun_terminal','amenity'),(pt=='station','stasiun_terminal','public_transport'),(bool(t.get('office') not in (None,'no','vacant')),'kantor','office'),(a in ('townhall','post_office','courthouse','police','fire_station'),'kantor','amenity'),(t.get('highway')=='bus_stop','halte_peron','highway'),(pt in ('platform','stop_position','stop_area'),'halte_peron','public_transport'),(shop not in ('','no','vacant'),'pertokoan','shop'),(a in ('restaurant','fast_food','cafe','food_court','bar','pub'),'makan_minum','amenity'),(a=='place_of_worship','ibadah','amenity'),(bool(t.get('tourism') not in (None,'no')),'wisata_akomodasi','tourism'),(bool(t.get('leisure') not in (None,'no')),'rekreasi_olahraga','leisure'),(a in ('bank','atm','fuel','cinema','theatre','library','arts_centre','community_centre','social_facility','events_venue','conference_centre','taxi','parking','car_rental','childcare','public_building'),'layanan_lain','amenity')]:
  if hit:return cat,key,t[key]
 fallback={'school':'sekolah','kindergarten':'sekolah','university':'perguruan_tinggi','college':'perguruan_tinggi','hospital':'kesehatan','clinic':'kesehatan','office':'kantor','government':'kantor','train_station':'stasiun_terminal','transportation':'transportasi_lain','stadium':'rekreasi_olahraga'}
 if b in fallback:return fallback[b],'building',b
 return None
for typ,pool in [('node',nodes),('way',ways),('relation',rels)]:
 for i,(v,t,geom) in pool.items():
  c=classify(t)
  if not c:continue
  if typ=='node':p=Point(coords[i]);method='node'
  elif typ=='way':
   xy=[coords[n] for n in geom];
   if geom[0]==geom[-1] and len(geom)>=4:
    poly=parts(sh.make_valid(Polygon(xy)),'Polygon');
    if not poly:skip['way_degenerat']+=1;continue
    p=max(poly,key=lambda x:x.area).representative_point();method='titik_dalam_area'
   else:p=LineString(xy).interpolate(.5,normalized=True);method='tengah_garis'
  elif t.get('type')=='multipolygon':
   rings=[(ref,role) for ty,ref,role in geom if ty=='way' and role in ('','outer','inner')];
   if not rings or any(ref not in ways for ref,role in rings):skip['rel_tidak_lengkap']+=1;continue
   def make_rings(inner):return list(polygonize([LineString([coords[n] for n in ways[ref][2]]) for ref,role in rings if (role=='inner')==inner]))
   outer=make_rings(False);holes=make_rings(True); poly=parts(unary_union(outer).difference(unary_union(holes)),'Polygon');
   if not poly:skip['rel_tanpa_area']+=1;continue
   p=max(poly,key=lambda x:x.area).representative_point();method='titik_dalam_relasi'
  elif t.get('public_transport')=='stop_area':
   stops=[ref for ty,ref,role in geom if ty=='node' and ref in nodes and role in ('stop','platform')];
   if not stops:skip['stop_area_tanpa_simpul']+=1;continue
   p=Point(coords[stops[0]]);method='anggota_stop_area'
  else:skip['rel_nonarea']+=1;continue
  if mask.covers(p):pois.append(dict(osm_type=typ,osm_id=i,osm_key=f'{typ}/{i}',versi=v,nama=t.get('name'),kategori=c[0],tag_k=c[1],tag_v=c[2],proksi_bangunan=int(c[1]=='building'),metode=method,geometry=p))
layers={'jalan':roads,'simpang':cross,'poi':pois};gp=proc/'osm-klojen.gpkg';assert not gp.exists(), 'Gunakan folder keluaran kosong';stats={}
for k,rows in layers.items():
 df=gpd.GeoDataFrame(rows,crs=32749);df.to_file(gp,layer=k,driver='GPKG',index=False,layer_metadata={'sumber':'© OpenStreetMap contributors; https://www.openstreetmap.org/copyright','lisensi_osm':'ODbL 1.0','cakupan':'Kecamatan Klojen (35.73.02); lihat docs/osm-tahap2.md'})
 actual=gpd.read_file(gp,layer=k);idcol={'jalan':'osm_way_id','simpang':'osm_node_id','poi':'osm_key'}[k];assert len(actual)==len(rows) and actual[idcol].is_unique and actual.crs.to_epsg()==32749 and actual.geometry.is_valid.all() and not actual.geometry.is_empty.any() and actual.geometry.notna().all() and actual.geometry.covered_by(mask.buffer(0.000001)).all();stats[k]=len(rows)
with sqlite3.connect(gp) as db:assert db.execute('pragma integrity_check').fetchone()==('ok',) and len(db.execute("select * from gpkg_extensions where extension_name='gpkg_rtree_index'").fetchall())==3
print(json.dumps(dict(n=stats,skip=skip,osm=[len(nodes),len(ways),len(rels)],mixed=len(mixed),motor=sum(x['motor'] for x in roads),km=sum(x['panjang_m'] for x in roads)/1000,poi=Counter(x['kategori'] for x in pois),proksi=sum(x['proksi_bangunan'] for x in pois),noname=sum(x['nama']==None for x in pois),derajat=Counter(x['derajat'] for x in cross),bhash=hashlib.sha256(mask.wkb).hexdigest()),ensure_ascii=False))
```
