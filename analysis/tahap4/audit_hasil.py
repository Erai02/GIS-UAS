"""Pemeriksaan integrasi independen dengan CSV sumber dan query read-only; cetak agregat saja."""
import csv
import hashlib
import io
import json
import sys
from collections import Counter
from pathlib import Path
from uuid import UUID

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'database'))
from import_public import connect


def main():
    folder=ROOT/'data/processed/survey'; survey,=(p for p in (ROOT/'data/raw/survey').rglob('*.csv') if 'gps-tracks' not in p.parts); content=survey.read_bytes(); text=content.decode('utf-8-sig'); header=text.splitlines()[0]; sep=csv.Sniffer().sniff(header,delimiters=',;\t').delimiter
    rows=list(csv.DictReader(io.StringIO(text,newline=''),delimiter=sep)); raw={str(UUID(r['_uuid'].strip())):r for r in rows}
    if len(raw)!=len(rows):raise ValueError('UUID sumber tidak unik')
    with connect() as con:
        con.execute('SET TRANSACTION READ ONLY'); items=con.execute('select uuid,kode,lat,lon,akurasi,status,ST_SRID(geom),ST_IsValid(geom),ST_IsEmpty(geom),c4_prediksi from gis.survei_staging').fetchall(); main_ids={str(u[0]) for u in con.execute('select uuid from gis.titik_survei where tahap4_managed')}
        if con.execute('select count(*) from gis.tutupan_lahan').fetchone()[0]:raise ValueError('Layer klasifikasi tidak lagi kosong')
    if set(raw)!={x[0] for x in items} or len(items)!=len(rows):raise ValueError('UUID staging dan sumber tidak cocok')
    for u,code,lat,lon,acc,status,srid,valid,empty,pred in items:
        r=raw[u]; original=tuple(float(r['_Koordinat lokasi survei_'+k]) for k in ('latitude','longitude','precision'))
        if original!=(lat,lon,acc) or (srid,valid,empty,pred)!=(32749,True,False,None):raise ValueError('Koordinat, akurasi, CRS, geometri atau C4 berubah')
    if main_ids!={x[0] for x in items if x[5]=='valid'}:raise ValueError('UUID tabel utama tidak sama dengan kandidat teknis')
    with (folder/'survei-kandidat-valid.csv').open(encoding='utf-8-sig',newline='') as f:
        exported=list(csv.DictReader(f)); assert len(exported)==len(main_ids) and {r['uuid'] for r in exported}==main_ids
    metrics=dict(rows=len(rows),columns=len(rows[0]),uuid_matched=len(items),main_equals_valid=True,coords_accuracy_preserved=len(items),source_sha256=hashlib.sha256(content).hexdigest());print(json.dumps(metrics))

if __name__=='__main__':main()
