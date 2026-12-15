"""Private, offline Kobo survey QA. Run with the project venv. Never log row values."""
import base64
import codecs
import csv
import hashlib
import html
import io
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import uuid
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path
from statistics import median
from urllib.parse import quote

import geopandas as gpd
from PIL import Image
from shapely.geometry import Point
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / 'data/raw/survey'
OUT = ROOT / 'data/processed/survey'
FIELDS = 'uuid kode surveyor lokasi kelurahan_form lat lon akurasi waktu tutupan kesesuaian foto masalah'.split()
H = ['start','end','today','Nama Surveyor','NIM surveyor','Kode titik survei','Nama jalan atau lokasi','Kelurahan lokasi survei','Koordinat lokasi survei','_Koordinat lokasi survei_latitude','_Koordinat lokasi survei_longitude','_Koordinat lokasi survei_altitude','_Koordinat lokasi survei_precision','Foto lokasi survei','Foto lokasi survei_URL','Jenis pusat aktivitas terdekat (C1)','Kepadatan bangunan sekitar lokasi (pendukung C2)','Jenis jalan pada lokasi survei (C3)','Jenis tutupan lahan dominan pada titik survei (C4)','Apakah lokasi berada dekat persimpangan jalan? (C5)','Apakah tersedia ruang berhenti yang aman bagi kendaraan?','Tingkat kesesuaian lokasi sebagai titik jemput transportasi daring','_id','_uuid','_submission_time','_validation_status','_status','_submitted_by','__version__','meta/rootUuid','_index']
FORM = [3,4,5,6,7,8,13,*range(15,22)]
DOMAINS = {15:'perkantoran|sekolah atau kampus|tempat wisata|pusat perbelanjaan|permukiman|tidak diketahui|fasilitas kesehatan|pasar|stasiun atau terminal',16:'rendah|sedang|tinggi|sangat tinggi|sangat rendah',17:'jalan utama|jalan lingkungan',18:'area terbangun atau permukaan kedap air|tidak dapat dipastikan|vegetasi|lahan terbuka',19:'ya|tidak|tidak yakin',20:'ya|tidak|tidak yakin',21:'tinggi|sedang|rendah'}
IMG = {'.jpg','.jpeg','.png','.webp','.heic','.heif','.tif','.tiff','.bmp','.gif'}
TRACK = {'.gpx','.tcx','.fit','.nmea','.kml','.kmz'}

def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def rel(p): return p.relative_to(ROOT).as_posix()

def csvout(folder,name,fields,rows):
    with (folder/name).open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields); w.writeheader(); w.writerows(rows)

def readcsv(p):
    with p.open(encoding='utf-8',newline='') as f: return list(csv.DictReader(f))

def label(s): return re.sub(r'[\W_]+','',s.casefold())

def number(s):
    try:
        n=float(s);return n if math.isfinite(n) else None
    except ValueError: return None

# A single local Windows Runtime OCR session. Paths via stdin, not shell interpolation.
PS = r'''
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime] > $null
[Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime] > $null
[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime] > $null
$method=([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {$_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'})[0]
function awaitOp($op,$type){$t=$method.MakeGenericMethod($type).Invoke($null,@($op));$t.Wait();$t.Result}
$engine=[Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if(!$engine){exit 2}
foreach($line in ([Console]::In.ReadToEnd().Trim() -split '\s+')){
 $stream=$null;$bitmap=$null
 try{
 $file=awaitOp ([Windows.Storage.StorageFile]::GetFileFromPathAsync([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($line)))) ([Windows.Storage.StorageFile])
 $stream=awaitOp ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
 $decoder=awaitOp ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
 $bitmap=awaitOp ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
 $res=awaitOp ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
 [Console]::WriteLine('OK:'+ [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($res.Text)))
 }catch{[Console]::WriteLine('ERROR')}finally{if($bitmap){$bitmap.Dispose()};if($stream){$stream.Dispose()}}
}
'''

def ocr(paths):
    if not paths: return {}
    data='\n'.join(base64.b64encode(str(p).encode()).decode() for p in paths)
    try:
        result=subprocess.run(['powershell.exe','-NonInteractive','-NoProfile','-EncodedCommand',base64.b64encode(PS.encode('utf-16le')).decode()],input=data,capture_output=True,text=True,timeout=max(120,10*len(paths)))
        lines=result.stdout.splitlines()
        if not result.returncode and len(lines)==len(paths):
            return {p:base64.b64decode(x[3:]).decode() if x.startswith('OK:') else None for p,x in zip(paths,lines)}
    except (OSError,subprocess.TimeoutExpired,UnicodeError): pass
    return dict.fromkeys(paths)

def inspect_image(p):
    d=dict(path=rel(p),bytes=p.stat().st_size,sha256=sha(p),width='',height='',format='',exif=False,exif_gps=False,exif_datetime='',integrity='unreadable')
    try:
        with Image.open(p) as im: im.verify()
        with Image.open(p) as im:
            im.load(); e=im.getexif(); nested=e.get_ifd(34665) if 34665 in e else {}
            d.update(width=im.width,height=im.height,format=im.format,exif=bool(e),exif_gps=bool(e.get_ifd(34853)) if 34853 in e else False,exif_datetime=str(nested.get(36867) or e.get(306) or ''),integrity='ok')
    except (ValueError,OSError,SyntaxError,Image.DecompressionBombError): pass
    return d

def protect_stage(stage):
    # Same-volume Windows moves retain the staged file ACL. Never change raw ACLs.
    if os.name != 'nt':
        stage.chmod(0o700)
        return
    ps = """$ErrorActionPreference='Stop'; $p=[Console]::In.ReadToEnd();
$a=New-Object System.Security.AccessControl.DirectorySecurity;
$a.SetAccessRuleProtection($true,$false);
$me=[Security.Principal.WindowsIdentity]::GetCurrent().User;
foreach($id in @($me.Value,'S-1-5-18','S-1-5-32-544')) {
$sid=New-Object Security.Principal.SecurityIdentifier($id);
$rule=New-Object Security.AccessControl.FileSystemAccessRule($sid,'FullControl','ContainerInherit,ObjectInherit','None','Allow');
$a.AddAccessRule($rule) }; Set-Acl -LiteralPath $p -AclObject $a"""
    subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',ps],
                   input=str(stage),text=True,capture_output=True,check=True)


def publish(stage, out):
    # Stage and back up first. Normalize last: downstream reads that file only.
    files = sorted(stage.iterdir(), key=lambda p: (p.name == 'survei-normalized.csv', p.name))
    done = []
    with tempfile.TemporaryDirectory(dir=stage) as tmp:
        backup = Path(tmp)
        for p in files:
            dest = out / p.name
            if dest.exists():
                os.link(dest, backup / p.name)
        try:
            for p in files:
                os.replace(p, out / p.name)
                done.append(p.name)
        except BaseException:
            for name in reversed(done):
                if (backup / name).exists():
                    os.replace(backup / name, out / name)
                else:
                    (out / name).unlink()
            raise


def main(stage):
    protect_stage(stage)
    files=sorted(p for p in RAW.rglob('*') if p.is_file()); sources=[p for p in files if p.suffix.lower()=='.csv' and 'gps-tracks' not in p.parts]; assert len(sources)==1,'Expected one survey export'
    src=sources[0]; b=src.read_bytes(); enc='utf-8-sig' if b.startswith(codecs.BOM_UTF8) else 'utf-8'; text=b.decode(enc,errors='strict'); delim=csv.Sniffer().sniff(text.splitlines()[0],delimiters=',;\t').delimiter
    it=csv.reader(io.StringIO(text,newline=''),delimiter=delim,strict=True); head=[s.strip() for s in next(it)];assert len(head)==len(H) and set(head)==set(H),'Unexpected export schema'
    order=[head.index(x) for x in H]; rows=[]
    for line in it:
        assert len(line)==len(head),'Ragged export';rows.append([line[i] for i in order])
    assert rows,'Empty export'
    roster=json.loads((OUT/'surveyor-map.json').read_text(encoding='utf-8'));assert set(roster)==set('ABCD') and len({s.casefold() for s in roster.values()})==4
    def who(r):
        hits=[c for c,s in roster.items() if s.casefold() in re.findall(r'\w+',r[3].casefold())];return hits[0] if len(hits)==1 else ''
    ids={c:Counter(x[4] for x in rows if who(x)==c and x[4]).most_common() for c in roster}; modal={c:a[0][0] if a and (len(a)==1 or a[0][1]>a[1][1]) else None for c,a in ids.items()}
    counts={i:Counter(x[i].strip().casefold() for x in rows) for i in [5,13,22,23,29,30]}; coords=Counter((number(x[9]),number(x[10])) for x in rows)
    boundary=ROOT/'data/processed/boundary-klojen.gpkg'; polygons=gpd.read_file(boundary,layer='kelurahan'); trans=Transformer.from_crs(4326,polygons.crs,always_xy=True)
    imgs=[p for p in files if p.suffix.lower() in IMG]; inv={p:inspect_image(p) for p in imgs}; texts=ocr([p for p in imgs if inv[p]['integrity']=='ok']); hashes=Counter(i['sha256'] for i in inv.values()); names=defaultdict(list)
    for p in imgs: names[p.name.casefold()].append(p)
    norm=[]; checks=[]; htmlrows=[]; used=Counter(); audit=[]; acc=[]; hits=Counter(); warn=Counter(); checked=Counter(); gps=Counter(); raw_count=Counter(); ok_count=Counter()
    raw_count_expected=Counter(who(r) for r in rows)
    for row_no,x in enumerate(rows,2):
        group=who(x);raw_count[group]+=1; errors=[]; notes=[]; u=x[23]; code=x[5]; idval=x[4]; d=x[2]
        if any(not x[i].strip() for i in FORM): errors.append('required_form_field_missing')
        if any(not x[i].strip() for i in (0,1,2,9,10,11,12,22,23,24,26,28,29,30)): errors.append('required_metadata_missing')
        for i,domain in DOMAINS.items():
            if x[i].casefold().strip() not in domain.split('|'): notes.append('unrecognised_label_'+str(i))
        if not group: errors.append('surveyor_unresolved')
        if not re.fullmatch(r'[A-D]\d{3}',code): errors.append('code_format')
        if group and not code.startswith(group): errors.append('code_surveyor_conflict')
        if not re.fullmatch('[0-9]{12}',idval) or not group or idval!=modal.get(group) or sum(i==idval for i in modal.values())!=1: errors.append('identity_unconfirmed')
        if any(idval==i and c!=group for c,i in modal.items()): notes.append('identity_matches_other_group_mode')
        for i,tag in [(5,'code'),(13,'attachment_reference'),(22,'submission_id'),(23,'uuid'),(29,'root_uuid'),(30,'index')]:
            if counts[i][x[i].strip().casefold()]>1: errors.append('duplicate_'+tag)
        try: assert str(uuid.UUID(u))==u.lower() and x[29].removeprefix('uuid:').lower()==u.lower()
        except (ValueError,AssertionError): errors.append('uuid_metadata_invalid')
        if not x[22].isdigit() or not x[30].isdigit(): errors.append('metadata_id_invalid')
        try:
            t=datetime.fromisoformat(x[0]); end=datetime.fromisoformat(x[1]); datetime.fromisoformat(x[24]);assert t.utcoffset() is not None and end>=t and date.fromisoformat(d)==t.date()
        except (ValueError,TypeError,AssertionError): errors.append('timestamp_invalid')
        lat,lon,alt,a=map(number,x[9:13]); poly=''; geo='invalid'
        if lat is None or lon is None or not (-90<=lat<=90 and -180<=lon<=180): errors.append('coordinates_invalid')
        else:
            pt=Point(*trans.transform(lon,lat)); matches=list(polygons.loc[polygons.covers(pt),'kelurahan']);poly='|'.join(matches);geo='outside' if not matches else 'boundary_ambiguous' if len(matches)>1 else 'match' if label(poly)==label(x[7]) else 'label_mismatch'
            if geo=='outside':errors.append('outside_study_area')
            elif geo!='match':notes.append(geo)
            if coords[(lat,lon)]>1: notes.append('duplicate_coordinates_review')
        gps[geo]+=1
        if a is None or a<0: errors.append('accuracy_invalid')
        else:
            acc.append(a)
            if a>10: notes.append('accuracy_over_10m')
        if alt is None or list(map(number,x[8].split()))!=[lat,lon,alt,a]: errors.append('geopoint_component_conflict')
        if x[18].casefold()=='tidak dapat dipastikan': notes.append('unknown_landcover')
        named=names[x[13].casefold()]; pair=[p for p in named if u and u.casefold() in [s.lower() for s in p.relative_to(RAW).parts[:-1]]]; photo=pair[0] if len(pair)==1 else None
        if not photo:errors.append('photo_missing_or_ambiguous' if not named or len(pair)>1 else 'photo_uuid_mismatch')
        else:
            used[photo]+=1
            if inv[photo]['integrity']!='ok': errors.append('photo_unreadable')
            if hashes[inv[photo]['sha256']]>1: errors.append('duplicate_photo_content')
        o=texts.get(photo); nmatch=bool(o and re.fullmatch('[0-9]{12}',idval) and re.search(r'(?<!\d)'+r'\s*'.join(idval)+r'(?!\d)',o)); dm=False
        try:
            day=date.fromisoformat(d); months=('januari','februari','maret','april','mei','juni','juli','agustus','september','oktober','november','desember');month=months[day.month-1]; dm=bool(o and re.search(rf'(?<!\d)(?:0?{day.day}[\s./-]+(?:0?{day.month}|{month}|{month[:3]})[\s./-]+(?:{day.year}|{day.year%100:02d})|{re.escape(d)})(?!\d)',o,re.I))
        except ValueError:pass
        state='both_candidates' if nmatch and dm else 'id_candidate' if nmatch else 'date_candidate' if dm else 'no_match' if o is not None else 'not_read';checked[state]+=1
        if errors or notes:
            for reason in errors+notes:
                original=proposal=basis=''
                if reason=='identity_unconfirmed':
                    original=idval; proposal=modal.get(group) or ''; basis='NIM mayoritas kelompok; bukan bukti identitas'
                elif reason=='code_format':
                    original=code; options=[f'{group}{i:03d}' for i in range(1,raw_count_expected[group]+1) if not counts[5][f'{group}{i:03d}'.lower()]]
                    proposal=options[0] if len(options)==1 else ''; basis='Satu celah urutan kelompok jika ada; bukan bukti kode asli'
                elif reason=='label_mismatch':
                    original=x[7];proposal=poly;basis='Hasil join BIG berbeda; cek foto dan radius GPS'
                audit.append(dict(uuid=u,source_row=row_no,issue=reason,disposition='flag_only',field_change='',original=original,proposal=proposal,after=original,basis=basis or 'Pertahankan sumber; tinjau privat'))
        for e in errors:hits[e]+=1
        for n in notes:warn[n]+=1
        if not errors:ok_count[group]+=1
        foto=rel(photo) if photo else '';masalah=';'.join(errors)
        norm.append(dict(zip(FIELDS,[u,code,group,x[6],x[7],x[9],x[10],x[12],x[0],x[18],x[21],foto,masalah])))
        checks.append(dict(source_row=row_no,uuid=u,kode=code,surveyor=group,nim_form=idval,nim_group_mode=modal.get(group),kelurahan_form=x[7],kelurahan_spatial=poly,spatial=geo,photo_name_matches=len(named),photo_name_uuid_matches=len(pair),foto=foto,ocr=state,handwritten_id_date='manual_pending',warnings=';'.join(notes),masalah=masalah))
        esc=lambda v:html.escape(str(v),quote=True)
        imgurl=quote(os.path.relpath(photo,OUT).replace('\\','/'),safe='/') if photo else ''
        link=f'<a href="{imgurl}"><img loading="lazy" width="360" src="{imgurl}" alt="Open original evidence"></a>' if photo else 'No unambiguous image'
        htmlrows.append(f'<article><h2>{esc(code)} · row {row_no}</h2><p>Form ID: {esc(idval)} · Group mode (not a roster): {esc(modal.get(group))} · Date: {esc(d)}</p><p>{esc(masalah)} {esc(";".join(notes))} · OCR: {state}</p>{link}</article>')
    for p,i in inv.items():i['linked_rows']=used[p];i['ocr_executed']=texts.get(p) is not None
    tracks=[p for p in files if p.suffix.lower() in TRACK or ('gps-tracks' in p.parts and p.suffix.lower() in {'.geojson','.csv','.json','.igc','.nmea'}) or 'track' in p.stem.lower()]; schema=[dict(column=h,role='form' if i in FORM else 'auxiliary',nonempty=sum(bool(x[i].strip()) for x in rows),distinct=len({x[i] for x in rows})) for i,h in enumerate(H)]
    csvout(stage,'survei-normalized.csv',FIELDS,norm);csvout(stage,'field-inventory.csv',schema[0],schema);csvout(stage,'photo-inventory.csv',list(next(iter(inv.values()))) if inv else ['path','sha256','linked_rows'],inv.values());csvout(stage,'review-checklist.csv',checks[0],checks);csvout(stage,'corrections-audit.csv',['uuid','source_row','issue','disposition','field_change','original','proposal','after','basis'],audit)
    (stage/'photo-review.html').write_text('''<!doctype html><meta charset=utf-8><meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self' file:"><title>Private survey photo review</title><h1>Private · local evidence review</h1><p>Open each original. Compare the handwritten student number and date on the paper against the form. OCR candidates alone do not confirm handwriting or identity. Record decisions separately with UUID, reviewer, evidence and date; the generated checklist is replaced on rerun.</p>'''+''.join(htmlrows),encoding='utf-8')
    stats=dict(rows=len(rows),form_fields=len(FORM),auxiliary_columns=len(H)-len(FORM),missing_form_cells=sum(not x[i].strip() for x in rows for i in FORM),encoding=enc,delimiter=delim,raw_by_surveyor=dict(raw_count),pass_by_surveyor=dict(ok_count),nonblocking_rows=sum(ok_count.values()),blocked_rows=len(rows)-sum(ok_count.values()),blockers=dict(hits),warnings=dict(warn),spatial=dict(gps),accuracy_m=dict(n=len(acc),over_10m=sum(v>10 for v in acc),min=min(acc),mean=sum(acc)/len(acc),median=median(acc),max=max(acc)) if acc else dict(n=0,over_10m=0),photos=len(inv),linked_once=sum(n==1 for n in used.values()),orphans=sum(not used[p] for p in imgs),distinct_photo_sha256=len(hashes),decoded=sum(i['integrity']=='ok' for i in inv.values()),with_exif=sum(i['exif'] for i in inv.values()),with_exif_gps=sum(i['exif_gps'] for i in inv.values()),dimensions=dict(Counter(f"{i['width']}x{i['height']}" for i in inv.values())),ocr=dict(checked),manual_pending=len(rows),survey_track_candidates=len(tracks),geotrace_columns=sum('geotrace' in h.casefold() for h in head),corrections_applied=0)
    (stage/'stats.json').write_text(json.dumps(stats,indent=2),encoding='utf-8')
    manifest=[dict(path=rel(p),sha256=inv[p]['sha256'] if p in inv else sha(p)) for p in [*files,boundary,OUT/'surveyor-map.json']];manifest.extend(dict(path=rel(OUT/p.name),sha256=sha(p)) for p in sorted(stage.iterdir()));csvout(stage,'checksums.csv',['path','sha256'],manifest)
    # Exact serialization/readback, complete row accounting and original-file digest verification.
    assert readcsv(stage/'survei-normalized.csv')==norm and len(checks)==len(rows) and len(inv)==len(imgs)
    assert list(norm[0])==FIELDS and all(not r['masalah'] or r['masalah'].split(';')[0] in hits for r in norm)
    assert all(sha((stage/Path(i['path']).name) if (stage/Path(i['path']).name).exists() else ROOT/i['path'])==i['sha256'] for i in manifest)
    publish(stage, OUT)
    return stats

if __name__=='__main__':
    try:
        if not __debug__: raise RuntimeError('Assertions required')
        OUT.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=OUT) as tmp: print(json.dumps(main(Path(tmp))))
    except Exception as exc:
        print(f'Private normalization failed ({type(exc).__name__}); no row values logged.',file=sys.stderr); sys.exit(1)
