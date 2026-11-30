#!/usr/bin/env python3
"""Seyahat blogu üreticisi: ugrkrakas-social verisinden arama motoruna uygun statik site üretir.

  python3 uretici/olustur.py --veri ../ugrkrakas-social --cikti _site

Okunan veri (ugrkrakas-social): takvim.csv, icerik/<slug>.json, site/ekstra.json ve dosya listesi
(post/, carousel/, reels/, site/kucuk/ hangi dosyaların var olduğunu bilmek için).
Görseller ve videolar ugrkrakas-social'ın Pages adresinden (ayarlar.json > veri_url) gösterilir.

Bir yazı, takvimdeki paylaşım saati gelince (İstanbul) yayına girer; `taslak` olanlar hiç görünmez.
Yalnızca standart kütüphane kullanır. Test için saat: SIMDI="2026-12-02 21:00" ortam değişkeni.
"""
import argparse, csv, hashlib, html, json, os, re, shutil, subprocess, sys
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import quote, urlparse

KOK = Path(__file__).resolve().parent.parent
TR = timezone(timedelta(hours=3))  # Türkiye: yaz saati yok, UTC+3
SAAT = {"sabah": "10:00", "ogle": "13:00", "aksam": "20:00"}
AYLAR = "Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık".split()
POST_W, POST_H, KUCUK_W, KUCUK_H = 1080, 1350, 540, 675

e = lambda s: html.escape(str(s or ""), quote=True)
tek = lambda s: re.sub(r"\s*\n\s*", " ", str(s or "")).strip()


def slugla(s):
    s = str(s).replace("İ", "i").replace("I", "ı").lower()
    for a, b in zip("çğıöşüâîû", "cgiosuaiu"):
        s = s.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def kisalt(s, n):
    s = tek(s)
    if len(s) <= n:
        return s
    k = s[: n - 1].rsplit(" ", 1)[0].rstrip(",.:;—-")
    return k + "…"


def tarih_tr(d):
    return f"{d.day} {AYLAR[d.month - 1]} {d.year}"


def jsonld(o):
    return '<script type="application/ld+json">' + json.dumps(o, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") + "</script>"


# ---------- veri ----------

def dosya_listesi(veri):
    try:
        r = subprocess.run(["git", "-C", str(veri), "ls-tree", "-r", "--name-only", "HEAD"], capture_output=True, text=True, check=True)
        return set(r.stdout.split("\n"))
    except Exception:
        return {str(p.relative_to(veri)).replace(os.sep, "/") for p in veri.rglob("*") if p.is_file()}


def yazilari_oku(veri, ay, simdi):
    dosyalar = dosya_listesi(veri)
    gorunur = {}
    with open(veri / "takvim.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            r = {k.strip(): (v or "").strip() for k, v in r.items() if k}
            if not r.get("slug") or r.get("durum") == "taslak":
                continue
            try:
                t = datetime.strptime(r["tarih"] + " " + SAAT.get(r.get("slot", ""), "00:00"), "%Y-%m-%d %H:%M").replace(tzinfo=TR)
            except ValueError:
                continue
            if t <= simdi and (r["slug"] not in gorunur or t < gorunur[r["slug"]]):
                gorunur[r["slug"]] = t  # ilk yayın tarihi
    try:
        for x in json.loads((veri / "site/ekstra.json").read_text(encoding="utf-8")):
            s, t = (x, None) if isinstance(x, str) else (x.get("slug"), x.get("tarih"))
            if s and s not in gorunur:
                gorunur[s] = datetime.strptime(t, "%Y-%m-%d").replace(tzinfo=TR) if t else None
    except FileNotFoundError:
        pass

    yazilar = []
    for slug, t in gorunur.items():
        p = veri / "icerik" / f"{slug}.json"
        if not p.exists():
            continue
        v = json.loads(p.read_text(encoding="utf-8"))
        if not v.get("baslik"):
            continue
        seri = v.get("seri") or "Rota"
        kapak = f"post/{slug}.jpg" if f"post/{slug}.jpg" in dosyalar else (f"carousel/{slug}/01.jpg" if f"carousel/{slug}/01.jpg" in dosyalar else None)
        yazilar.append({
            "slug": slug, "v": v, "tarih": t, "seri": seri, "kat": slugla(seri),
            "baslik": tek(v["baslik"]),
            "kapak": ay["veri_url"] + kapak if kapak else None,
            "kucuk": ay["veri_url"] + f"site/kucuk/{slug}.jpg" if f"site/kucuk/{slug}.jpg" in dosyalar else (ay["veri_url"] + kapak if kapak else None),
            "video": ay["veri_url"] + f"reels/{slug}.mp4" if v.get("tur") == "reels" and f"reels/{slug}.mp4" in dosyalar else None,
            "slaytlar": [ay["veri_url"] + f for f in sorted(x for x in dosyalar if re.fullmatch(rf"carousel/{re.escape(slug)}/\d+\.jpg", x))] if v.get("tur") == "carousel" else [],
        })
    yazilar.sort(key=lambda y: (y["tarih"] or datetime(2000, 1, 1, tzinfo=TR), y["slug"]), reverse=True)
    return yazilar


def kendi_yazilari(ay, simdi):
    """Panelden (/admin) yazılan yazılar: yazilar/<slug>.json. Görseller yazilar/gorseller/ -> /gorseller/."""
    liste = []
    for p in sorted((KOK / "yazilar").glob("*.json")):
        v = json.loads(p.read_text(encoding="utf-8"))
        if v.get("taslak") or not v.get("baslik"):
            continue
        try:
            t = datetime.fromisoformat(str(v.get("tarih")).replace("Z", "+00:00"))
            t = (t if t.tzinfo else t.replace(tzinfo=TR)).astimezone(TR)
        except ValueError:
            print(f"uyarı: {p.name} tarihi okunamadı, atlandı", file=sys.stderr)
            continue
        if t > simdi:
            continue  # ileri tarihli yazı: zamanı gelince yayınlanır
        seri = v.get("kategori") or "Seyahat notları"
        kapak = gorsel_url(ay, v.get("kapak"))
        liste.append({"slug": slugla(v.get("slug") or p.stem), "v": {"baslik": v["baslik"], "alt_baslik": v.get("ozet"), "konum": v.get("konum"), "ilk_yorum": " ".join("#" + slugla(x).replace("-", "") for x in v.get("etiketler") or [])},
                      "kendi": v, "tarih": t, "seri": seri, "kat": slugla(seri), "baslik": tek(v["baslik"]),
                      "kapak": kapak, "kucuk": kapak, "video": None, "slaytlar": []})
    return liste


def gorsel_url(ay, yol):
    """Panelin yazdığı /gorseller/x.webp yolunu tam adrese çevirir."""
    if not yol:
        return None
    if re.match(r"https?://", yol):
        return yol
    return ay["site_url"].rstrip("/") + "/" + yol.lstrip("/")


def markdown_html(ay, metin):
    import markdown
    h = markdown.markdown(metin or "", extensions=["extra", "sane_lists"], output_format="html")
    base = urlparse(ay["site_url"]).path.rstrip("/")
    h = re.sub(r'(src|href)="/(gorseller/[^"]+)"', lambda m: f'{m.group(1)}="{base}/{m.group(2)}"', h)
    h = re.sub(r"<img ", '<img loading="lazy" decoding="async" ', h)
    # tek başına duran görsel + başlığı (title) -> figure
    h = re.sub(r'<p>(<img [^>]*?title="([^"]*)"[^>]*>)</p>', r'<figure>\1<figcaption>\2</figcaption></figure>', h)
    h = re.sub(r"<p>(<img [^>]*>)</p>", r"<figure>\1</figure>", h)
    return h


def paragraflar(v):
    """Yazı gövdesi: site.yazi varsa o, yoksa caption. [('h', metin) | ('p', metin) | ('ol'|'ul', [maddeler])]"""
    if isinstance(v.get("site"), dict) and v["site"].get("yazi"):
        return [("h", p[3:]) if p.startswith("## ") else ("p", p) for p in v["site"]["yazi"]]
    bloklar = []
    for p in re.split(r"\n\s*\n", str(v.get("caption") or "").strip()):
        satir = [s.strip() for s in p.split("\n") if s.strip() and not re.fullmatch(r"(#\S+\s*)+", s.strip())]
        if not satir:
            continue
        if len(satir) > 1 and all(re.match(r"\d+[.)]\s", s) for s in satir):
            bloklar.append(("ol", [re.sub(r"^\d+[.)]\s*", "", s) for s in satir]))
        elif len(satir) > 1 and all(re.match(r"[•\-–]\s", s) for s in satir):
            bloklar.append(("ul", [s[1:].strip() for s in satir]))
        else:
            bloklar.append(("p", "\n".join(satir)))
    return bloklar


def aciklama(y):
    v = y["v"]
    ilk = next((m if isinstance(m, str) else " ".join(m) for t, m in paragraflar(v) if t in ("p", "ol", "ul")), "")
    s = (v.get("alt_baslik") or "").strip()
    if s and not s.endswith((".", "!", "?", ":")):
        s += "."
    return kisalt((s + " " + ilk).strip() or y["baslik"], 158)


def ozet(y):
    v = y["v"]
    ilk = next((m for t, m in paragraflar(v) if t == "p"), "")
    return kisalt(v.get("alt_baslik") or ilk, 140)


# ---------- şablon ----------

class Site:
    def __init__(self, ay, yazilar, cikti, surum):
        self.ay, self.yazilar, self.cikti, self.surum = ay, yazilar, cikti, surum
        self.url = ay["site_url"].rstrip("/") + "/"
        self.base = urlparse(self.url).path
        sayac = {}
        for y in yazilar:
            sayac.setdefault(y["kat"], [y["seri"], 0])[1] += 1
        sira = list(ay.get("kategoriler", {}).keys())
        self.kategoriler = sorted(sayac.items(), key=lambda kv: (sira.index(kv[1][0]) if kv[1][0] in sira else 99, -kv[1][1]))

    def yol(self, p=""):
        return self.base + p

    def tam(self, p=""):
        return self.url + p

    def yaz(self, p, icerik):
        f = self.cikti / p
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(icerik, encoding="utf-8")

    def sayfa(self, *, yol, baslik, aciklama, govde, gorsel=None, tur="website", ek_bas="", sema=(), aktif="", robots="index,follow,max-image-preview:large"):
        ay = self.ay
        kanonik = self.tam(yol)
        gorsel = gorsel or (self.yazilar[0]["kapak"] if self.yazilar else None)
        nav = "".join(
            f'<a href="{self.yol("kategori/" + k + "/")}"{" aria-current=page" if aktif == k else ""}>{e(ad)}</a>' for k, (ad, n) in self.kategoriler
        )
        return f"""<!doctype html>
<html lang="{ay["dil"]}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(baslik)}</title>
<meta name="description" content="{e(aciklama)}">
<meta name="robots" content="{robots}">
<link rel="canonical" href="{e(kanonik)}">
<meta name="author" content="{e(ay["yazar"]["ad"])}">
<meta property="og:site_name" content="{e(ay["site_adi"])}">
<meta property="og:locale" content="tr_TR">
<meta property="og:type" content="{tur}">
<meta property="og:title" content="{e(baslik)}">
<meta property="og:description" content="{e(aciklama)}">
<meta property="og:url" content="{e(kanonik)}">
{f'<meta property="og:image" content="{e(gorsel)}"><meta name="twitter:card" content="summary_large_image">' if gorsel else '<meta name="twitter:card" content="summary">'}
{f'<meta name="google-site-verification" content="{e(ay["google_dogrulama"])}">' if ay.get("google_dogrulama") else ""}
<meta name="theme-color" content="#ffffff">
<link rel="alternate" type="application/rss+xml" title="{e(ay["site_adi"])}" href="{self.tam("feed.xml")}">
<link rel="preload" href="{self.yol("site/font/inter-SemiBold.woff2")}" as="font" type="font/woff2" crossorigin>
<link rel="preconnect" href="{e(ay["veri_url"].split("/", 3)[0] + "//" + urlparse(ay["veri_url"]).netloc)}">
<link rel="stylesheet" href="{self.yol("site/stil.css")}?v={self.surum}">
<link rel="icon" href="{self.yol("site/img/favicon.svg")}" type="image/svg+xml">
<link rel="icon" href="{self.yol("site/img/favicon-32.png")}" sizes="32x32" type="image/png">
<link rel="apple-touch-icon" href="{self.yol("site/img/apple-touch-icon.png")}">
{ek_bas}{"".join(jsonld(s) for s in sema)}
</head>
<body>
<a class="atla" href="#ana">İçeriğe geç</a>
<header class="ust"><div class="kap">
  <a class="logo" href="{self.yol()}">{e(ay["kisa_ad"])} <span>· {e(ay.get("site_turu", "Blog"))}</span></a>
  <nav class="menu" aria-label="Site"><a href="{self.yol("hakkimda/")}"{" aria-current=page" if aktif == "hakkimda" else ""}>Hakkımda</a><a class="ig" href="{e(ay["yazar"]["instagram"])}" target="_blank" rel="noopener me">Instagram</a></nav>
</div>
<nav class="kategoriler" aria-label="Kategoriler"><div class="kap"><a href="{self.yol()}"{" aria-current=page" if aktif == "anasayfa" else ""}>Son yazılar</a>{nav}</div></nav>
</header>
<main id="ana" class="kap">
{govde}
</main>
<footer><div class="kap">
  <p><b>{e(ay["site_adi"])}</b> · {e(ay["slogan"])}</p>
  <p><a href="{self.yol("hakkimda/")}">Hakkımda</a> · <a href="{self.tam("feed.xml")}">RSS</a> · <a href="{e(ay["yazar"]["instagram"])}" rel="noopener me">Instagram</a></p>
  <p>© {datetime.now(TR).year} {e(ay["yazar"]["ad"])} · Harita verisi © OpenStreetMap katkıcıları, OpenFreeMap</p>
</div></footer>
</body>
</html>
"""

    # ----- parçalar -----
    def kart(self, y, buyuk=False):
        t = f'<time datetime="{y["tarih"].isoformat()}">{tarih_tr(y["tarih"])}</time>' if y["tarih"] else ""
        g = y["kapak"] if buyuk else y["kucuk"]
        w, h = (POST_W, POST_H) if buyuk else (KUCUK_W, KUCUK_H)
        img = f'<img src="{e(g)}" width="{w}" height="{h}" alt="{e(y["baslik"])}" {"fetchpriority=high" if buyuk else "loading=lazy"} decoding="async">' if g else ""
        return f"""<article class="kart{" buyuk" if buyuk else ""}">
  <a class="gor" href="{self.yol("blog/" + y["slug"] + "/")}" tabindex="-1" aria-hidden="true">{img}{'<span class="rozet">Harita</span>' if y["v"].get("harita") else ""}</a>
  <div class="metin">
    <p class="ust-bilgi"><a href="{self.yol("kategori/" + y["kat"] + "/")}">{e(y["seri"])}</a>{'<span class="tarih"> · ' + t + '</span>' if t else ""}</p>
    <h{2 if buyuk else 3}><a href="{self.yol("blog/" + y["slug"] + "/")}">{e(y["baslik"])}</a></h{2 if buyuk else 3}>
    <p class="ozet">{e(ozet(y))}</p>
    <p class="konum">{e(y["v"].get("konum", ""))}</p>
  </div>
</article>"""

    def izgara(self, liste):
        return '<div class="izgara">' + "".join(self.kart(y) for y in liste) + "</div>" if liste else '<p class="bos">Bu kategoride henüz yazı yok.</p>'

    def kirinti(self, ogeler):
        """ogeler: [(ad, yol)] — son öğe geçerli sayfa"""
        h = '<nav class="kirinti" aria-label="Konum"><ol>' + "".join(
            f'<li><a href="{self.yol(p)}">{e(a)}</a></li>' if i < len(ogeler) - 1 else f'<li aria-current="page">{e(a)}</li>' for i, (a, p) in enumerate(ogeler)
        ) + "</ol></nav>"
        s = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": a, "item": self.tam(p)} for i, (a, p) in enumerate(ogeler)]}
        return h, s

    def cta(self):
        ay = self.ay
        return f"""<aside class="cta"><b>Daha fazla rota için {e(ay["yazar"]["ad"])}'ı takip et</b><p>Kısa videolar ve yeni haritalar önce Instagram'da.</p>
      <a class="btn" href="{e(ay["yazar"]["instagram"])}" target="_blank" rel="noopener">Instagram'da takip et</a></aside>"""

    def kisi(self):
        ay = self.ay
        return {"@type": "Person", "@id": self.tam("hakkimda/#kisi"), "name": ay["yazar"]["ad"], "jobTitle": ay["yazar"]["unvan"],
                "alternateName": ay["yazar"].get("diger_adlar", []), "url": self.tam("hakkimda/"), "image": self.tam(ay["yazar"]["foto"]), "sameAs": [ay["yazar"]["instagram"]]}

    def blog_sema(self):
        return {"@type": "Blog", "@id": self.tam("#blog"), "name": self.ay["site_adi"], "url": self.url, "inLanguage": "tr-TR",
                "description": self.ay["aciklama"], "author": {"@id": self.tam("hakkimda/#kisi")}, "publisher": {"@id": self.tam("hakkimda/#kisi")}}

    # ----- sayfalar -----
    def anasayfa(self):
        ay, Y = self.ay, self.yazilar
        govde = f"""<section class="giris">
  <p class="k">{e(ay["slogan"])}</p>
  <h1>{e(ay["site_adi"])}</h1>
  <p class="alt">{e(ay["aciklama"])}</p>
</section>
{self.kart(Y[0], buyuk=True) if Y else ""}
<section aria-labelledby="son"><h2 id="son" class="bolum">Son yazılar</h2>{self.izgara(Y[1:])}</section>"""
        sema = [{"@context": "https://schema.org", "@graph": [
            {"@type": "WebSite", "@id": self.tam("#site"), "name": ay["site_adi"], "url": self.url, "inLanguage": "tr-TR", "publisher": {"@id": self.tam("hakkimda/#kisi")}},
            self.blog_sema() | {"blogPost": [{"@type": "BlogPosting", "headline": y["baslik"], "url": self.tam("blog/" + y["slug"] + "/"),
                                                **({"datePublished": y["tarih"].isoformat()} if y["tarih"] else {})} for y in Y[:20]]},
            self.kisi()]}]
        self.yaz("index.html", self.sayfa(yol="", baslik=f'{ay["site_adi"]} · {ay["slogan"]}', aciklama=ay["aciklama"], govde=govde, sema=sema, aktif="anasayfa"))

    def kategori(self, k, ad):
        liste = [y for y in self.yazilar if y["kat"] == k]
        acik = self.ay.get("kategoriler", {}).get(ad) or f"{ad} yazıları."
        krt, ks = self.kirinti([("Ana sayfa", ""), (ad, f"kategori/{k}/")])
        govde = f"""{krt}<section class="giris kucuk"><p class="k">Kategori</p><h1>{e(ad)}</h1><p class="alt">{e(acik)}</p></section>{self.izgara(liste)}"""
        sema = [ks, {"@context": "https://schema.org", "@type": "CollectionPage", "name": ad, "url": self.tam(f"kategori/{k}/"), "isPartOf": {"@id": self.tam("#blog")},
                     "mainEntity": {"@type": "ItemList", "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": self.tam("blog/" + y["slug"] + "/")} for i, y in enumerate(liste)]}}]
        self.yaz(f"kategori/{k}/index.html", self.sayfa(yol=f"kategori/{k}/", baslik=f'{ad} · {self.ay["site_adi"]}', aciklama=kisalt(acik + " " + self.ay["aciklama"], 158), govde=govde, sema=sema, aktif=k))

    def hakkimda(self):
        ay = self.ay
        krt, ks = self.kirinti([("Ana sayfa", ""), ("Hakkımda", "hakkimda/")])
        govde = f"""{krt}<section class="hakkimda">
  <img class="portre" src="{self.yol(ay["yazar"]["foto"])}" width="800" height="986" alt="{e(ay["yazar"]["ad"])}" fetchpriority="high">
  <div>
    <p class="k">{e(ay["yazar"]["unvan"])}</p>
    <h1>Hakkımda</h1>
    <div class="yazi">{"".join(f"<p>{e(p)}</p>" for p in ay["hakkimda"])}</div>
    <a class="btn" href="{e(ay["yazar"]["instagram"])}" target="_blank" rel="noopener me">Instagram'da takip et</a>
  </div>
</section>
<section aria-labelledby="son"><h2 id="son" class="bolum">Son yazılar</h2>{self.izgara(self.yazilar[:6])}</section>"""
        sema = [ks, {"@context": "https://schema.org", "@type": "AboutPage", "url": self.tam("hakkimda/"), "name": "Hakkımda", "inLanguage": "tr-TR",
                     "mainEntity": self.kisi()}]
        self.yaz("hakkimda/index.html", self.sayfa(yol="hakkimda/", baslik=f'Hakkımda · {ay["yazar"]["ad"]}, {ay["yazar"]["unvan"].lower()}',
                                                   aciklama=kisalt(" ".join(ay["hakkimda"][:2]), 158), govde=govde, gorsel=self.tam(ay["yazar"]["foto"]),
                                                   tur="profile", sema=sema, aktif="hakkimda"))

    def yazi(self, y):
        ay, v, slug = self.ay, y["v"], y["slug"]
        yol = f"blog/{slug}/"
        H = v.get("harita")
        acik = aciklama(y)
        if y.get("kendi"):
            return self.kendi_yazi(y, yol, acik)

        # medya
        if y["slaytlar"]:
            medya = '<div class="serit">' + "".join(
                f'<img src="{e(s)}" width="{POST_W}" height="{POST_H}" alt="{e(y["baslik"])} · {i + 1}. görsel" {"fetchpriority=high" if i == 0 else "loading=lazy"} decoding="async">'
                for i, s in enumerate(y["slaytlar"])) + "</div>"
        elif y["video"]:
            medya = f'<video controls playsinline preload="none" poster="{e(y["kapak"])}" src="{e(y["video"])}" width="1080" height="1920" aria-label="{e(y["baslik"])} videosu"></video>'
        elif y["kapak"]:
            medya = f'<img src="{e(y["kapak"])}" width="{POST_W}" height="{POST_H}" alt="{e(y["baslik"])}" fetchpriority="high">'
        else:
            medya = ""

        # harita
        harita = ""
        ek_bas = ""
        if H and H.get("duraklar"):
            D = H["duraklar"]
            sehir = "" if H.get("cikis") else ", " + (H.get("sehir") or "")
            renk = lambda s: (H.get("kategoriler", {}).get(s.get("kat"), {}) or {}).get("renk", "#FF453A")
            gmaps = lambda q: "https://www.google.com/maps/search/?api=1&query=" + quote(q)
            tumu = ""
            if not H.get("cikis") and len(D) > 1:
                k = lambda s: f'{s["konum"][1]},{s["konum"][0]}'
                ara = "&waypoints=" + "%7C".join(k(s) for s in D[1:-1]) if len(D) > 2 else ""
                tumu = f'<a class="btn" target="_blank" rel="noopener" href="https://www.google.com/maps/dir/?api=1&travelmode=walking&origin={k(D[0])}&destination={k(D[-1])}{ara}">Tüm rotayı Google Haritalar\'da aç ↗</a>'
            veri = {"duraklar": [{"ad": s["ad"], "konum": s["konum"], "renk": renk(s)} for s in D], "cikis": H.get("cikis")}
            harita = f"""<section aria-labelledby="duraklar-b">
<div id="harita" role="img" aria-label="{e(y["baslik"])} haritası"></div>
<script type="application/json" id="harita-veri">{json.dumps(veri, ensure_ascii=False).replace("</", "<\\/")}</script>
{tumu}
<h2 id="duraklar-b">{len(D)} durak</h2>
<ol class="duraklar">{"".join(f'''<li><span class="no" style="background:{e(renk(s))}">{i + 1}</span>
<div><h3 class="dad">{e(s["ad"])}</h3>{f'<span class="det">{e(s["etiket"])}</span>' if s.get("etiket") else ""}<p class="dmet">{e(s.get("metin", ""))}</p></div>
<a class="git" target="_blank" rel="noopener" href="{e(gmaps(s["ad"] + sehir))}">Haritada aç ↗</a></li>''' for i, s in enumerate(D))}</ol>
</section>"""
            ek_bas = f'<link rel="preload" href="{self.yol("site/vendor/maplibre-gl.css")}" as="style">'

        # gövde
        parcalar = []
        for t, m in paragraflar(v):
            if t == "h":
                parcalar.append(f"<h2>{e(m)}</h2>")
            elif t in ("ol", "ul"):
                parcalar.append(f"<{t}>" + "".join(f"<li>{e(x)}</li>" for x in m) + f"</{t}>")
            else:
                parcalar.append("<p>" + e(m).replace("\n", "<br>") + "</p>")
        if v.get("soru"):
            parcalar.append(f'<p class="soru">{e(v["soru"])}</p>')

        ilgili = [x for x in self.yazilar if x["kat"] == y["kat"] and x is not y][:3]
        ilgili += [x for x in self.yazilar if x is not y and x not in ilgili][: 3 - len(ilgili)]

        krt, ks = self.kirinti([("Ana sayfa", ""), (y["seri"], f'kategori/{y["kat"]}/'), (y["baslik"], yol)])
        t = y["tarih"]
        etiketler = re.findall(r"#(\w+)", v.get("ilk_yorum") or "")
        govde = f"""{krt}
<article class="yazi-sayfa">
<header class="rbas">
  <p class="k"><a href="{self.yol("kategori/" + y["kat"] + "/")}">{e(y["seri"])}</a>{" · " + e(v["konum"]) if v.get("konum") else ""}</p>
  <h1>{e(y["baslik"])}</h1>
  {f'<p class="alt">{e(v["alt_baslik"])}</p>' if v.get("alt_baslik") else ""}
  <p class="imza"><img src="{self.yol(ay["yazar"]["foto"])}" width="36" height="36" alt="" loading="lazy"><span><a href="{self.yol("hakkimda/")}" rel="author">{e(ay["yazar"]["ad"])}</a>{f' · <time datetime="{t.isoformat()}">{tarih_tr(t)}</time>' if t else ""}</span></p>
</header>
<div class="duzen">
  <div class="vid">{medya}</div>
  <div>
    {harita}
    <div class="yazi">{"".join(parcalar)}</div>
    {f'<p class="kredi">{e(v["fotograf_kredisi"])}</p>' if v.get("fotograf_kredisi") else ""}
    {self.cta()}
  </div>
</div>
</article>
{f'<section aria-labelledby="ilgili"><h2 id="ilgili" class="bolum">Bunlar da ilgini çekebilir</h2>{self.izgara(ilgili)}</section>' if ilgili else ""}
{f'<script src="{self.yol("site/harita.js")}?v={self.surum}" defer></script>' if harita else ""}"""

        makale = self.makale_sema(y, yol, acik)
        if etiketler:
            makale["keywords"] = ", ".join(etiketler)
        if y["video"] and t:
            makale["video"] = {"@type": "VideoObject", "name": y["baslik"], "description": acik, "thumbnailUrl": [y["kapak"]] if y["kapak"] else [],
                               "uploadDate": t.isoformat(), "contentUrl": y["video"], "embedUrl": self.tam(yol)}
        ek_meta = (f'<meta property="article:published_time" content="{t.isoformat()}">' if t else "") + f'<meta property="article:section" content="{e(y["seri"])}">' + \
                  "".join(f'<meta property="article:tag" content="{e(x)}">' for x in etiketler[:6]) + ek_bas
        baslik = f'{y["baslik"]} · {v["konum"]}' if v.get("konum") and v["konum"].split(",")[0].lower() not in y["baslik"].lower() else y["baslik"]
        self.yaz(yol + "index.html", self.sayfa(yol=yol, baslik=f"{baslik} | {ay['kisa_ad']}", aciklama=acik, govde=govde, gorsel=y["kapak"], tur="article",
                                               ek_bas=ek_meta, sema=[ks, makale], aktif=y["kat"]))

    def makale_sema(self, y, yol, acik):
        t = y["tarih"]
        m = {"@context": "https://schema.org", "@type": "BlogPosting", "@id": self.tam(yol + "#yazi"), "mainEntityOfPage": self.tam(yol),
             "headline": kisalt(y["baslik"], 110), "description": acik, "inLanguage": "tr-TR", "articleSection": y["seri"],
             "author": self.kisi(), "publisher": {"@id": self.tam("hakkimda/#kisi")}, "isPartOf": {"@id": self.tam("#blog")}}
        if y["kapak"]:
            m["image"] = [y["kapak"]]
        if t:
            m["datePublished"] = m["dateModified"] = t.isoformat()
        if y["v"].get("konum"):
            m["contentLocation"] = {"@type": "Place", "name": y["v"]["konum"]}
        return m

    def kendi_yazi(self, y, yol, acik):
        ay, k, t = self.ay, y["kendi"], y["tarih"]
        krt, ks = self.kirinti([("Ana sayfa", ""), (y["seri"], f'kategori/{y["kat"]}/'), (y["baslik"], yol)])
        govde_html = markdown_html(ay, k.get("govde"))
        kelime = len(re.sub(r"<[^>]+>", " ", govde_html).split())
        ilgili = [x for x in self.yazilar if x["kat"] == y["kat"] and x is not y][:3]
        ilgili += [x for x in self.yazilar if x is not y and x not in ilgili][: 3 - len(ilgili)]
        etiketler = [x for x in (k.get("etiketler") or []) if x]
        govde = f"""{krt}
<article class="makale">
<header class="rbas">
  <p class="k"><a href="{self.yol("kategori/" + y["kat"] + "/")}">{e(y["seri"])}</a>{" · " + e(k["konum"]) if k.get("konum") else ""}</p>
  <h1>{e(y["baslik"])}</h1>
  {f'<p class="alt">{e(k["ozet"])}</p>' if k.get("ozet") else ""}
  <p class="imza"><img src="{self.yol(ay["yazar"]["foto"])}" width="36" height="36" alt="" loading="lazy"><span><a href="{self.yol("hakkimda/")}" rel="author">{e(ay["yazar"]["ad"])}</a> · <time datetime="{t.isoformat()}">{tarih_tr(t)}</time> · {max(1, round(kelime / 200))} dk okuma</span></p>
</header>
{f'<figure class="kapak"><img src="{e(y["kapak"])}" alt="{e(k.get("kapak_alt") or y["baslik"])}" fetchpriority="high"></figure>' if y["kapak"] else ""}
<div class="yazi">{govde_html}</div>
{self.cta()}
</article>
{f'<section aria-labelledby="ilgili"><h2 id="ilgili" class="bolum">Bunlar da ilgini çekebilir</h2>{self.izgara(ilgili)}</section>' if ilgili else ""}"""
        m = self.makale_sema(y, yol, acik) | {"wordCount": kelime}
        if etiketler:
            m["keywords"] = ", ".join(etiketler)
        ek = f'<meta property="article:published_time" content="{t.isoformat()}"><meta property="article:section" content="{e(y["seri"])}">' + "".join(f'<meta property="article:tag" content="{e(x)}">' for x in etiketler[:6])
        self.yaz(yol + "index.html", self.sayfa(yol=yol, baslik=f"{y['baslik']} | {ay['kisa_ad']}", aciklama=acik, govde=govde, gorsel=y["kapak"], tur="article",
                                               ek_bas=ek, sema=[ks, m], aktif=y["kat"]))

    def ekler(self, simdi):
        ay, Y = self.ay, self.yazilar
        # eski rota.html?r=<slug> bağlantıları
        self.yaz("rota.html", f"""<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="robots" content="noindex"><title>Yönlendiriliyor…</title>
<script>var r=new URLSearchParams(location.search).get('r');location.replace('{self.yol()}'+(r&&/^[a-z0-9-]+$/.test(r)?'blog/'+r+'/':''));</script>
</head><body><a href="{self.yol()}">{e(ay["site_adi"])}</a></body></html>
""")
        self.yaz("404.html", self.sayfa(yol="404.html", baslik=f"Sayfa bulunamadı · {ay['site_adi']}", aciklama=ay["aciklama"], robots="noindex",
                                        govde=f'<section class="giris kucuk"><p class="k">404</p><h1>Bu sayfa bulunamadı</h1><p class="alt">Aradığın yazı taşınmış ya da henüz yayınlanmamış olabilir.</p><a class="btn" href="{self.yol()}">Son yazılara dön</a></section>{self.izgara(Y[:6])}'))
        self.yaz("robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {self.tam('sitemap.xml')}\nSitemap: {self.tam('news-sitemap.xml')}\n")

        def tarihx(d):
            return d.isoformat() if d else None
        en_yeni = next((y["tarih"] for y in Y if y["tarih"]), None)
        urller = [("", en_yeni, "daily", "1.0"), ("hakkimda/", None, "monthly", "0.5")]
        urller += [(f"kategori/{k}/", next((y["tarih"] for y in Y if y["kat"] == k and y["tarih"]), None), "weekly", "0.6") for k, _ in self.kategoriler]
        urller += [(f"blog/{y['slug']}/", y["tarih"], "monthly", "0.8") for y in Y]
        sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">']
        gorsel = {f"blog/{y['slug']}/": y["kapak"] for y in Y if y["kapak"]}
        for p, d, cf, pr in urller:
            sm.append(f"<url><loc>{e(self.tam(p))}</loc>" + (f"<lastmod>{tarihx(d)}</lastmod>" if d else "") + f"<changefreq>{cf}</changefreq><priority>{pr}</priority>"
                      + (f"<image:image><image:loc>{e(gorsel[p])}</image:loc></image:image>" if p in gorsel else "") + "</url>")
        sm.append("</urlset>")
        self.yaz("sitemap.xml", "\n".join(sm) + "\n")

        # Google News site haritası: son 2 günün yazıları
        yeni = [y for y in Y if y["tarih"] and simdi - y["tarih"] <= timedelta(days=2)]
        ns = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">']
        for y in yeni:
            ns.append(f"<url><loc>{e(self.tam('blog/' + y['slug'] + '/'))}</loc><news:news><news:publication><news:name>{e(ay['site_adi'])}</news:name><news:language>tr</news:language></news:publication>"
                      f"<news:publication_date>{y['tarih'].isoformat()}</news:publication_date><news:title>{e(y['baslik'])}</news:title></news:news></url>")
        ns.append("</urlset>")
        self.yaz("news-sitemap.xml", "\n".join(ns) + "\n")

        # RSS
        ogeler = []
        for y in Y[:30]:
            link = self.tam("blog/" + y["slug"] + "/")
            ogeler.append(f"<item><title>{e(y['baslik'])}</title><link>{e(link)}</link><guid isPermaLink=\"true\">{e(link)}</guid>"
                          + (f"<pubDate>{format_datetime(y['tarih'])}</pubDate>" if y["tarih"] else "")
                          + f"<category>{e(y['seri'])}</category><description>{e(aciklama(y))}</description>"
                          + (f'<enclosure url="{e(y["kapak"])}" type="image/jpeg" length="0"/>' if y["kapak"] else "") + "</item>")
        self.yaz("feed.xml", f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>
<title>{e(ay['site_adi'])}</title><link>{e(self.url)}</link><description>{e(ay['aciklama'])}</description><language>tr</language>
<atom:link href="{e(self.tam('feed.xml'))}" rel="self" type="application/rss+xml"/>
{f"<lastBuildDate>{format_datetime(en_yeni)}</lastBuildDate>" if en_yeni else ""}
{"".join(ogeler)}
</channel></rss>
""")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--veri", default=str(KOK.parent / "ugrkrakas-social"), help="ugrkrakas-social klasörü")
    a.add_argument("--cikti", default=str(KOK / "_site"))
    a.add_argument("--site-url", default=os.environ.get("SITE_URL"), help="ayarlar.json'daki site_url yerine (ör. yerel deneme)")
    g = a.parse_args()
    ay = json.loads((KOK / "uretici/ayarlar.json").read_text(encoding="utf-8"))
    if g.site_url:
        ay["site_url"] = g.site_url
    if os.environ.get("VERI_URL"):
        ay["veri_url"] = os.environ["VERI_URL"]
    simdi = datetime.strptime(os.environ["SIMDI"], "%Y-%m-%d %H:%M").replace(tzinfo=TR) if os.environ.get("SIMDI") else datetime.now(TR)

    veri, cikti = Path(g.veri), Path(g.cikti)
    yazilar = yazilari_oku(veri, ay, simdi)
    kendi = kendi_yazilari(ay, simdi)
    ayni = {y["slug"] for y in kendi}
    yazilar = sorted(kendi + [y for y in yazilar if y["slug"] not in ayni], key=lambda y: (y["tarih"] or datetime(2000, 1, 1, tzinfo=TR), y["slug"]), reverse=True)
    if not yazilar:
        sys.exit("Yayında yazı yok; site üretilmedi.")

    if cikti.exists():
        shutil.rmtree(cikti)
    shutil.copytree(KOK / "site", cikti / "site")
    (cikti / ".nojekyll").touch()
    shutil.copy(KOK / "site/favicon.ico", cikti / "favicon.ico")
    if (KOK / "yazilar/gorseller").exists():
        shutil.copytree(KOK / "yazilar/gorseller", cikti / "gorseller", ignore=shutil.ignore_patterns(".gitkeep"))
    shutil.copytree(KOK / "admin", cikti / "admin")
    surum = hashlib.sha1(b"".join((KOK / "site" / f).read_bytes() for f in ("stil.css", "harita.js"))).hexdigest()[:8]

    s = Site(ay, yazilar, cikti, surum)
    s.anasayfa()
    s.hakkimda()
    for k, (ad, _) in s.kategoriler:
        s.kategori(k, ad)
    for y in yazilar:
        s.yazi(y)
    s.ekler(simdi)
    print(f"{len(yazilar)} yazı, {len(s.kategoriler)} kategori -> {cikti}")


if __name__ == "__main__":
    main()
