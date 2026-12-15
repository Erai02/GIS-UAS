'use strict';
const crypto = require('node:crypto');

function securityHeaders(req, res, next) {
  res.setHeader('X-Content-Type-Options', 'nosniff');
  res.setHeader('X-Frame-Options', 'SAMEORIGIN');
  res.setHeader('Referrer-Policy', 'strict-origin-when-cross-origin');
  res.setHeader('Permissions-Policy', 'geolocation=(self)');
  next();
}

function createRateLimiter({ windowMs = 15 * 60 * 1000, maxRequests = 30 } = {}) {
  const hits = new Map();
  return function rateLimit(req, res, next) {
    if (process.env.DISABLE_RATE_LIMIT === '1') return next();
    const key = req.ip || req.socket?.remoteAddress || 'unknown';
    const now = Date.now();
    const bucket = hits.get(key) || [];
    const recent = bucket.filter((ts) => now - ts < windowMs);
    if (recent.length >= maxRequests) {
      return res.status(429).json({
        ok: false,
        error: 'Terlalu banyak pengiriman masukan dalam waktu singkat. Coba lagi beberapa menit kemudian.',
      });
    }
    recent.push(now);
    hits.set(key, recent);
    next();
  };
}

function requireAdminAuth(env) {
  return function adminAuth(req, res, next) {
    const token = env.WEBGIS_ADMIN_TOKEN;
    if (!token || token.length < 16) {
      return res.status(503).json({
        ok: false,
        error: 'Endpoint moderasi admin dinonaktifkan (WEBGIS_ADMIN_TOKEN belum dikonfigurasi pada .env lokal).',
      });
    }
    const auth = String(req.headers.authorization || '');
    const supplied = auth.startsWith('Bearer ') ? auth.slice(7).trim() : '';
    const a = Buffer.from(supplied);
    const b = Buffer.from(token);
    if (a.length !== b.length || !crypto.timingSafeEqual(a, b)) {
      return res.status(401).json({ ok: false, error: 'Autentikasi admin tidak valid.' });
    }
    next();
  };
}

function errorHandler(err, req, res, next) {
  if (res.headersSent) return next(err);
  const status = Number(err.statusCode || err.status || 500);
  if (status >= 400 && status < 500) {
    return res.status(status).json({ ok: false, error: err.message || 'Permintaan tidak valid.' });
  }
  // Never expose internal DB errors, credentials, or stack traces to client
  console.error('[WebGIS Error]', err.message);
  return res.status(500).json({ ok: false, error: 'Terjadi kesalahan internal server saat memproses permintaan.' });
}

module.exports = { securityHeaders, createRateLimiter, requireAdminAuth, errorHandler };
