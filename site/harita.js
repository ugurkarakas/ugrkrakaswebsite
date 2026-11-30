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
      map.addSource('rota', { type: 'geojson', data: { type: 'Feature', geometry: { type: 'MultiLineString', coordinates: cizgiler } } });
      map.addLayer({ id: 'rota', type: 'line', source: 'rota', layout: { 'line-cap': 'round' }, paint: { 'line-color': '#1D1D1F', 'line-width': 2.5, 'line-dasharray': [2, 2], 'line-opacity': .7 } });
    });
    var ekle = function (el, konum, ad) { new maplibregl.Marker({ element: el }).setLngLat(konum).setPopup(new maplibregl.Popup({ offset: 20, closeButton: false }).setText(ad)).addTo(map); };
    if (H.cikis) { var c = document.createElement('div'); c.className = 'pin koken'; c.textContent = H.cikis.ad; ekle(c, H.cikis.konum, H.cikis.ad); }
    D.forEach(function (s, i) { var p = document.createElement('div'); p.className = 'pin'; p.style.background = s.renk; p.textContent = i + 1; ekle(p, s.konum, s.ad); });
  }
  // harita ekrana yaklaşınca yüklenir (sayfa hızı)
  if ('IntersectionObserver' in window) {
    var g = new IntersectionObserver(function (x) { if (x[0].isIntersecting) { g.disconnect(); basla(); } }, { rootMargin: '400px' });
    g.observe(kutu);
  } else basla();
})();
