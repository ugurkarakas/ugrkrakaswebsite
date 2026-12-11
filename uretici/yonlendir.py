"""Eski GitHub Pages adresini yeni alan adına yönlendiren sayfaları üretir.

Kullanım: python3 uretici/yonlendir.py _site _yonlendirme https://ugrkrakas.com/
_site içindeki her .html için aynı yolda, yeni adrese giden bir sayfa yazar
(canonical + meta refresh + adres çubuğundaki #/? kısmını koruyan JS). Olmayan yollar
için 404.html, /ugrkrakaswebsite/ önekini atıp yeni alan adına gönderir.
"""
import html, sys
from pathlib import Path

kaynak, hedef, yeni = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3].rstrip("/") + "/"


def sayfa(url):
    u = html.escape(url, quote=True)
    return f"""<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8"><title>Taşındı · ugrkrakas.com</title>
<link rel="canonical" href="{u}"><meta name="robots" content="noindex,follow"><meta http-equiv="refresh" content="0; url={u}">
<script>location.replace({url!r}+location.search+location.hash)</script></head>
<body><p>Site yeni adresine taşındı: <a href="{u}">{u}</a></p></body></html>
"""


adet = 0
for p in kaynak.rglob("*.html"):
    yol = p.relative_to(kaynak).as_posix()
    if yol == "404.html":
        continue
    c = hedef / yol
    c.parent.mkdir(parents=True, exist_ok=True)
    if yol == "rota.html":
        # eski Instagram bağlantıları (rota.html?r=<slug>): yeni sitedeki rota.html'e değil, doğrudan yazıya git.
        # Cloudflare Pages /rota.html'i /rota'ya yönlendirdiği için arada iki yönlendirme ve bir noindex sayfası daha oluyordu.
        c.write_text(f"""<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8"><title>Taşındı · ugrkrakas.com</title><meta name="robots" content="noindex">
<script>var r=new URLSearchParams(location.search).get('r');location.replace({yeni!r}+(r&&/^[a-z0-9-]+$/.test(r)?'blog/'+r+'/':''))</script></head>
<body><p>Site yeni adresine taşındı: <a href="{html.escape(yeni)}">{html.escape(yeni)}</a></p></body></html>
""", encoding="utf-8")
        adet += 1
        continue
    url = yeni + (yol[: -len("index.html")] if yol.endswith("index.html") else yol)
    c.write_text(sayfa(url), encoding="utf-8")
    adet += 1

(hedef / "404.html").write_text(f"""<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8"><title>Taşındı · ugrkrakas.com</title><meta name="robots" content="noindex">
<script>var y=location.pathname.replace(/^\\/ugrkrakaswebsite\\/?/,'');location.replace({yeni!r}+y+location.search+location.hash)</script></head>
<body><p>Site yeni adresine taşındı: <a href="{html.escape(yeni)}">{html.escape(yeni)}</a></p></body></html>
""", encoding="utf-8")
(hedef / ".nojekyll").write_text("")
print(f"{adet} yönlendirme sayfası -> {hedef}")
