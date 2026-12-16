'use strict';
const express = require('express');
const { createRateLimiter, requireAdminAuth } = require('../middleware/security.cjs');
const { ComputeService } = require('../services/computeService.cjs');

function createApiRouter(dataService, env) {
  const router = express.Router();
  const feedbackLimiter = createRateLimiter({ windowMs: 15 * 60 * 1000, maxRequests: 25 });
  const computeLimiter = createRateLimiter({ windowMs: 15 * 60 * 1000, maxRequests: 60 });
  const adminGuard = requireAdminAuth(env);
  const computeService = new ComputeService();

  const wrap = (fn) => (req, res, next) => Promise.resolve(fn(req, res, next)).catch(next);

  router.get('/health', wrap(async (req, res) => {
    res.json(await dataService.checkHealth());
  }));

  router.get('/statistics', wrap(async (req, res) => {
    res.json(await dataService.getStatistics());
  }));

  router.get('/layers', (req, res) => {
    res.json(dataService.getLayerCatalog());
  });

  router.get('/layers/boundary', wrap(async (req, res) => {
    res.json(await dataService.getBoundary());
  }));

  router.get('/layers/kelurahan', wrap(async (req, res) => {
    res.json(await dataService.getKelurahan());
  }));

  router.get('/layers/roads', wrap(async (req, res) => {
    res.json(await dataService.getRoads({ highway: req.query.highway || '', limit: req.query.limit }));
  }));

  router.get('/layers/intersections', wrap(async (req, res) => {
    res.json(await dataService.getIntersections({ minDegree: req.query.min_degree, limit: req.query.limit }));
  }));

  router.get('/layers/poi', wrap(async (req, res) => {
    res.json(await dataService.getPoi({
      kategori: req.query.kategori || '',
      kelurahan: req.query.kelurahan || '',
      limit: req.query.limit,
    }));
  }));

  router.get('/layers/population', wrap(async (req, res) => {
    res.json(await dataService.getPopulation());
  }));

  router.get('/layers/landcover', wrap(async (req, res) => {
    res.json(await dataService.getLandcover({ kelas: req.query.kelas || '' }));
  }));

  router.get('/layers/suitability', wrap(async (req, res) => {
    res.json(await dataService.getSuitability({
      method: req.query.method || 'ahp',
      kelurahan: req.query.kelurahan || '',
      kelas: req.query.kelas || '',
      sensitivitas: req.query.sensitivitas || '',
    }));
  }));

  router.get('/layers/sensitivity', wrap(async (req, res) => {
    res.json(await dataService.getSensitivityLayer({
      kelurahan: req.query.kelurahan || '',
      sensitivitas: req.query.sensitivitas || '',
    }));
  }));

  router.get('/layers/lisa', wrap(async (req, res) => {
    res.json(await dataService.getLisaLayer({
      mode: req.query.mode || 'fdr_bh',
      cluster: req.query.cluster || '',
      kelurahan: req.query.kelurahan || '',
    }));
  }));

  router.get('/layers/pca', wrap(async (req, res) => {
    res.json(await dataService.getPcaLayer({ kelurahan: req.query.kelurahan || '' }));
  }));

  router.get('/recommendations', wrap(async (req, res) => {
    res.json(await dataService.getRecommendations({
      kelurahan: req.query.kelurahan || '',
      status: req.query.status || '',
      q: req.query.q || '',
    }));
  }));

  router.get('/recommendations/:id', wrap(async (req, res) => {
    res.json(await dataService.getRecommendationById(req.params.id));
  }));

  router.get('/spatial/radius', wrap(async (req, res) => {
    res.json(await dataService.queryRadius({
      lat: req.query.lat,
      lon: req.query.lon,
      radius: req.query.radius,
    }));
  }));

  router.get('/analysis/weights', wrap(async (req, res) => {
    res.json(await dataService.getAnalysisWeights());
  }));

  router.get('/analysis/moran', wrap(async (req, res) => {
    res.json(await dataService.getAnalysisMoran());
  }));

  router.get('/analysis/pca', wrap(async (req, res) => {
    res.json(await dataService.getAnalysisPca());
  }));

  router.get('/analysis/evaluation', wrap(async (req, res) => {
    res.json(await dataService.getAnalysisEvaluation());
  }));

  router.get('/analysis/figures/:stage/:file', (req, res) => {
    const p = dataService.resolveFigurePath(req.params.stage, req.params.file);
    if (!p) return res.status(404).json({ ok: false, error: 'Grafik tidak ditemukan.' });
    res.setHeader('Cache-Control', 'public, max-age=300');
    return res.sendFile(p);
  });

  router.get('/feedback/summary', wrap(async (req, res) => {
    res.json(await dataService.getPublicFeedbackSummary());
  }));

  router.post('/feedback', feedbackLimiter, wrap(async (req, res) => {
    const result = await dataService.createFeedback(req.body);
    res.status(201).json(result);
  }));

  // Protected admin endpoints (disabled unless WEBGIS_ADMIN_TOKEN is configured in .env)
  router.get('/admin/feedback', adminGuard, wrap(async (req, res) => {
    res.json(await dataService.listAdminFeedback({ status: req.query.status || '' }));
  }));

  router.patch('/admin/feedback/:id', adminGuard, wrap(async (req, res) => {
    res.json(await dataService.updateAdminFeedbackStatus(req.params.id, req.body || {}));
  }));

  // Backend ML & GIS computation endpoints (read-only on baseline models/rasters)
  router.get('/compute/status', wrap(async (req, res) => {
    res.json(await computeService.getStatus());
  }));

  router.post('/compute/ml/predict', computeLimiter, wrap(async (req, res) => {
    res.json(await computeService.predictLandcover(req.body || {}));
  }));

  router.post('/compute/gis/wp-simulate', computeLimiter, wrap(async (req, res) => {
    res.json(await computeService.simulateWeightedProduct(req.body || {}));
  }));

  // Isolated retraining protected by admin auth (never overwrites baseline models)
  router.post('/compute/ml/retrain', adminGuard, computeLimiter, wrap(async (req, res) => {
    res.json(await computeService.retrainModels(req.body || {}));
  }));

  return router;
}

module.exports = { createApiRouter };
