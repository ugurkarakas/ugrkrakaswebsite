// Çoklu görsel: oklar, noktalar ve sayaç; kaydırma (dokunma/trackpad) ile senkron.
document.querySelectorAll('.galeri').forEach(function (g) {
  var s = g.querySelector('.serit'), resimler = s.querySelectorAll('img'), n = resimler.length;
  var sayac = g.querySelector('.sayac'), noktalar = g.querySelectorAll('.noktalar i');
  var onceki = g.querySelector('.onceki'), sonraki = g.querySelector('.sonraki'), aktif = -1;
  var git = function (i) { var r = resimler[Math.max(0, Math.min(n - 1, i))]; s.scrollTo({ left: r.offsetLeft - s.offsetLeft, behavior: 'smooth' }); };
  var guncelle = function () {
    var x = s.scrollLeft, i = 0, en = 1e9;
    resimler.forEach(function (r, j) { var d = Math.abs(r.offsetLeft - s.offsetLeft - x); if (d < en) { en = d; i = j; } });
    if (x + s.clientWidth >= s.scrollWidth - 4) i = n - 1;
    if (i === aktif) return; aktif = i;
    if (sayac) sayac.textContent = (i + 1) + ' / ' + n;
    noktalar.forEach(function (d, j) { d.classList.toggle('on', j === i); });
    if (onceki) onceki.hidden = i === 0;
    if (sonraki) sonraki.hidden = i === n - 1;
  };
  if (onceki) onceki.addEventListener('click', function () { git(aktif - 1); });
  if (sonraki) sonraki.addEventListener('click', function () { git(aktif + 1); });
  s.addEventListener('keydown', function (e) { if (e.key === 'ArrowRight') { e.preventDefault(); git(aktif + 1); } if (e.key === 'ArrowLeft') { e.preventDefault(); git(aktif - 1); } });
  var t; s.addEventListener('scroll', function () { cancelAnimationFrame(t); t = requestAnimationFrame(guncelle); }, { passive: true });
  guncelle();
});
