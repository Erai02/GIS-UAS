'use strict';

(function () {
  const KLOJEN_CENTER = [-7.9755, 112.6275];
  const KLOJEN_ZOOM = 14;
  const KLOJEN_BOUNDS = [[-7.9975, 112.6075], [-7.9495, 112.6445]];
  const DISCLAIMER = 'Rekomendasi model spasial, bukan penetapan resmi lokasi berhenti atau jaminan keselamatan lalu lintas.';

  const state = {
    stats: null,
    kelurahanList: [],
    recommendations: [],
    map: null,
    klojenBounds: null,
    fbMap: null,
    fbMarker: null,
    layers: {},
    layerLoaded: {},
    activeLayers: new Set(['boundary', 'kelurahan', 'suitability', 'recommendations']),
    filter: {
      method: 'ahp',
      kelurahan: '',
      kelas: '',
      sensitivitas: '',
      lisaMode: 'fdr_bh',
      lisaCluster: '',
      poiKat: '',
      candStatus: '',
    },
    radiusMode: false,
    radiusPoint: null,
    radiusCircle: null,
    radiusMarker: null,
    analysisLoaded: false,
    basemapErrorShown: false,
  };

  function fitToKlojen() {
    if (!state.map) return;
    state.map.invalidateSize(true);
    const sz = state.map.getSize();
    if (sz.x < 50 || sz.y < 50) return;
    const bounds = state.klojenBounds || L.latLngBounds(KLOJEN_BOUNDS);
    state.map.fitBounds(bounds, { padding: [18, 18], maxZoom: 15, animate: false });
  }

  function esc(val) {
    return String(val ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function formatStatusLabel(code) {
    const raw = String(code ?? '').trim();
    const map = {
      kandidat_awal_menunggu_penilaian_narasumber_tahap12: 'Kandidat awal — Menunggu validasi narasumber',
      tervalidasi_layak_narasumber: 'Tervalidasi layak oleh narasumber',
      layak_dengan_catatan_narasumber: 'Layak dengan catatan narasumber',
      perlu_peninjauan_ulang_lapangan: 'Perlu peninjauan ulang lapangan',
      menunggu_tinjauan: 'Menunggu tinjauan',
      ditinjau: 'Sedang ditinjau',
      diterima: 'Diterima',
      ditolak: 'Ditolak',
    };
    if (map[raw]) return map[raw];
    const mTemp = raw.match(/^sementara_menunggu_konfirmasi_foto_manusia_(\d+)_dari_(\d+)$/);
    if (mTemp) return `Evaluasi sementara — Menunggu konfirmasi foto manusia (${mTemp[1]}/${mTemp[2]} disahkan)`;
    const mOk = raw.match(/^terverifikasi_manusia_(\d+)_dari_(\d+)$/);
    if (mOk) return `Terverifikasi manusia (${mOk[1]}/${mOk[2]} disahkan)`;
    return raw.replace(/_/g, ' ');
  }

  function showToast(msg, isError = false) {
    const el = document.getElementById('global-toast');
    el.textContent = msg;
    el.className = isError ? 'toast error' : 'toast';
    clearTimeout(showToast._t);
    showToast._t = setTimeout(() => el.classList.add('hidden'), 3800);
  }

  async function apiGet(url) {
    const resp = await fetch(url);
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) throw new Error(data.error || `Gagal memuat ${url} (HTTP ${resp.status})`);
    return data;
  }

  // ---- Navigation ----
  function switchView(viewId) {
    document.querySelectorAll('.view').forEach((v) => v.classList.remove('active'));
    document.querySelectorAll('.nav-btn').forEach((b) => b.classList.toggle('active', b.dataset.view === viewId));
    const target = document.getElementById(`view-${viewId}`);
    if (target) target.classList.add('active');
    document.getElementById('main-nav').classList.remove('open');

    if (viewId === 'peta') {
      const firstInit = !state.map;
      initMainMap();
      setTimeout(() => {
        if (!state.map) return;
        state.map.invalidateSize(true);
        if (firstInit) fitToKlojen();
      }, 150);
    } else if (viewId === 'analisis' && !state.analysisLoaded) {
      loadAnalysisDashboard();
    } else if (viewId === 'masukan') {
      initFeedbackMap();
      loadFeedbackSummary();
      setTimeout(() => {
        if (!state.fbMap) return;
        state.fbMap.invalidateSize(true);
        state.fbMap.fitBounds(L.latLngBounds(KLOJEN_BOUNDS), { padding: [12, 12], maxZoom: 15, animate: false });
      }, 150);
    }
  }

  document.querySelectorAll('.nav-btn').forEach((btn) => {
    btn.addEventListener('click', () => switchView(btn.dataset.view));
  });
  document.querySelectorAll('[data-goto]').forEach((btn) => {
    btn.addEventListener('click', () => switchView(btn.dataset.goto));
  });
  document.getElementById('nav-toggle').addEventListener('click', () => {
    const nav = document.getElementById('main-nav');
    const open = nav.classList.toggle('open');
    document.getElementById('nav-toggle').setAttribute('aria-expanded', String(open));
  });

  // ---- Home Statistics ----
  async function loadHomeStats() {
    try {
      const s = await apiGet('/api/statistics');
      state.stats = s;
      document.getElementById('home-crs-badge').textContent = `${s.crs_analisis} → ${s.crs_tampilan} · Grid ${s.resolusi_grid_m} m`;
      document.getElementById('home-disclaimer').textContent = s.disclaimer;

      const cards = [
        { label: 'Kelurahan', value: s.jumlah_kelurahan, sub: s.wilayah },
        { label: 'Pengiriman Survei', value: `${s.jumlah_pengiriman_survei}`, sub: `${s.jumlah_survei_disahkan_manusia}/101 disahkan manusia` },
        { label: 'Luas Rasterisasi', value: `${s.luas_rasterisasi_ha} ha`, sub: '87.421 piksel valid (10 m)' },
        { label: 'Luas Kelas Tinggi', value: `${s.luas_kelas_tinggi_ha} ha`, sub: `${s.persentase_kelas_tinggi}% wilayah (WP-AHP)` },
        { label: 'Kandidat Rekomendasi', value: s.jumlah_kandidat_rekomendasi, sub: 'KND_01 – KND_15 (menunggu Tahap 12)' },
        { label: 'Stabilitas Sensitivitas', value: `${s.stabilitas_sensitivitas_pct ?? '—'}%`, sub: `Zona Tinggi stabil: ${s.zona_tinggi_stabil_ha ?? '—'} ha` },
        { label: "Global Moran's I", value: s.global_moran_i ?? '—', sub: `p_perm = ${s.global_moran_p_perm ?? '—'} (Queen)` },
        { label: 'LISA Signifikan (FDR)', value: `${s.lisa_fdr_signifikan_pct ?? '—'}%`, sub: `PCA PC1+PC2: ${s.pca_pc1_pc2_cum_pct ?? '—'}%` },
      ];
      document.getElementById('kpi-grid').innerHTML = cards
        .map((c) => `
          <div class="kpi-card">
            <div class="kpi-label">${esc(c.label)}</div>
            <div class="kpi-value">${esc(c.value)}</div>
            <div class="kpi-sub">${esc(c.sub)}</div>
          </div>
        `).join('');

      document.getElementById('home-status-box').innerHTML = `
        <p><strong>Pengiriman survei asli:</strong> ${esc(s.jumlah_pengiriman_survei)} titik (seluruhnya berada di Kecamatan Klojen, 101 foto cocok).</p>
        <p><strong>Status pengesahan manusia:</strong> <span class="pill pill-warn">${esc(s.jumlah_survei_disahkan_manusia)} / ${esc(s.jumlah_pengiriman_survei)} disahkan</span></p>
        <p><strong>Kandidat evaluasi sementara:</strong> ${esc(s.kandidat_evaluasi_wp)} kandidat evaluasi WP · ${esc(s.kandidat_evaluasi_citra)} kandidat evaluasi klasifikasi citra (Tier 2).</p>
        <p><strong>Masukan masyarakat tersimpan:</strong> ${esc(s.total_masukan_masyarakat)} catatan publik.</p>
        <p class="hint">${esc(s.status_verifikasi_survei)}</p>
      `;
    } catch (err) {
      showToast(err.message, true);
    }
  }

  // ---- Color Styles (Consistent with QGIS) ----
  function wpColor(kelas) {
    if (kelas === 'Tinggi') return '#1a9850';
    if (kelas === 'Sedang') return '#f59e0b';
    return '#d73027';
  }
  function lisaColor(name) {
    if (name === 'High-High') return '#dc2626';
    if (name === 'Low-Low') return '#2563eb';
    if (name === 'High-Low') return '#f472b6';
    if (name === 'Low-High') return '#93c5fd';
    return '#cbd5e1';
  }
  function pcaColor(cid) {
    if (cid === 3) return '#0f766e';
    if (cid === 2) return '#0ea5e9';
    return '#f97316';
  }
  function landcoverColor(code) {
    if (code === 1) return '#ef4444';
    if (code === 2) return '#22c55e';
    return '#eab308';
  }
  function sensColor(freq) {
    const f = Number(freq);
    if (!Number.isFinite(f) || f <= 0) return '#0f766e';
    if (f <= 2) return '#facc15';
    if (f <= 4) return '#f97316';
    return '#b91c1c';
  }
  function popColor(d) {
    if (d >= 15000) return '#7f1d1d';
    if (d >= 12500) return '#b91c1c';
    if (d >= 10000) return '#ef4444';
    if (d >= 8000) return '#fb923c';
    return '#fde68a';
  }

  // ---- Layer Definitions ----
  const LAYER_DEFS = [
    { id: 'boundary', name: 'Batas Kecamatan Klojen', defaultOn: true },
    { id: 'kelurahan', name: 'Batas Kelurahan (11)', defaultOn: true },
    { id: 'suitability', name: 'Zona Kesesuaian WP', defaultOn: true },
    { id: 'recommendations', name: '15 Kandidat Rekomendasi', defaultOn: true },
    { id: 'sensitivity', name: 'Status Sensitivitas WP', defaultOn: false },
    { id: 'lisa', name: 'Klaster LISA (FDR/Raw)', defaultOn: false },
    { id: 'pca', name: 'Klaster PCA 11 Kelurahan', defaultOn: false },
    { id: 'population', name: 'Kepadatan Penduduk', defaultOn: false },
    { id: 'landcover', name: 'Tutupan Lahan (SVM C4)', defaultOn: false },
    { id: 'roads', name: 'Jaringan Jalan Bermotor', defaultOn: false },
    { id: 'intersections', name: 'Persimpangan Jalan (≥3)', defaultOn: false },
    { id: 'poi', name: 'Pusat Aktivitas (POI)', defaultOn: false },
  ];

  function buildLayerControls() {
    const host = document.getElementById('layer-controls');
    host.innerHTML = LAYER_DEFS.map((l) => `
      <div class="layer-item">
        <label>
          <input type="checkbox" data-layer-id="${l.id}" ${state.activeLayers.has(l.id) ? 'checked' : ''}>
          <span>${esc(l.name)}</span>
        </label>
        <span class="layer-count" id="lcnt-${l.id}">—</span>
      </div>
    `).join('');

    host.querySelectorAll('input[type="checkbox"]').forEach((cb) => {
      cb.addEventListener('change', async () => {
        const id = cb.dataset.layerId;
        if (cb.checked) {
          state.activeLayers.add(id);
          await loadLayer(id);
        } else {
          state.activeLayers.delete(id);
          if (state.layers[id] && state.map.hasLayer(state.layers[id])) {
            state.map.removeLayer(state.layers[id]);
          }
        }
        renderLegend();
      });
    });
  }

  function popupHtml(title, rows, includeDisclaimer = false) {
    const tr = rows
      .filter(([, v]) => v !== null && v !== undefined && v !== '')
      .map(([k, v]) => `<tr><td><strong>${esc(k)}</strong></td><td>${esc(v)}</td></tr>`)
      .join('');
    return `
      <div class="popup-card">
        <h4>${esc(title)}</h4>
        <table class="popup-table">${tr}</table>
        ${includeDisclaimer ? `<div class="popup-disclaimer">${esc(DISCLAIMER)}</div>` : ''}
      </div>
    `;
  }

  function setMapLoading(on) {
    document.getElementById('map-loading').classList.toggle('hidden', !on);
  }

  async function loadLayer(id) {
    if (!state.map) return;
    setMapLoading(true);
    try {
      const f = state.filter;
      let url = '';
      if (id === 'boundary') url = '/api/layers/boundary';
      else if (id === 'kelurahan') url = '/api/layers/kelurahan';
      else if (id === 'suitability') {
        const q = new URLSearchParams({ method: f.method, kelurahan: f.kelurahan, kelas: f.kelas, sensitivitas: f.sensitivitas });
        url = `/api/layers/suitability?${q}`;
      } else if (id === 'sensitivity') {
        const q = new URLSearchParams({ kelurahan: f.kelurahan, sensitivitas: f.sensitivitas });
        url = `/api/layers/sensitivity?${q}`;
      } else if (id === 'lisa') {
        const q = new URLSearchParams({ mode: f.lisaMode, cluster: f.lisaCluster, kelurahan: f.kelurahan });
        url = `/api/layers/lisa?${q}`;
      } else if (id === 'pca') {
        const q = new URLSearchParams({ kelurahan: f.kelurahan });
        url = `/api/layers/pca?${q}`;
      } else if (id === 'recommendations') {
        const q = new URLSearchParams({ kelurahan: f.kelurahan, status: f.candStatus });
        url = `/api/recommendations?${q}`;
      } else if (id === 'population') url = '/api/layers/population';
      else if (id === 'landcover') url = '/api/layers/landcover';
      else if (id === 'roads') url = '/api/layers/roads?limit=1500';
      else if (id === 'intersections') url = '/api/layers/intersections?min_degree=3&limit=900';
      else if (id === 'poi') {
        const q = new URLSearchParams({ kategori: f.poiKat, kelurahan: f.kelurahan, limit: '700' });
        url = `/api/layers/poi?${q}`;
      }

      const gj = await apiGet(url);
      if (state.layers[id] && state.map.hasLayer(state.layers[id])) {
        state.map.removeLayer(state.layers[id]);
      }

      // Populate POI category dropdown dynamically
      if (id === 'poi' && gj.categories) {
        const sel = document.getElementById('f-poi-kat');
        if (sel.options.length <= 1) {
          gj.categories.forEach((c) => {
            const opt = document.createElement('option');
            opt.value = c.kategori;
            opt.textContent = `${c.kategori} (${c.jumlah})`;
            sel.appendChild(opt);
          });
        }
      }

      const layer = L.geoJSON(gj, {
        style: (feat) => {
          const p = feat.properties || {};
          if (id === 'boundary') return { color: '#eab308', weight: 3, fill: false, dashArray: '6 4' };
          if (id === 'kelurahan') return { color: '#1e293b', weight: 1.4, fillOpacity: 0.03 };
          if (id === 'suitability') return { color: '#334155', weight: 0.6, fillColor: wpColor(p.nama_kelas), fillOpacity: 0.58 };
          if (id === 'sensitivity') {
            return { color: '#334155', weight: 0.45, fillColor: sensColor(p.frekuensi_ubah), fillOpacity: 0.66 };
          }
          if (id === 'lisa') return { color: '#475569', weight: 0.4, fillColor: lisaColor(p.nama_klaster), fillOpacity: 0.66 };
          if (id === 'pca') return { color: '#0f172a', weight: 1.3, fillColor: pcaColor(p.cluster_pc1_id), fillOpacity: 0.52 };
          if (id === 'population') return { color: '#1e293b', weight: 1.1, fillColor: popColor(p.kepadatan_jiwa_per_km2), fillOpacity: 0.55 };
          if (id === 'landcover') return { color: 'transparent', weight: 0, fillColor: landcoverColor(p.kode_kelas), fillOpacity: 0.55 };
          if (id === 'roads') return { color: '#475569', weight: 1.3, opacity: 0.78 };
          return { color: '#2563eb', weight: 1.5 };
        },
        pointToLayer: (feat, latlng) => {
          const p = feat.properties || {};
          if (id === 'recommendations') {
            return L.circleMarker(latlng, {
              radius: 8,
              fillColor: '#2563eb',
              color: '#ffffff',
              weight: 2.2,
              fillOpacity: 0.95,
            }).bindTooltip(esc(p.kode_lokasi), { direction: 'top', offset: [0, -8] });
          }
          if (id === 'poi') {
            return L.circleMarker(latlng, { radius: 4, fillColor: '#7c3aed', color: '#fff', weight: 1, fillOpacity: 0.85 });
          }
          return L.circleMarker(latlng, { radius: 3.5, fillColor: '#ea580c', color: '#fff', weight: 0.8, fillOpacity: 0.8 });
        },
        onEachFeature: (feat, lyr) => {
          const p = feat.properties || {};
          if (id === 'recommendations') {
            lyr.bindPopup(popupHtml(`${p.kode_lokasi} — ${p.kelurahan}`, [
              ['Peringkat', `#${p.rank_kandidat}`],
              ['Kelas WP-AHP', p.wp_ahp_class],
              ['Skor C1–C5', `${p.c1_skor}, ${p.c2_skor}, ${p.c3_skor}, ${p.c4_skor}, ${p.c5_skor}`],
              ['Nilai S / V', `${p.wp_ahp_s} / ${Number(p.wp_ahp_v).toExponential(4)}`],
              ['POI Terdekat', p.poi_terdekat],
              ['Jalan Terdekat', p.jalan_terdekat],
              ['Sensitivitas', p.status_sensitivitas],
              ['Status Validasi', formatStatusLabel(p.status_validasi)],
              ['Koordinat', `${p.lat}, ${p.lon}`],
            ], true));
          } else if (id === 'suitability') {
            lyr.bindPopup(popupHtml(`Zona ${p.nama_kelas} — ${p.kelurahan}`, [
              ['Metode Bobot', p.metode_bobot],
              ['Luas Zona', `${p.luas_ha} ha`],
              ['Status Sensitivitas', p.status_sensitivitas],
              ['Rata-rata S (Kelurahan)', p.mean_wp_ahp_s ? Number(p.mean_wp_ahp_s).toFixed(4) : 'Tidak disimpan pada poligon'],
              ['Rata-rata V (Kelurahan)', p.mean_wp_ahp_v ? Number(p.mean_wp_ahp_v).toExponential(4) : 'Tidak disimpan pada poligon'],
            ], true));
          } else if (id === 'sensitivity') {
            lyr.bindPopup(popupHtml(`Sensitivitas: ${p.status_stabilitas} (${p.frekuensi_ubah}/10)`, [
              ['Kelurahan', p.kelurahan],
              ['Frekuensi Berubah', `${p.frekuensi_ubah} dari 10 skenario OAT ±20%`],
              ['Kategori', p.kategori_frekuensi],
              ['Luas Poligon', `${p.luas_ha} ha`],
              ['Sumber Raster', 'wp-sensitivity-change-frequency.tif'],
            ], true));
          } else if (id === 'lisa') {
            lyr.bindPopup(popupHtml(`LISA: ${p.nama_klaster}`, [
              ['Mode Koreksi', p.mode_koreksi === 'fdr_bh' ? 'FDR Benjamini–Hochberg (q < 0,05)' : 'Raw p-value lokal (< 0,05)'],
              ['Kelurahan', p.kelurahan],
              ['Luas Poligon', `${p.luas_ha} ha`],
            ]));
          } else if (id === 'pca') {
            lyr.bindPopup(popupHtml(`Klaster PCA — ${p.kelurahan}`, [
              ['Klaster PC1', p.cluster_pc1_label],
              ['Skor PC1 / PC2', `${p.pc1_score} / ${p.pc2_score}`],
              ['Kepadatan', `${p.kepadatan_jiwa_per_km2} jiwa/km²`],
              ['Area Terbangun', `${p.pct_terbangun}%`],
              ['Hotspot LISA (HH)', `${p.pct_fdr_hh}%`],
              ['Kelas WP Tinggi', `${p.pct_wp_tinggi}%`],
            ]));
          } else if (id === 'kelurahan') {
            lyr.bindPopup(popupHtml(`Kelurahan ${p.kelurahan}`, [
              ['Kode', p.kode_kel],
              ['Luas', `${p.luas_ha} ha`],
              ['Kepadatan', p.kepadatan_jiwa_per_km2 ? `${p.kepadatan_jiwa_per_km2} jiwa/km²` : '—'],
              ['Kelas WP Tinggi', p.pct_kelas_tinggi !== null ? `${p.pct_kelas_tinggi}%` : '—'],
            ]));
          } else if (id === 'population') {
            lyr.bindPopup(popupHtml(`Kepadatan — ${p.kelurahan}`, [
              ['Penduduk', `${p.penduduk_jiwa} jiwa`],
              ['Kepadatan', `${p.kepadatan_jiwa_per_km2} jiwa/km²`],
              ['Tahun/Semester', `${p.tahun} / S${p.semester}`],
            ]));
          } else if (id === 'landcover') {
            lyr.bindPopup(popupHtml(`Tutupan Lahan: ${p.kelas}`, [
              ['Model', p.versi_model],
              ['Status', p.status_model],
              ['Luas Poligon', `${p.luas_ha} ha`],
            ]));
          } else if (id === 'poi') {
            lyr.bindPopup(popupHtml(p.nama, [
              ['Kategori', p.kategori],
              ['Kelurahan', p.kelurahan],
              ['Tag OSM', `${p.tag_k}=${p.tag_v}`],
            ]));
          } else if (id === 'roads') {
            lyr.bindPopup(popupHtml(p.nama, [
              ['Tipe Highway', p.highway],
              ['Panjang', `${p.panjang_m} m`],
              ['Satu Arah', p.oneway || 'Tidak tercatat'],
            ]));
          } else if (id === 'intersections') {
            lyr.bindPopup(popupHtml(`Persimpangan OSM #${p.osm_node_id}`, [
              ['Derajat Simpang', p.derajat],
              ['Jumlah Ruas', p.jumlah_way],
            ]));
          }
        },
      });

      state.layers[id] = layer;
      state.layerLoaded[id] = gj.count ?? (gj.features ? gj.features.length : 0);
      if (state.activeLayers.has(id)) {
        layer.addTo(state.map);
      }
      // Keep candidate point markers on top of polygon layers so popups stay clickable
      if (state.layers.recommendations && state.map.hasLayer(state.layers.recommendations)) {
        state.layers.recommendations.bringToFront();
      }
      const badge = document.getElementById(`lcnt-${id}`);
      if (badge) badge.textContent = String(state.layerLoaded[id]);

      if (id === 'kelurahan' && !state.kelurahanList.length) {
        state.kelurahanList = (gj.features || []).map((ft) => ft.properties.kelurahan).sort();
        populateKelurahanDropdowns();
      }
      return gj;
    } catch (err) {
      showToast(err.message, true);
      return null;
    } finally {
      setMapLoading(false);
    }
  }

  function populateKelurahanDropdowns() {
    ['f-kelurahan', 'rec-kel-filter'].forEach((elId) => {
      const sel = document.getElementById(elId);
      if (!sel || sel.options.length > 1) return;
      state.kelurahanList.forEach((k) => {
        const opt = document.createElement('option');
        opt.value = k;
        opt.textContent = k;
        sel.appendChild(opt);
      });
    });
  }

  function renderLegend() {
    const rows = [];
    if (state.activeLayers.has('suitability')) {
      rows.push(`<div class="legend-row"><strong>Kesesuaian (${esc(state.filter.method.toUpperCase())})</strong></div>`);
      rows.push('<div class="legend-row"><span class="swatch" style="background:#1a9850"></span>Tinggi</div>');
      rows.push('<div class="legend-row"><span class="swatch" style="background:#f59e0b"></span>Sedang</div>');
      rows.push('<div class="legend-row"><span class="swatch" style="background:#d73027"></span>Rendah</div>');
    }
    if (state.activeLayers.has('recommendations')) {
      rows.push('<div class="legend-row"><span class="swatch swatch-circle" style="background:#2563eb"></span>15 Kandidat Rekomendasi</div>');
    }
    if (state.activeLayers.has('lisa')) {
      rows.push('<div class="legend-row"><strong>Klaster LISA</strong></div>');
      rows.push('<div class="legend-row"><span class="swatch" style="background:#dc2626"></span>High-High (Hotspot)</div>');
      rows.push('<div class="legend-row"><span class="swatch" style="background:#2563eb"></span>Low-Low (Coldspot)</div>');
      rows.push('<div class="legend-row"><span class="swatch" style="background:#f472b6"></span>High-Low (Outlier)</div>');
      rows.push('<div class="legend-row"><span class="swatch" style="background:#93c5fd"></span>Low-High (Outlier)</div>');
      rows.push('<div class="legend-row"><span class="swatch" style="background:#cbd5e1"></span>Tidak signifikan</div>');
    }
    if (state.activeLayers.has('pca')) {
      rows.push('<div class="legend-row"><strong>Klaster PCA (PC1)</strong></div>');
      rows.push('<div class="legend-row"><span class="swatch" style="background:#0f766e"></span>PCA-3 (PC1 Tinggi)</div>');
      rows.push('<div class="legend-row"><span class="swatch" style="background:#0ea5e9"></span>PCA-2 (PC1 Menengah)</div>');
      rows.push('<div class="legend-row"><span class="swatch" style="background:#f97316"></span>PCA-1 (PC1 Rendah)</div>');
    }
    if (state.activeLayers.has('sensitivity')) {
      rows.push('<div class="legend-row"><strong>Sensitivitas OAT ±20% (0–10)</strong></div>');
      rows.push('<div class="legend-row"><span class="swatch" style="background:#0f766e"></span>0 · Stabil penuh</div>');
      rows.push('<div class="legend-row"><span class="swatch" style="background:#facc15"></span>1–2 · Sensitif ringan</div>');
      rows.push('<div class="legend-row"><span class="swatch" style="background:#f97316"></span>3–4 · Sensitif sedang</div>');
      rows.push('<div class="legend-row"><span class="swatch" style="background:#b91c1c"></span>5–10 · Sensitif tinggi</div>');
    }
    if (state.activeLayers.has('boundary')) {
      rows.push('<div class="legend-row"><span class="swatch" style="background:transparent;border:2px dashed #eab308"></span>Batas Kecamatan Klojen</div>');
    }
    document.getElementById('legend-body').innerHTML = rows.join('') || '<div class="hint">Aktifkan layer pada panel kiri.</div>';
  }

  function attachTileFallback(tileLayer, fallbackLayer, mapRef) {
    let errCount = 0;
    tileLayer.on('tileerror', () => {
      errCount += 1;
      if (errCount === 4 && fallbackLayer && !mapRef.hasLayer(fallbackLayer)) {
        mapRef.removeLayer(tileLayer);
        fallbackLayer.addTo(mapRef);
        if (!state.basemapErrorShown) {
          state.basemapErrorShown = true;
          showToast('Basemap utama mengalami kendala koneksi; beralih otomatis ke basemap cadangan.');
        }
      }
    });
  }

  function initMainMap() {
    if (state.map) return;
    state.map = L.map('main-map', { zoomControl: true, minZoom: 12, maxZoom: 19 }).setView(KLOJEN_CENTER, KLOJEN_ZOOM);
    const esriStreet = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}', {
      maxZoom: 19,
      attribution: 'Tiles &copy; Esri &mdash; Source: Esri, HERE, Garmin, OpenStreetMap contributors | Analisis SIG Klojen',
    }).addTo(state.map);
    const esriSat = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
      maxZoom: 19,
      attribution: 'Tiles &copy; Esri &mdash; World Imagery | Analisis SIG Klojen',
    });
    const osmBase = L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '&copy; OpenStreetMap contributors | Analisis SIG Klojen',
    });
    attachTileFallback(esriStreet, osmBase, state.map);
    L.control.layers({ 'Esri World Street': esriStreet, 'Esri Citra Satelit': esriSat, 'OpenStreetMap': osmBase }, null, { position: 'topright' }).addTo(state.map);
    L.control.scale({ metric: true, imperial: false }).addTo(state.map);

    state.map.on('mousemove', (e) => {
      document.getElementById('coord-readout').textContent = `Lat: ${e.latlng.lat.toFixed(5)} , Lon: ${e.latlng.lng.toFixed(5)}`;
    });

    state.map.on('click', (e) => {
      if (!state.radiusMode) return;
      state.radiusPoint = { lat: e.latlng.lat, lon: e.latlng.lng };
      document.getElementById('radius-point-info').textContent = `Titik pusat: ${e.latlng.lat.toFixed(5)}, ${e.latlng.lng.toFixed(5)}`;
      runRadiusQuery();
    });

    window.addEventListener('resize', () => {
      if (state.map) state.map.invalidateSize(true);
    });

    buildLayerControls();
    Promise.all([...state.activeLayers].map((id) => loadLayer(id))).then(() => {
      if (state.layers.boundary && state.layers.boundary.getBounds().isValid()) {
        state.klojenBounds = state.layers.boundary.getBounds();
      }
      fitToKlojen();
      renderLegend();
    });
  }

  // Sidebar tabs & mobile drawer
  document.querySelectorAll('.stab').forEach((btn) => {
    btn.addEventListener('click', () => {
      document.querySelectorAll('.stab').forEach((b) => b.classList.remove('active'));
      document.querySelectorAll('.stab-panel').forEach((p) => p.classList.remove('active'));
      btn.classList.add('active');
      document.getElementById(`stab-${btn.dataset.stab}`).classList.add('active');
    });
  });
  document.getElementById('sidebar-open').addEventListener('click', () => document.getElementById('map-sidebar').classList.add('open'));
  document.getElementById('sidebar-close').addEventListener('click', () => document.getElementById('map-sidebar').classList.remove('open'));
  document.getElementById('btn-fit-klojen').addEventListener('click', () => {
    fitToKlojen();
  });
  document.getElementById('btn-reset-map').addEventListener('click', async () => {
    clearRadiusOverlay();
    await resetFilters();
    fitToKlojen();
  });

  // Disable sensitivity filter cleanly when WP-Entropy is selected
  function syncMethodFilterUI() {
    const isEntropy = document.getElementById('f-method').value === 'entropy';
    const sensEl = document.getElementById('f-sens');
    const noteEl = document.getElementById('f-sens-note');
    sensEl.disabled = isEntropy;
    if (isEntropy) sensEl.value = '';
    noteEl.classList.toggle('hidden', !isEntropy);
  }
  document.getElementById('f-method').addEventListener('change', syncMethodFilterUI);

  async function resetFilters() {
    document.getElementById('filter-form').reset();
    syncMethodFilterUI();
    state.filter = { method: 'ahp', kelurahan: '', kelas: '', sensitivitas: '', lisaMode: 'fdr_bh', lisaCluster: '', poiKat: '', candStatus: '' };
    const toReload = ['suitability', 'recommendations', 'sensitivity', 'lisa', 'pca', 'poi'].filter((id) => state.activeLayers.has(id));
    await Promise.all(toReload.map((id) => loadLayer(id)));
    document.getElementById('filter-summary').textContent = 'Filter direset ke konfigurasi awal (WP-AHP semua kelurahan).';
    renderLegend();
  }

  // ---- Attribute Filters ----
  document.getElementById('filter-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    state.filter.method = document.getElementById('f-method').value;
    state.filter.kelurahan = document.getElementById('f-kelurahan').value;
    state.filter.kelas = document.getElementById('f-kelas').value;
    state.filter.sensitivitas = state.filter.method === 'entropy' ? '' : document.getElementById('f-sens').value;
    state.filter.lisaMode = document.getElementById('f-lisa-mode').value;
    state.filter.lisaCluster = document.getElementById('f-lisa-cluster').value;
    state.filter.poiKat = document.getElementById('f-poi-kat').value;
    state.filter.candStatus = document.getElementById('f-cand-status').value;

    const toReload = ['suitability', 'recommendations', 'sensitivity', 'lisa', 'pca', 'poi'].filter((id) => state.activeLayers.has(id));
    const results = await Promise.all(toReload.map((id) => loadLayer(id)));
    const summaryParts = toReload.map((id, i) => `${id}: ${results[i]?.count ?? 0}`);
    const extraNote = state.filter.method === 'entropy' ? ' (Filter sensitivitas nonaktif untuk WP-Entropy)' : '';
    document.getElementById('filter-summary').textContent = `Filter diterapkan → ${summaryParts.join(' | ')}${extraNote}`;
    renderLegend();
  });

  document.getElementById('btn-reset-filter').addEventListener('click', resetFilters);

  // ---- Radius Query (PostGIS ST_DWithin / ST_Distance) ----
  document.querySelectorAll('.chip[data-radius]').forEach((chip) => {
    chip.addEventListener('click', () => {
      document.querySelectorAll('.chip[data-radius]').forEach((c) => c.classList.remove('active'));
      chip.classList.add('active');
      document.getElementById('radius-input').value = chip.dataset.radius;
      if (state.radiusPoint) runRadiusQuery();
    });
  });

  document.getElementById('btn-pick-radius').addEventListener('click', () => {
    state.radiusMode = !state.radiusMode;
    const btn = document.getElementById('btn-pick-radius');
    btn.textContent = state.radiusMode ? 'Mode Klik Peta: AKTIF' : 'Aktifkan Klik Peta';
    showToast(state.radiusMode ? 'Klik titik mana saja di peta Klojen untuk kueri radius PostGIS.' : 'Mode klik radius dinonaktifkan.');
  });

  document.getElementById('btn-geolocate').addEventListener('click', () => {
    if (!navigator.geolocation) {
      showToast('Browser tidak mendukung geolocation; gunakan klik peta.', true);
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        state.radiusPoint = { lat: pos.coords.latitude, lon: pos.coords.longitude };
        document.getElementById('radius-point-info').textContent = `Lokasi perangkat: ${state.radiusPoint.lat.toFixed(5)}, ${state.radiusPoint.lon.toFixed(5)}`;
        runRadiusQuery();
      },
      () => showToast('Izin lokasi tidak diberikan; silakan klik langsung pada peta Klojen.', true),
      { timeout: 6000 },
    );
  });

  document.getElementById('btn-run-radius').addEventListener('click', () => {
    if (!state.radiusPoint) {
      state.radiusPoint = { lat: KLOJEN_CENTER[0], lon: KLOJEN_CENTER[1] };
      document.getElementById('radius-point-info').textContent = `Pusat default Klojen: ${KLOJEN_CENTER[0]}, ${KLOJEN_CENTER[1]}`;
    }
    runRadiusQuery();
  });

  function clearRadiusOverlay() {
    if (state.radiusCircle && state.map) state.map.removeLayer(state.radiusCircle);
    if (state.radiusMarker && state.map) state.map.removeLayer(state.radiusMarker);
    state.radiusCircle = null;
    state.radiusMarker = null;
    state.radiusPoint = null;
    document.getElementById('radius-results').innerHTML = '';
    document.getElementById('radius-point-info').textContent = 'Titik pusat: klik pada peta untuk memilih lokasi.';
  }
  document.getElementById('btn-clear-radius').addEventListener('click', clearRadiusOverlay);

  async function runRadiusQuery() {
    if (!state.radiusPoint || !state.map) return;
    const rad = Number(document.getElementById('radius-input').value) || 500;
    setMapLoading(true);
    try {
      const q = new URLSearchParams({ lat: state.radiusPoint.lat, lon: state.radiusPoint.lon, radius: rad });
      const data = await apiGet(`/api/spatial/radius?${q}`);

      if (state.radiusCircle) state.map.removeLayer(state.radiusCircle);
      if (state.radiusMarker) state.map.removeLayer(state.radiusMarker);
      state.radiusCircle = L.circle([state.radiusPoint.lat, state.radiusPoint.lon], {
        radius: rad,
        color: '#2563eb',
        fillColor: '#3b82f6',
        fillOpacity: 0.14,
        weight: 2,
      }).addTo(state.map);
      state.radiusMarker = L.circleMarker([state.radiusPoint.lat, state.radiusPoint.lon], {
        radius: 6,
        color: '#1e3a8a',
        fillColor: '#facc15',
        fillOpacity: 1,
        weight: 2,
      }).addTo(state.map);
      state.map.fitBounds(state.radiusCircle.getBounds(), { padding: [24, 24] });

      const cands = data.candidates || [];
      const pois = data.nearby_poi || [];
      const html = [
        `<div class="result-badge"><strong>${esc(data.query.kelurahan_titik || 'Luar batas Klojen')}</strong> · Radius ${esc(rad)} m · Kandidat: <strong>${cands.length}</strong> · POI (top 20): <strong>${pois.length}</strong></div>`,
        ...cands.map((c) => `
          <div class="radius-item">
            <strong>${esc(c.kode_lokasi)}</strong> (${esc(c.kelurahan)}) — <strong>${esc(c.jarak_m)} m</strong><br>
            <span>WP-AHP: ${esc(c.wp_ahp_class)} (S=${esc(c.wp_ahp_s)}) · ${esc(c.poi_terdekat)}</span>
          </div>
        `),
        pois.length ? `<div class="hint"><strong>POI Terdekat (maks 5 tampil):</strong></div>` : '',
        ...pois.slice(0, 5).map((p) => `
          <div class="radius-item">${esc(p.nama)} (${esc(p.kategori)}) — <strong>${esc(p.jarak_m)} m</strong></div>
        `),
      ].join('');
      document.getElementById('radius-results').innerHTML = html;
    } catch (err) {
      showToast(err.message, true);
    } finally {
      setMapLoading(false);
    }
  }

  // ---- Recommendations Table (15 Candidates) ----
  async function loadRecommendationsTable() {
    try {
      const gj = await apiGet('/api/recommendations');
      state.recommendations = (gj.features || []).map((f) => f.properties);
      if (!state.kelurahanList.length) {
        state.kelurahanList = [...new Set(state.recommendations.map((r) => r.kelurahan))].sort();
        populateKelurahanDropdowns();
      }
      renderRecommendationsTable();
    } catch (err) {
      showToast(err.message, true);
    }
  }

  function renderRecommendationsTable() {
    const q = (document.getElementById('rec-search').value || '').toLowerCase().trim();
    const kel = document.getElementById('rec-kel-filter').value;
    const rows = state.recommendations.filter((r) => {
      if (kel && r.kelurahan !== kel) return false;
      if (q && !`${r.kode_lokasi} ${r.kelurahan} ${r.poi_terdekat} ${r.jalan_terdekat}`.toLowerCase().includes(q)) return false;
      return true;
    });

    const tbody = document.getElementById('rec-tbody');
    if (!rows.length) {
      tbody.innerHTML = '<tr><td colspan="10">Tidak ada kandidat sesuai pencarian.</td></tr>';
      return;
    }
    tbody.innerHTML = rows.map((r) => {
      const gmUrl = `https://www.google.com/maps?q=${encodeURIComponent(`${r.lat},${r.lon}`)}`;
      return `
        <tr>
          <td><strong>${esc(r.kode_lokasi)}</strong><div class="hint">#${esc(r.rank_kandidat)}</div></td>
          <td>${esc(r.kelurahan)}</td>
          <td>${esc(`${r.c1_skor}, ${r.c2_skor}, ${r.c3_skor}, ${r.c4_skor}, ${r.c5_skor}`)}</td>
          <td>S=${esc(r.wp_ahp_s)}<br><span class="hint">V=${esc(Number(r.wp_ahp_v).toExponential(3))}</span></td>
          <td><span class="pill pill-high">${esc(r.status_sensitivitas)}</span></td>
          <td>${esc(r.poi_terdekat)}</td>
          <td>${esc(r.jalan_terdekat)}</td>
          <td><code>${esc(r.lat)}, ${esc(r.lon)}</code></td>
          <td><span class="pill ${r.status_validasi === 'tervalidasi_layak_narasumber' ? 'pill-high' : 'pill-warn'}">${esc(formatStatusLabel(r.status_validasi))}</span></td>
          <td>
            <div class="btn-row">
              <button class="btn btn-sm btn-primary" data-focus-knd="${esc(r.kode_lokasi)}" data-lat="${esc(r.lat)}" data-lon="${esc(r.lon)}">Lihat Peta</button>
              <a class="btn btn-sm btn-outline" href="${gmUrl}" target="_blank" rel="noopener noreferrer">Google Maps</a>
            </div>
          </td>
        </tr>
      `;
    }).join('');

    tbody.querySelectorAll('[data-focus-knd]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const lat = Number(btn.dataset.lat);
        const lon = Number(btn.dataset.lon);
        const kode = btn.dataset.focusKnd;
        switchView('peta');
        const focusMarker = (attempt = 0) => {
          if (!state.map) return;
          state.map.invalidateSize(true);
          state.map.setView([lat, lon], 17, { animate: false });
          if (state.layers.recommendations) {
            state.layers.recommendations.bringToFront();
            state.layers.recommendations.eachLayer((lyr) => {
              if (lyr.feature?.properties?.kode_lokasi === kode) lyr.openPopup();
            });
          } else if (attempt < 8) {
            setTimeout(() => focusMarker(attempt + 1), 150);
          }
        };
        setTimeout(() => focusMarker(0), 220);
      });
    });
  }
  document.getElementById('rec-search').addEventListener('input', renderRecommendationsTable);
  document.getElementById('rec-kel-filter').addEventListener('change', renderRecommendationsTable);

  // ---- Analysis Dashboard ----
  async function loadAnalysisDashboard() {
    state.analysisLoaded = true;
    try {
      const [w, m, p, ev] = await Promise.all([
        apiGet('/api/analysis/weights'),
        apiGet('/api/analysis/moran'),
        apiGet('/api/analysis/pca'),
        apiGet('/api/analysis/evaluation'),
      ]);

      // A. Weights
      const ahpW = w.weights?.ahp?.weights || {};
      const entW = w.weights?.entropy?.weights || {};
      const cr = w.weights?.ahp?.cr ?? '—';
      document.getElementById('an-weights-meta').textContent =
        `CR Matriks Gabungan Geometrik AHP = ${Number(cr).toFixed(6)} (< 0,10; matriks individual N1–N4 > 0,10 sebagai keterbatasan metodologis).`;
      const crits = ['C1', 'C2', 'C3', 'C4', 'C5'];
      document.getElementById('an-weights-bars').innerHTML = crits.map((c) => {
        const wa = Number(ahpW[c] || 0);
        const we = Number(entW[c] || 0);
        return `
          <div class="bar-row">
            <strong>${c}</strong>
            <div class="bar-tracks">
              <div class="bar-ahp" style="width:${Math.min(100, wa * 220)}%" title="AHP ${(wa * 100).toFixed(2)}%"></div>
              <div class="bar-ent" style="width:${Math.min(100, we * 220)}%" title="Entropy ${(we * 100).toFixed(2)}%"></div>
            </div>
            <span>AHP ${(wa * 100).toFixed(1)}% · Ent ${(we * 100).toFixed(1)}%</span>
          </div>
        `;
      }).join('');
      document.getElementById('an-weights-table').innerHTML = `
        <thead><tr><th>Kriteria</th><th>AHP</th><th>Entropy</th><th>Selisih (Ent−AHP)</th></tr></thead>
        <tbody>
          ${crits.map((c) => {
            const wa = Number(ahpW[c] || 0);
            const we = Number(entW[c] || 0);
            return `<tr><td><strong>${c}</strong></td><td>${wa.toFixed(6)}</td><td>${we.toFixed(6)}</td><td>${(we - wa >= 0 ? '+' : '')}${(we - wa).toFixed(6)}</td></tr>`;
          }).join('')}
        </tbody>
      `;

      // B. WP & Sensitivity
      const ahpStats = w.wp_classification?.wp_ahp?.stats || {};
      const sensSum = w.sensitivity_summary || {};
      document.getElementById('an-wp-summary').innerHTML = `
        <p class="hint">
          <strong>WP-AHP:</strong> Rendah ${esc(ahpStats['1']?.area_ha)} ha (${esc(ahpStats['1']?.pct)}%) ·
          Sedang ${esc(ahpStats['2']?.area_ha)} ha (${esc(ahpStats['2']?.pct)}%) ·
          Tinggi ${esc(ahpStats['3']?.area_ha)} ha (${esc(ahpStats['3']?.pct)}%).<br>
          <strong>Perbedaan AHP vs Entropy:</strong> ${esc(w.wp_comparison?.changed_class_pct)}% piksel ·
          <strong>Stabilitas 10 skenario OAT ±20%:</strong> ${esc(sensSum.never_changed_pct)}% sel stabil · Zona Tinggi stabil: ${esc(sensSum.stable_high_area_ha)} ha.
        </p>
      `;
      document.getElementById('an-sens-table').innerHTML = `
        <thead><tr><th>Skenario</th><th>Kriteria</th><th>Berubah (%)</th><th>Luas Berubah (ha)</th></tr></thead>
        <tbody>
          ${(w.sensitivity_scenarios || []).map((s) => `
            <tr><td>${esc(s.scenario)}</td><td>${esc(s.criterion)}</td><td>${esc(s.changed_pct)}%</td><td>${esc(s.changed_area_ha)}</td></tr>
          `).join('')}
        </tbody>
      `;

      // C. Moran & LISA
      const gm = (m.global_moran || [])[0] || {};
      const cf = m.lisa_summary?.clusters_fdr || {};
      document.getElementById('an-moran-summary').innerHTML = `
        <p class="hint">
          <strong>Global Moran's I (WP-AHP V, Queen, n=${esc(gm.jumlah_obs)}):</strong>
          I = <strong>${Number(gm.moran_i).toFixed(6)}</strong> · E[I] = ${Number(gm.expected_i).toFixed(6)} ·
          Z (rand) = ${Number(gm.z_score_rand).toFixed(2)} · p_perm (999) = ${esc(gm.p_value_perm)}.<br>
          <strong>LISA FDR (BH q &lt; 0,05):</strong> HH = ${esc(cf['1']?.area_ha)} ha (${esc(cf['1']?.pct)}%) ·
          LL = ${esc(cf['2']?.area_ha)} ha (${esc(cf['2']?.pct)}%) ·
          HL = ${esc(cf['3']?.area_ha)} ha · LH = ${esc(cf['4']?.area_ha)} ha ·
          Tidak signifikan = ${esc(cf['0']?.pct)}%.
        </p>
      `;

      // D. PCA
      const pm = p.metadata?.pca_model || {};
      const cl = p.metadata?.pc1_clustering || {};
      const evr = pm.explained_variance_ratio || [];
      document.getElementById('an-pca-summary').innerHTML = `
        <p class="hint">
          <strong>PCA 11 Kelurahan (5 indikator C1–C5 terstandardisasi):</strong>
          PC1 = ${(Number(evr[0] || 0) * 100).toFixed(2)}% · PC2 = ${(Number(evr[1] || 0) * 100).toFixed(2)}% ·
          Kumulatif PC1+PC2 = ${((Number(evr[0] || 0) + Number(evr[1] || 0)) * 100).toFixed(2)}% ·
          Klaster PC1 terpilih: <strong>k = ${esc(cl.selected_k)}</strong>.
        </p>
      `;
      document.getElementById('an-pca-table').innerHTML = `
        <thead><tr><th>Kelurahan</th><th>PC1</th><th>PC2</th><th>Klaster PC1</th><th>LISA HH (%)</th><th>LISA LL (%)</th><th>WP Tinggi (%)</th></tr></thead>
        <tbody>
          ${(p.kelurahan || []).map((k) => `
            <tr>
              <td><strong>${esc(k.kelurahan)}</strong></td>
              <td>${Number(k.pc1_score).toFixed(3)}</td>
              <td>${Number(k.pc2_score).toFixed(3)}</td>
              <td>${esc(k.cluster_pc1_label)}</td>
              <td>${esc(k.pct_fdr_hh)}%</td>
              <td>${esc(k.pct_fdr_ll)}%</td>
              <td>${esc(k.pct_wp_tinggi)}%</td>
            </tr>
          `).join('')}
        </tbody>
      `;

      // E. Evaluation
      const lc1 = ev.landcover?.tier1_strict_gps_le10m || {};
      const lc2 = ev.landcover?.tier2_inclusive_gps_le20m || {};
      const dev = ev.landcover?.provenance?.development_spatial_cv || {};
      const wpA = ev.weighted_product?.wp_ahp?.metrics || {};
      const wpE = ev.weighted_product?.wp_entropy?.metrics || {};
      const wpMc = ev.weighted_product?.mcnemar_ahp_vs_entropy || {};
      document.getElementById('an-eval-summary').innerHTML = `
        <p class="disclaimer-inline">${esc(ev.note_pemisahan)} Status saat ini: <strong>${esc(formatStatusLabel(ev.status_evaluasi))}</strong>.</p>
        <div class="table-wrap" style="margin-top:0.65rem;">
          <table class="data-table compact">
            <thead>
              <tr><th>Evaluasi</th><th>Sampel</th><th>Model / Metode</th><th>OA</th><th>Cohen's Kappa</th><th>Catatan / McNemar</th></tr>
            </thead>
            <tbody>
              <tr>
                <td>Pengembangan CV (Tahap 5, Weak Label)</td><td>n = 2.113</td><td>RF / SVM</td>
                <td>RF ${(Number(dev.rf_spatial_cv_oa) * 100).toFixed(2)}% · SVM ${(Number(dev.svm_spatial_cv_oa) * 100).toFixed(2)}%</td>
                <td>RF ${esc(dev.rf_spatial_cv_kappa)} · SVM ${esc(dev.svm_spatial_cv_kappa)}</td>
                <td>Spatial Block CV 5-fold (BUKAN akurasi lapangan)</td>
              </tr>
              <tr>
                <td>Uji Lapangan Citra Tier 1 (GPS ≤ 10 m)</td><td>n = ${esc(lc1.n_points)}</td><td>RF vs SVM</td>
                <td>RF ${(Number(lc1.random_forest?.overall_accuracy) * 100).toFixed(2)}% · SVM ${(Number(lc1.svm?.overall_accuracy) * 100).toFixed(2)}%</td>
                <td>RF ${esc(lc1.random_forest?.cohen_kappa)} · SVM ${esc(lc1.svm?.cohen_kappa)}</td>
                <td>Exact McNemar p = ${esc(lc1.mcnemar_rf_vs_svm?.exact_binomial_p)} (Kelas 3 aktual = 0)</td>
              </tr>
              <tr>
                <td>Uji Lapangan Citra Tier 2 (GPS ≤ 20 m)</td><td>n = ${esc(lc2.n_points)}</td><td>RF vs SVM</td>
                <td>RF ${(Number(lc2.random_forest?.overall_accuracy) * 100).toFixed(2)}% · SVM ${(Number(lc2.svm?.overall_accuracy) * 100).toFixed(2)}%</td>
                <td>RF ${esc(lc2.random_forest?.cohen_kappa)} · SVM ${esc(lc2.svm?.cohen_kappa)}</td>
                <td>Exact McNemar p = ${esc(lc2.mcnemar_rf_vs_svm?.exact_binomial_p)} (Kelas 3 aktual = 0)</td>
              </tr>
              <tr>
                <td>Uji Kesesuaian WP (Kandidat Survei T4.1)</td><td>n = ${esc(wpA.n_observations)}</td><td>WP-AHP vs WP-Entropy</td>
                <td>AHP ${(Number(wpA.overall_accuracy) * 100).toFixed(2)}% · Ent ${(Number(wpE.overall_accuracy) * 100).toFixed(2)}%</td>
                <td>AHP ${esc(wpA.cohen_kappa)} (w=${esc(wpA.weighted_kappa_quadratic)}) · Ent ${esc(wpE.cohen_kappa)} (w=${esc(wpE.weighted_kappa_quadratic)})</td>
                <td>Exact McNemar p = ${esc(wpMc.exact_binomial_p)}</td>
              </tr>
            </tbody>
          </table>
        </div>
      `;
    } catch (err) {
      showToast(err.message, true);
    }
  }

  // ---- Feedback Form & Picker Map ----
  function initFeedbackMap() {
    if (state.fbMap) return;
    state.fbMap = L.map('feedback-map').setView(KLOJEN_CENTER, 14);
    L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}', {
      maxZoom: 19,
      attribution: 'Tiles &copy; Esri | Analisis SIG Klojen',
    }).addTo(state.fbMap);

    apiGet('/api/layers/boundary').then((gj) => {
      const b = L.geoJSON(gj, { style: { color: '#0f766e', weight: 2.5, fillOpacity: 0.05 } }).addTo(state.fbMap);
      state.fbMap.fitBounds(b.getBounds(), { padding: [12, 12] });
    }).catch(() => {});

    state.fbMap.on('click', (e) => {
      const { lat, lng } = e.latlng;
      document.getElementById('fb-lat').value = lat.toFixed(6);
      document.getElementById('fb-lon').value = lng.toFixed(6);
      document.getElementById('fb-coord-status').textContent = `Titik dipilih: Lat ${lat.toFixed(6)}, Lon ${lng.toFixed(6)}`;
      if (state.fbMarker) state.fbMarker.setLatLng(e.latlng);
      else state.fbMarker = L.marker(e.latlng).addTo(state.fbMap);
    });
  }

  async function loadFeedbackSummary() {
    try {
      const s = await apiGet('/api/feedback/summary');
      const cats = (s.by_category || []).map((c) => `${esc(c.kategori)}: <strong>${esc(c.jumlah)}</strong>`).join(' · ');
      document.getElementById('fb-summary-box').innerHTML = cats || 'Belum ada masukan masyarakat non-uji tersimpan.';
    } catch (err) {
      document.getElementById('fb-summary-box').textContent = 'Gagal memuat ringkasan masukan.';
    }
  }

  document.getElementById('feedback-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const lat = document.getElementById('fb-lat').value;
    const lon = document.getElementById('fb-lon').value;
    if (!lat || !lon) {
      showToast('Silakan klik lokasi pada peta Kecamatan Klojen terlebih dahulu.', true);
      return;
    }
    const payload = {
      nama_pelapor: document.getElementById('fb-nama').value,
      kategori: document.getElementById('fb-kategori').value,
      penilaian_kesesuaian: document.getElementById('fb-penilaian').value || null,
      deskripsi: document.getElementById('fb-deskripsi').value,
      lat: Number(lat),
      lon: Number(lon),
    };
    const out = document.getElementById('fb-submit-result');
    try {
      const resp = await fetch('/api/feedback', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || 'Gagal menyimpan masukan.');
      out.className = 'status-box';
      out.innerHTML = `<strong>Tersimpan (ID #${esc(data.record.id)})</strong> — Kelurahan ${esc(data.record.kelurahan)}, status <strong>${esc(formatStatusLabel(data.record.status_moderasi))}</strong>.<br>${esc(data.message)}`;
      document.getElementById('feedback-form').reset();
      loadFeedbackSummary();
      loadHomeStats();
      showToast('Masukan masyarakat berhasil disimpan ke PostGIS.');
    } catch (err) {
      out.className = 'status-box';
      out.innerHTML = `<strong style="color:#b91c1c">Gagal:</strong> ${esc(err.message)}`;
      showToast(err.message, true);
    }
  });

  // Boot
  loadHomeStats();
  loadRecommendationsTable();
})();
