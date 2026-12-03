document.querySelectorAll(".paylas-kopya").forEach(function (b) {
  b.addEventListener("click", function () {
    var span = b.querySelector("span"), eski = span ? span.textContent : "";
    var bildir = function (ok) {
      if (!span) return;
      span.textContent = ok ? "Kopyalandı ✓" : "Kopyalanamadı";
      setTimeout(function () { span.textContent = eski; }, 1800);
    };
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(b.dataset.url).then(function () { bildir(true); }, function () { bildir(false); });
    } else {
      var t = document.createElement("textarea");
      t.value = b.dataset.url;
      t.style.position = "fixed";
      t.style.opacity = "0";
      document.body.appendChild(t);
      t.select();
      try { bildir(document.execCommand("copy")); } catch (err) { bildir(false); }
      document.body.removeChild(t);
    }
  });
});
