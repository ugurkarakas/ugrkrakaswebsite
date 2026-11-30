// Yazı sayfasındaki harita: duraklar sayfaya gömülü JSON'dan (#harita-veri) okunur, MapLibre yalnızca gerektiğinde yüklenir.
(function () {
  var kutu = document.getElementById('harita'), kaynak = document.getElementById('harita-veri');
  if (!kutu || !kaynak) return;
  var H = JSON.parse(kaynak.textContent), kok = document.currentScript.src.replace(/harita\.js.*$/, '');
  var basla = function () {
    var css = document.createElement('link'); css.rel = 'stylesheet'; css.href = kok + 'vendor/maplibre-gl.css'; document.head.appendChild(css);
    var js = document.createElement('script'); js.src = kok + 'vendor/maplibre-gl.js'; js.onload = kur; document.head.appendChild(js);
  };
  function kur() {
    var D = H.duraklar;
    var map = new maplibregl.Map({ container: kutu, style: 'https://tiles.openfreemap.org/styles/positron', center: D[0].konum, zoom: 12, attributionControl: { compact: true }, cooperativeGestures: true });
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
    var bb = new maplibregl.LngLatBounds(); D.forEach(function (s) { bb.extend(s.konum); });
    if (H.cikis) bb.extend(H.cikis.konum);
    map.fitBounds(bb, { padding: 50, duration: 0 });
    map.on('load', function () {
      var cizgiler;
      if (H.cikis) { // çıkış noktasından her durağa kavisli yay
        var a = H.cikis.konum, k = Math.cos(a[1] * Math.PI / 180);
        cizgiler = D.map(function (s, i) {
          var b = s.konum, dx = (b[0] - a[0]) * k, dy = b[1] - a[1], sg = i % 2 ? -1 : 1;
          var cx = (a[0] + b[0]) / 2 - dy * .16 * sg / k, cy = (a[1] + b[1]) / 2 + dx * .16 * sg, n = [];
          for (var j = 0; j <= 40; j++) { var t = j / 40, m = 1 - t; n.push([m * m * a[0] + 2 * m * t * cx + t * t * b[0], m * m * a[1] + 2 * m * t * cy + t * t * b[1]]); }
          return n;
        });
      } else if (H.cizgiler) cizgiler = H.cizgiler; // günlere göre ayrı rotalar
      else cizgiler = [D.map(function (s) { return s.konum; })];
      var gg = H.cizgi_gunleri || [];
      map.addSource('rota', { type: 'geojson', data: { type: 'FeatureCollection', features: cizgiler.map(function (c, i) {
        return { type: 'Feature', properties: { gun: gg[i] || 0 }, geometry: { type: 'LineString', coordinates: c } };
      }) } });
      map.addLayer({ id: 'rota', type: 'line', source: 'rota', layout: { 'line-cap': 'round' }, paint: { 'line-color': '#1D1D1F', 'line-width': 2.5, 'line-dasharray': [2, 2], 'line-opacity': .7 } });
      yuklendi = true; if (bolum) uygula(true);
    });
    var ekle = function (el, konum, ad) { return new maplibregl.Marker({ element: el }).setLngLat(konum).setPopup(new maplibregl.Popup({ offset: 20, closeButton: false }).setText(ad)).addTo(map); };
    if (H.cikis) { var c = document.createElement('div'); c.className = 'pin koken'; c.textContent = H.cikis.ad; ekle(c, H.cikis.konum, H.cikis.ad); }
    D.forEach(function (s, i) { var p = document.createElement('div'); p.className = 'pin'; p.style.background = s.renk; p.textContent = s.no || i + 1; pinler.push({ el: p, m: ekle(p, s.konum, s.ad) }); });
    harita = map;
  }

  // Gün sekmeleri ve "haritada göster": liste haritadan bağımsız çalışır; harita yüklenince seçili gün ona da uygulanır.
  var harita = null, yuklendi = false, pinler = [], secili = 'hepsi', bekleyen = null;
  var bolum = kutu.closest('.rota'), sekme = bolum && bolum.querySelector('.sekmeler');
  function uygula(ilk) {
    if (!harita || !yuklendi) return;
    var g = secili === 'hepsi' ? null : +secili, bb = new maplibregl.LngLatBounds(), n = 0;
    H.duraklar.forEach(function (s, i) {
      var ac = g === null || s.gun === g;
      pinler[i].el.classList.toggle('soluk', !ac);
      if (ac) { bb.extend(s.konum); n++; }
    });
    if (harita.getLayer('rota')) harita.setPaintProperty('rota', 'line-opacity', g === null ? .7 : ['case', ['==', ['get', 'gun'], g], .8, .12]);
    if (n) harita.fitBounds(bb, { padding: 60, maxZoom: 15, duration: ilk ? 0 : 700 });
    if (bekleyen !== null) { var b = bekleyen; bekleyen = null; odakla(b); }
  }
  function odakla(i) {
    if (!harita || !yuklendi) { bekleyen = i; return; }
    var s = H.duraklar[i];
    pinler.forEach(function (p) { if (p.m.getPopup().isOpen()) p.m.togglePopup(); });
    harita.flyTo({ center: s.konum, zoom: Math.max(harita.getZoom(), 15), duration: 800 });
    pinler[i].m.togglePopup();
  }
  if (sekme) {
    var dugmeler = sekme.querySelectorAll('[role=tab]'), gunler = bolum.querySelectorAll('.gun');
    var sec = function (g, ilk) {
      secili = g;
      dugmeler.forEach(function (d) { var on = d.dataset.gun === g; d.setAttribute('aria-selected', on); d.tabIndex = on ? 0 : -1; });
      gunler.forEach(function (x) { x.hidden = g !== 'hepsi' && x.dataset.gun !== g; });
      bolum.classList.toggle('tek-gun', g !== 'hepsi');
      if (!ilk) uygula(false);
    };
    dugmeler.forEach(function (d, k) {
      d.addEventListener('click', function () { sec(d.dataset.gun); });
      d.addEventListener('keydown', function (e) {
        var y = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
        if (y) { e.preventDefault(); var h = dugmeler[(k + y + dugmeler.length) % dugmeler.length]; h.focus(); h.click(); }
      });
    });
    sekme.hidden = false;
    sec(dugmeler[0].dataset.gun, true);
  }
  if (bolum) bolum.querySelectorAll('.goster').forEach(function (b) {
    b.hidden = false;
    b.addEventListener('click', function () {
      var i = +b.closest('li').dataset.i;
      var r = kutu.getBoundingClientRect();
      if (r.top < 60 || r.bottom > innerHeight) kutu.scrollIntoView({ behavior: 'smooth', block: 'center' });
      if (!harita) { bekleyen = i; basla2(); } else odakla(i);
    });
  });
  var basladi = false;
  function basla2() { if (!basladi) { basladi = true; basla(); } }
  // harita ekrana yaklaşınca yüklenir (sayfa hızı)
  if ('IntersectionObserver' in window) {
    var g = new IntersectionObserver(function (x) { if (x[0].isIntersecting) { g.disconnect(); basla2(); } }, { rootMargin: '400px' });
    g.observe(kutu);
  } else basla2();
})();
