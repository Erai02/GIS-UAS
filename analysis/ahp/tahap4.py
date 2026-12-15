"""Tahap 4: kandidat AHP dari ekspor Google Forms, tanpa menyalin identitas."""
import csv
import hashlib
import io
import json
import os
import platform
import subprocess
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'data/raw/ahp/jawaban-ahp.csv'
OUT = ROOT / 'data/processed/ahp'
LABELS = ['jarak pusat aktivitas', 'kepadatan penduduk', 'aksesibilitas jalan',
          'kesesuaian tutupan lahan', 'jarak persimpangan jalan']
CODES = [f'C{i}' for i in range(1, 6)]
PAIRS = list(combinations(range(5), 2))
META = ['cap waktu', 'apakah anda bersedia menjadi narasumber penelitian ini?', 'nama',
        'pekerjaan atau profesi', 'lama pengalaman dalam bidang terkait',
        'seberapa mengenal anda dengan kecamatan klojen?']
RI = 1.12
LIMIT = 0.1


def norm(text):
    return ' '.join(text.casefold().split())


def score(text, i, j):
    options = {'keduanya sama penting (1)': 1.}
    for k in (i, j):
        for description, v in [('jauh lebih penting (5)', 5), ('sedikit lebih penting (3)', 3)]:
            options[f'{LABELS[k]} {description}'] = v if k == i else 1/v
    value = options.get(norm(text))
    if value is None:
        raise ValueError(f'Jawaban kosong/tidak dikenal untuk {CODES[i]}:{CODES[j]}')
    return value


def measure(a):
    if (a.shape != (5, 5) or not np.all(a > 0) or not np.isfinite(a).all()
            or not np.allclose(a*a.T, 1) or not np.allclose(a.diagonal(), 1)):
        raise ValueError('Matriks bukan matriks AHP resiprokal 5x5')
    vals, vecs = np.linalg.eig(a)
    k = vals.real.argmax()
    eigenvalue = float(vals[k].real)
    vector = vecs[:, k].real
    w = vector / vector.sum()
    if not np.all(w > 0) or not np.allclose(a @ w, eigenvalue*w):
        raise ArithmeticError('Eigenpair utama tidak valid')
    ci = (eigenvalue-5)/4
    cr = ci/RI
    return dict(matrix=a.tolist(), weights=w.tolist(), lambda_max=eigenvalue, ci=ci,
                cr=cr, passes=cr < LIMIT)


def analyze(blob):
    try:
        text = blob.decode('utf-8-sig')
        enc = 'utf-8-sig' if blob.startswith(b'\xef\xbb\xbf') else 'utf-8'
    except UnicodeDecodeError:
        text = blob.decode('cp1252')
        enc = 'cp1252'
    dialect = csv.Sniffer().sniff(text.splitlines()[0], delimiters=',;\t')
    rows = csv.reader(io.StringIO(text, newline=''), dialect, strict=True)
    header = [norm(h) for h in next(rows, [])]
    questions = [f'mana yang lebih penting antara {LABELS[i]} dan {LABELS[j]}?' for i, j in PAIRS]
    if sorted(header) != sorted(META + questions):
        raise ValueError('Header ekspor tidak sesuai kamus instrumen')
    identities, stamps, full, patterns = set(), set(), set(), set()
    models, matrices = {}, []
    total = 0
    for total, row in enumerate(rows, 1):
        if len(row) != len(header):
            raise ValueError(f'Lebar baris data {total} salah')
        fields = dict(zip(header, row))
        if norm(fields[META[1]]) != 'ya':
            raise ValueError(f'Persetujuan tidak eksplisit pada baris data {total}; proses dihentikan')
        identity = norm(fields['nama'])
        try:
            stamp = datetime.strptime(fields['cap waktu'].strip(), '%d/%m/%Y %H:%M:%S')
        except ValueError:
            raise ValueError(f'Cap waktu tidak valid pada baris data {total}') from None
        record = tuple(map(norm, row))
        if record in full or not identity or identity in identities or stamp in stamps:
            raise ValueError(f'Duplikasi atau identitas kosong pada baris data {total}; tinjau privat')
        identities.add(identity)
        stamps.add(stamp)
        full.add(record)
        a = np.eye(5)
        for q, (i, j) in zip(questions, PAIRS):
            a[i, j] = score(fields[q], i, j)
            a[j, i] = 1/a[i, j]
        patterns.add(tuple(a[np.triu_indices(5, 1)]))
        matrices.append(a)
        models[f'N{total}'] = measure(a)
    if total != 4:
        raise ValueError('Ekspor bukan kohor empat respons yang diminta')
    models['group'] = measure(np.exp(np.mean(np.log(matrices), axis=0)))
    return dict(status='candidate_only' if models['group']['passes'] else 'rejected_cr', encoding=enc, delimiter=dialect.delimiter, criteria=dict(zip(CODES, LABELS)), ri=RI,
                strict_cr_limit=LIMIT, audit=dict(rows=total, consent_yes=total,
                unique_normalized_names=len(identities), unique_valid_timestamps=len(stamps),
                unique_rows=len(full), unique_answer_patterns=len(patterns), answered_pairs=10*total),
                models=models)


def private_run():
    dest = OUT / ('run-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    dest.mkdir(mode=0o700, parents=True, exist_ok=False)
    if os.name == 'nt':
        # Remove inherited permissions on this new, empty directory before writing data.
        ps = ("$ErrorActionPreference='Stop'; $p=$env:AHP_RUN; $a=Get-Acl -LiteralPath $p; "
              "$a.SetAccessRuleProtection($true,$false); "
              "$u=[Security.Principal.WindowsIdentity]::GetCurrent().User; "
              "$r=[Security.AccessControl.FileSystemAccessRule]::new($u,'FullControl',"
              "'ContainerInherit,ObjectInherit','None','Allow'); $a.SetAccessRule($r); "
              "Set-Acl -LiteralPath $p -AclObject $a")
        subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', ps],
                       env={**os.environ, 'AHP_RUN': str(dest)}, check=True)
    return dest


def plots(models, dest):
    group = models['group']
    fig, ax = plt.subplots(figsize=(8, 4.5), layout='constrained')
    labels = [f'{c}  {label.capitalize()}' for c, label in zip(CODES, LABELS)]
    bars = ax.barh(labels, group['weights'], color='#216e70')
    ax.invert_yaxis()
    ax.bar_label(bars, fmt='%.4f', padding=4)
    ax.set(xlim=(0, max(group['weights'])*1.22), xlabel='Bobot prioritas (jumlah = 1)',
           title='Prioritas kelompok · kandidat, bukan bobot final')
    fig.savefig(dest/'bobot-kandidat.png', dpi=160)
    plt.close(fig)
    fig, ax = plt.subplots(figsize=(7, 4.5), layout='constrained')
    bars = ax.bar(['N1','N2','N3','N4','Kelompok'], [m['cr'] for m in models.values()],
                  color=['#216e70' if m['passes'] else '#ab512d' for m in models.values()])
    ax.bar_label(bars, fmt='%.4f', padding=3)
    ax.axhline(LIMIT, ls='--', color='#292929', label='Lolos bila CR < 0,10')
    ax.margins(y=.13)
    ax.set(ylabel='Consistency ratio (CR)', title='Konsistensi individu dan kelompok')
    ax.legend()
    fig.savefig(dest/'konsistensi.png', dpi=160)
    plt.close(fig)


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def tables(report, dest):
    def save(name, header, rows):
        with (dest/name).open('x', encoding='utf-8-sig', newline='') as f:
            w=csv.writer(f); w.writerow(header); w.writerows(rows)
    for name,m in report['models'].items():
        save(f'matriks-{name}.csv',['kriteria',*CODES],([c,*row] for c,row in zip(CODES,m['matrix'])))
    save('hasil-konsistensi.csv',['matriks','lambda_max','CI','RI','CR','lolos'],
         ([k,m['lambda_max'],m['ci'],RI,m['cr'],m['passes']] for k,m in report['models'].items()))
    m=report['models']['group']
    if m['passes']:
        save('bobot-ahp-kandidat.csv',['kode','kriteria','bobot','peringkat','status'],
             ([c,l,w,1+sum(v>w for v in m['weights']),'kandidat'] for c,l,w in zip(CODES,LABELS,m['weights'])))


def main():
    files=list(SOURCE.parent.glob('*.csv'))
    if len(files)!=1:
        raise ValueError('Harus ada tepat satu ekspor CSV AHP dalam data/raw/ahp')
    source=files[0]
    blob = source.read_bytes()
    report = analyze(blob)
    dest = private_run()
    report['provenance'] = dict(source=source.relative_to(ROOT).as_posix(), bytes=len(blob),
        sha256=sha(blob), script_sha256=sha(Path(__file__).read_bytes()), python=platform.python_version(),
        numpy=np.__version__, matplotlib=matplotlib.__version__, ids='source row order, excluding header',
        aggregation='equal-weight elementwise geometric mean of four judgment matrices')
    (dest/'hasil.json').write_text(json.dumps(report, indent=2, allow_nan=False)+'\n', encoding='utf-8')
    tables(report, dest)
    plots(report['models'], dest)
    manifest = ''.join(f'{sha(p.read_bytes())}  {p.name}\n' for p in sorted(dest.iterdir()))
    (dest/'SHA256SUMS').write_text(manifest, encoding='utf-8', newline='\n')
    if sha(source.read_bytes()) != sha(blob):
        raise RuntimeError('Ekspor berubah selama proses; run tidak valid')
    print(dest.relative_to(ROOT).as_posix(), '|', report['status'], '|',
          ' '.join(f'{k}={m["cr"]:.6f}' for k, m in report['models'].items()))


if __name__ == '__main__':
    main()
