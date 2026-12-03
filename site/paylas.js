document.querySelectorAll(".paylas-kopya").forEach(function (b) {
  var kopya = b.querySelector(".ikon-kopya"), tamam = b.querySelector(".ikon-tamam"), eskiEtiket = b.getAttribute("aria-label");
  var bildir = function (ok) {
    if (!ok) return;
    kopya.hidden = true;
    tamam.hidden = false;
    b.setAttribute("aria-label", "Kopyalandı");
    b.title = "Kopyalandı";
    setTimeout(function () {
      kopya.hidden = false;
      tamam.hidden = true;
      b.setAttribute("aria-label", eskiEtiket);
      b.title = eskiEtiket;
    }, 1800);
  };
  b.addEventListener("click", function () {
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(b.dataset.url).then(function () { bildir(true); });
      return;
    }
    var t = document.createElement("textarea");
    t.value = b.dataset.url;
    t.style.position = "fixed";
    t.style.opacity = "0";
    document.body.appendChild(t);
    t.select();
    var ok = false;
    try { ok = document.execCommand("copy"); } catch (err) { ok = false; }
    document.body.removeChild(t);
    bildir(ok);
  });
});
