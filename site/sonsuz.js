// Yazı sonuna gelince sıradaki yazıyı alta yükler (haber sitelerindeki gibi). Adres ve başlık okunan yazıya göre güncellenir.
(function () {
  var isaret = document.querySelector('.sonsuz');
  if (!isaret || !('IntersectionObserver' in window) || !window.fetch || !window.DOMParser) return;
  var kuyruk = (isaret.getAttribute('data-sonraki') || '').split(' ').filter(Boolean), sinir = 3, yuklenen = 0, mesgul = false;
  var akis = document.createElement('div'); akis.className = 'sonsuz-akis'; isaret.parentNode.insertBefore(akis, isaret);
  var ilk = document.querySelector('article.detay');
  if (ilk) { ilk.dataset.url = location.pathname; ilk.dataset.baslik = document.title; }
  var gozcu = new IntersectionObserver(function (g) {
    g.forEach(function (e) {
      if (!e.isIntersecting) return;
      var a = e.target;
      if (location.pathname !== a.dataset.url) {
        history.replaceState(null, '', a.dataset.url); document.title = a.dataset.baslik;
        if (typeof window.gtag === 'function') window.gtag('event', 'page_view', { page_location: location.href, page_title: a.dataset.baslik });
      }
    });
  }, { rootMargin: '-45% 0px -50% 0px' });
  if (ilk) gozcu.observe(ilk);
  function temizle(art) {
    // ikinci kez çalışmayan betiklere bağlı parçalar: etkileşimli harita, içindekiler (yinelenen başlık kimlikleri)
    art.querySelectorAll('#harita, #harita-veri, .sekmeler, .icindekiler, script').forEach(function (x) { x.remove(); });
    art.querySelectorAll('[id]').forEach(function (x) { x.removeAttribute('id'); });
    art.querySelectorAll('img[fetchpriority]').forEach(function (x) { x.removeAttribute('fetchpriority'); x.loading = 'lazy'; });
  }
  function yukle() {
    if (mesgul || !kuyruk.length || yuklenen >= sinir) return;
    mesgul = true;
    var url = kuyruk.shift();
    fetch(url, { credentials: 'same-origin' }).then(function (r) { if (!r.ok) throw 0; return r.text(); }).then(function (t) {
      var d = new DOMParser().parseFromString(t, 'text/html'), art = d.querySelector('article.detay');
      if (!art) throw 0;
      temizle(art);
      art.dataset.url = new URL(url, location.href).pathname; art.dataset.baslik = d.title;
      var ayrac = document.createElement('div'); ayrac.className = 'sonsuz-ayrac'; ayrac.innerHTML = '<span>Sıradaki yazı</span>';
      akis.appendChild(ayrac); akis.appendChild(document.importNode(art, true));
      gozcu.observe(akis.lastElementChild);
      yuklenen++;
    }).catch(function () {}).then(function () {
      mesgul = false;
      if (!kuyruk.length || yuklenen >= sinir) { isaret.classList.add('bitti'); yukleyici.disconnect(); }
    });
  }
  var yukleyici = new IntersectionObserver(function (g) { if (g[0].isIntersecting) yukle(); }, { rootMargin: '0px 0px 600px 0px' });
  yukleyici.observe(isaret);
})();
