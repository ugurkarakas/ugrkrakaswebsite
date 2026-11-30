// Yazı içi görseller: tıklayınca tam ekran açılır; oklar, kaydırma ve Esc ile gezilir.
(function () {
  var resimler = Array.prototype.slice.call(document.querySelectorAll('.yazi figure img'));
  if (!resimler.length || !window.HTMLDialogElement) return;
  var d = document.createElement('dialog');
  d.className = 'buyut';
  d.setAttribute('aria-label', 'Görsel');
  d.innerHTML = '<div class="ic"><img alt=""><p></p></div>' +
    '<button class="kapat" type="button" aria-label="Kapat">×</button>' +
    '<button class="onceki" type="button" aria-label="Önceki görsel">‹</button>' +
    '<button class="sonraki" type="button" aria-label="Sonraki görsel">›</button>';
  document.body.appendChild(d);
  var buyuk = d.querySelector('img'), yazi = d.querySelector('p'), aktif = 0;
  var onceki = d.querySelector('.onceki'), sonraki = d.querySelector('.sonraki');
  var goster = function (i) {
    aktif = (i + resimler.length) % resimler.length;
    var r = resimler[aktif], fc = r.closest('figure').querySelector('figcaption');
    buyuk.src = r.currentSrc || r.src;
    buyuk.alt = r.alt;
    yazi.textContent = fc ? fc.textContent : '';
    yazi.hidden = !fc;
  };
  onceki.hidden = sonraki.hidden = resimler.length < 2;
  resimler.forEach(function (r, i) {
    r.setAttribute('tabindex', '0');
    r.setAttribute('role', 'button');
    var ac = function () { goster(i); d.showModal(); };
    r.addEventListener('click', ac);
    r.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); ac(); } });
  });
  d.querySelector('.kapat').addEventListener('click', function () { d.close(); });
  onceki.addEventListener('click', function () { goster(aktif - 1); });
  sonraki.addEventListener('click', function () { goster(aktif + 1); });
  d.addEventListener('click', function (e) { if (e.target === d || e.target.classList.contains('ic') || e.target === buyuk) d.close(); });
  d.addEventListener('keydown', function (e) {
    if (e.key === 'ArrowRight') goster(aktif + 1);
    if (e.key === 'ArrowLeft') goster(aktif - 1);
  });
  var x0 = null;
  d.addEventListener('touchstart', function (e) { x0 = e.touches[0].clientX; }, { passive: true });
  d.addEventListener('touchend', function (e) {
    if (x0 === null) return;
    var dx = e.changedTouches[0].clientX - x0; x0 = null;
    if (Math.abs(dx) > 50) goster(aktif + (dx < 0 ? 1 : -1));
  }, { passive: true });
})();
