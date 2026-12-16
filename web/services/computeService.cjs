'use strict';
const { execFile } = require('node:child_process');
const { existsSync } = require('node:fs');
const { join, resolve } = require('node:path');

const REPO_ROOT = resolve(__dirname, '..', '..');
const COMPUTE_SCRIPT = join(REPO_ROOT, 'analysis', 'backend', 'compute_cli.py');

function resolvePythonBin() {
  if (process.env.PYTHON_BIN && existsSync(process.env.PYTHON_BIN)) {
    return process.env.PYTHON_BIN;
  }
  const winVenv = join(REPO_ROOT, '.venv', 'Scripts', 'python.exe');
  if (existsSync(winVenv)) return winVenv;
  const nixVenv = join(REPO_ROOT, '.venv', 'bin', 'python');
  if (existsSync(nixVenv)) return nixVenv;
  return process.platform === 'win32' ? 'python' : 'python3';
}

function runCompute(action, payload = {}, timeoutMs = 60000) {
  return new Promise((resolvePromise, rejectPromise) => {
    const py = resolvePythonBin();
    const child = execFile(
      py,
      [COMPUTE_SCRIPT, action],
      {
        cwd: REPO_ROOT,
        timeout: timeoutMs,
        maxBuffer: 4 * 1024 * 1024,
        env: { ...process.env, WEBGIS_DATA_ROOT: process.env.WEBGIS_DATA_ROOT || REPO_ROOT },
      },
      (err, stdout, stderr) => {
        const text = (stdout || '').trim();
        let parsed = null;
        if (text) {
          try {
            parsed = JSON.parse(text.split(/\r?\n/).pop());
          } catch (_) {
            try { parsed = JSON.parse(text); } catch (__) { parsed = null; }
          }
        }
        if (parsed && parsed.ok === false) {
          const e = new Error(parsed.error || 'Komputasi backend gagal.');
          e.statusCode = parsed.statusCode || 400;
          return rejectPromise(e);
        }
        if (err) {
          const e = new Error(`Backend Python gagal (${action}): ${(stderr || err.message || '').slice(0, 260)}`);
          e.statusCode = 500;
          return rejectPromise(e);
        }
        if (!parsed) {
          const e = new Error(`Keluaran JSON backend tidak valid pada aksi ${action}.`);
          e.statusCode = 500;
          return rejectPromise(e);
        }
        return resolvePromise(parsed);
      },
    );
    child.stdin.write(JSON.stringify(payload || {}));
    child.stdin.end();
  });
}

class ComputeService {
  getStatus() {
    return runCompute('status', {}, 20000);
  }

  predictLandcover(payload) {
    return runCompute('ml-predict', payload, 30000);
  }

  retrainModels(payload) {
    return runCompute('ml-retrain', payload, 180000);
  }

  simulateWeightedProduct(payload) {
    return runCompute('gis-wp-simulate', payload, 30000);
  }
}

module.exports = { ComputeService, resolvePythonBin };
