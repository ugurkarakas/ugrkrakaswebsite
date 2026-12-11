// Yazı sayfasındaki kapak + oynat düğmesini tıklanınca gerçek videoya çevirir.
// Sayfa ilk açıldığında <video> öğesi olmadığı için Google videoyu yazı sayfasında aramaz;
// videonun dizine girdiği yer ayrı izleme sayfası (blog/<slug>/video/).
document.addEventListener('click', function (e) {
  var b = e.target.closest && e.target.closest('.voynat');
  if (!b) return;
  var img = b.querySelector('img');
  var v = document.createElement('video');
  v.controls = true;
  v.playsInline = true;
  v.setAttribute('playsinline', '');
  v.preload = 'auto';
  if (img) v.poster = img.currentSrc || img.src;
  v.width = 1080; v.height = 1920;
  v.setAttribute('aria-label', (b.getAttribute('aria-label') || '').replace(/nu oynat$/, ''));
  v.src = b.getAttribute('data-video');
  b.replaceWith(v);
  var p = v.play();
  if (p && p.catch) p.catch(function () {});
});
