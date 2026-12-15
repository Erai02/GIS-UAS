"""Backup & Restore-Test Snapshot Database Final Tahap 16 (mempertahankan seluruh backup sebelumnya)."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'database'))

from snapshot_tahap8 import run_backup  # noqa: E402


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Buat backup terverifikasi Final Tahap 16 (+ opsional restore-test)')
    ap.add_argument('--prefix', default='tahap16_final')
    ap.add_argument('--restore-test', action='store_true')
    args = ap.parse_args()
    try:
        run_backup(do_restore=args.restore_test, prefix=args.prefix)
    except Exception as exc:
        sys.exit(f'Backup Final Tahap 16 gagal: {type(exc).__name__}: {exc}')
