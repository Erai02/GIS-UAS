"""Tujuh grafik survei, kohor terpisah dan laporan agregat lokal."""
from pathlib import Path
import json
import hashlib
import pandas as pd
import geopandas as gpd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[2]; DATA=ROOT/'data/processed/survey'; OUT=ROOT/'evidence/tahap4'

def main():
    OUT.mkdir(exist_ok=True,parents=True)
    g=gpd.read_file(DATA/'survei-staging.gpkg',layer='survei_staging')
    valid=pd.read_csv(DATA/'survei-kandidat-valid.csv',dtype=str,encoding='utf-8-sig')
    manifest,=pd.read_csv(DATA/'survei-validation.csv').to_dict('records')
    digest=hashlib.sha256((DATA/'survei-normalized.csv').read_bytes()).hexdigest()
    ok=g.status.eq('valid'); ids=set(valid.uuid)
    if not (digest==manifest['sumber_sha256'] and g.sumber_sha256.eq(digest).all() and
            g.status.isin(['valid','review']).all() and g.crs.to_epsg()==32749 and
            (len(g),int(ok.sum()),int((~ok).sum()))==tuple(manifest[k] for k in ('total','valid','review')) and
            valid.uuid.notna().all() and valid.uuid.is_unique and g.loc[ok,'uuid'].is_unique and ids==set(g.loc[ok,'uuid'])):
        raise ValueError('Ekspor tidak lengkap atau bukan satu snapshot; ulangi integrasi sebelum grafik')
    # Canonical analysis labels; never rewrite survey answers or infer a missing class.
    wp_labels=['rendah','sedang','tinggi']
    lc_labels=['area terbangun atau permukaan kedap air','vegetasi','lahan terbuka']
    for col,allowed in [('kesesuaian',wp_labels),('tutupan',lc_labels+['tidak dapat dipastikan'])]:
        normalized=g[col].astype('string').str.strip().str.casefold()
        g[col]=normalized.where(normalized.isin(allowed),'Tidak terpetakan')
    g['surveyor']=g.surveyor.where(g.surveyor.isin(list('ABCD')),'Belum terpetakan')
    def save(fig,name):fig.tight_layout();fig.savefig(OUT/(name+'.png'),dpi=155,bbox_inches='tight');plt.close(fig)
    def bar(s,title,name):
        s=s.fillna('Tidak terpetakan').value_counts();fig,ax=plt.subplots(figsize=(8,4));bars=ax.barh(s.index,s.values,color='#307b80');ax.set(title=title,xlabel='Jumlah pengiriman');ax.bar_label(bars,padding=2);ax.margins(x=.12);save(fig,name)
    bar(g.surveyor,'Pengiriman per surveyor','01-surveyor');bar(g.kelurahan_spasial,'Kelurahan hasil spatial join BIG','02-kelurahan');bar(g.kesesuaian,'Kesesuaian lokasi menurut survei','03-kesesuaian');bar(g.tutupan,'Tutupan lahan menurut survei','04-tutupan')
    a=pd.to_numeric(g.akurasi,errors='coerce');fig,ax=plt.subplots();ax.hist(a.dropna(),bins=10,color='#4b8099',edgecolor='white');ax.set(title='Ketidakpastian horizontal yang dilaporkan GPS',xlabel='Ketidakpastian (m)',ylabel='Jumlah pengiriman');save(fig,'05-gps')
    bounds=gpd.read_file(ROOT/'data/processed/boundary-klojen.gpkg',layer='kelurahan');assert bounds.crs==g.crs
    for sel,title,name in [(g,'Seluruh titik survei','08-persebaran'),(g.loc[~ok],'Titik yang memerlukan pemeriksaan','09-perlu-review')]:
        fig,ax=plt.subplots(figsize=(7,8));bounds.boundary.plot(ax=ax,color='#87959d',linewidth=.7,label='Batas kelurahan BIG');
        for s,k in zip([*'ABCD','Belum terpetakan'],['#147783','#ce8c19','#854db0','#bd4943','#777777']):
            v=sel[(sel.surveyor==s) & sel.geometry.notna() & ~sel.geometry.is_empty];
            if len(v):v.plot(ax=ax,color=k,markersize=15,label=f'{s}: {len(v)}')
        ax.legend();ax.set_aspect('equal');ax.ticklabel_format(style='plain',useOffset=False);ax.set(title=f'{title} ({int((sel.geometry.notna() & ~sel.geometry.is_empty).sum())}/{len(sel)} dapat dipetakan)',xlabel='Easting UTM 49S (m)',ylabel='Northing (m)');save(fig,name)
    wp=g[ok & g.kesesuaian.isin(wp_labels)]
    wp[['uuid','kesesuaian']].to_csv(DATA/'kohor-evaluasi-wp-kandidat.csv',index=False)
    lc=g[ok & g.tutupan.isin(lc_labels) & a.between(0,10)]
    lc[['uuid','tutupan','akurasi']].to_csv(DATA/'reservasi-uji-tutupan-jangan-latih.csv',index=False)
    counts=pd.crosstab(g.surveyor,ok).reindex(index=list('ABCD'),columns=[False,True],fill_value=0);counts.columns=['review','kandidat'];counts['semua']=counts.sum(axis=1);counts['kurang_25']=(25-counts.kandidat).clip(lower=0)
    summary={'total':len(g),'kandidat_teknis':len(ids),'perlu_review':len(g)-len(ids),'surveyor':counts.to_dict('index'),'kelurahan_form':g.kelurahan_form.value_counts(dropna=False).to_dict(),'kelurahan_spasial':g.kelurahan_spasial.fillna('tidak_terpetakan').value_counts().to_dict(),'kesesuaian':g.kesesuaian.value_counts().to_dict(),'tutupan':g.tutupan.value_counts().to_dict(),'akurasi_meter':a.describe().to_dict(),'akurasi_per_surveyor_m':a.groupby(g.surveyor).describe().to_dict('index'),'gps_di_atas':{str(k):int((a>k).sum()) for k in [10,20,50]},'wp_kandidat':len(wp),'tutupan_reservasi_uji':len(lc),'kelas_reservasi':lc.tutupan.value_counts().reindex(lc_labels,fill_value=0).to_dict(), 'kelas_wp_kandidat':wp.kesesuaian.value_counts().reindex(wp_labels,fill_value=0).to_dict(), 'surveyor_belum_terpetakan':int((g.surveyor=='Belum terpetakan').sum()), 'sumber_sha256':digest, 'confusion_matrix':'belum final: prediksi dan verifikasi independensi data latih belum tersedia'};(DATA/'ringkasan-tahap4.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf8')
    print('Grafik survei: 7; reservasi uji tutupan:',len(lc),'kandidat evaluasi WP:',len(wp))
if __name__=='__main__':main()
