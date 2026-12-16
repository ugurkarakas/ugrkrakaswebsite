#!/usr/bin/env python3
"""Uğur Karakaş · Seyahat Blogu üreticisi: arama motoruna uygun statik site.

  pip install -r uretici/gereksinimler.txt
  python3 uretici/olustur.py --veri ../ugrkrakas-social --cikti _site

İçerik iki kaynaktan gelir:
  1. ugrkrakas-social (Instagram içerikleri): takvim.csv, icerik/<slug>.json, site/ekstra.json ve dosya listesi.
     Görseller (post/, carousel/, site/kucuk/) veri klasöründe varsa sitenin kendi adresine (/medya/) kopyalanır;
     yoksa ve videolar için o deponun Pages adresi (ayarlar.json > veri_url) kullanılır.
     Bir içerik, takvimdeki paylaşım saati gelince (İstanbul) yayına girer; `taslak` olanlar hiç görünmez.
  2. Bu depodaki yazilar/<slug>.md (Pages CMS paneli). Görseller gorseller/ -> /gorseller/ (küçültülerek).
  3. Vize rehberi: ugrkrakas-social/site/vize/<slug>.json -> vize/<slug>/ (uretici/vize.py). Takvime bağlı değil.

Alan adı değişince yalnızca ayarlar.json > site_url değişir.
Test için saat: SIMDI="2026-12-02 21:00"; adres: --site-url http://127.0.0.1:8000/ ; veri: VERI_URL=...
"""
import argparse, csv, hashlib, html, json, os, re, shutil, subprocess, sys
from datetime import date, datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

KOK = Path(__file__).resolve().parent.parent
TR = timezone(timedelta(hours=3))  # Türkiye: yaz saati yok
SAAT = {"sabah": "10:00", "ogle": "13:00", "aksam": "20:00"}
AYLAR = "Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık".split()
POST = (1080, 1350)
KUCUK = (540, 675)
GORSEL_MAKS, KUCUK_MAKS = 1600, 600
ANASAYFA_ADET = 24
SWIPER_ADET = 5  # ana sayfanın başındaki kaydırmalı şeritteki yazı sayısı
ESKI = datetime(2000, 1, 1, tzinfo=TR)
GUN_RENK = ["#2E6A60", "#C27A12", "#B0404C", "#5C7A33", "#80507A", "#4C5896", "#A9442C"]

e = lambda s: html.escape(str(s or ""), quote=True)
tek = lambda s: re.sub(r"\s*\n\s*", " ", str(s or "")).strip()


def slugla(s):
    s = str(s).replace("İ", "i").replace("I", "ı").lower()
    for a, b in zip("çğıöşüâîûéèàáíóúñ", "cgiosuaiueeaaioun"):
        s = s.replace(a, b)
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def kisalt(s, n):
    s = tek(s)
    if len(s) <= n:
        return s
    return s[: n - 1].rsplit(" ", 1)[0].rstrip(",.:;—-") + "…"


def rota_linki(noktalar, en_fazla=10):
    """Duraklar ([boylam, enlem], sırayla) -> tümünü birleştiren Google Haritalar yol tarifi. Google ~10 noktadan fazlasını almıyor."""
    if len(noktalar) < 2:
        return ""
    if len(noktalar) > en_fazla:
        adim = (len(noktalar) - 1) / (en_fazla - 1)
        noktalar = [noktalar[round(i * adim)] for i in range(en_fazla)]
    k = lambda p: f"{p[1]},{p[0]}"
    u = "https://www.google.com/maps/dir/?api=1&travelmode=walking&origin=" + k(noktalar[0]) + "&destination=" + k(noktalar[-1])
    if len(noktalar) > 2:
        u += "&waypoints=" + "%7C".join(k(p) for p in noktalar[1:-1])
    return u


IKON_ROTA = '<svg viewBox="0 0 24 24" width="17" height="17" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" d="M6 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4ZM18 9a2 2 0 1 0 0-4 2 2 0 0 0 0 4ZM6 15V9a4 4 0 0 1 4-4h4M18 9v6a4 4 0 0 1-4 4h-4"/></svg>'


def sayfa_basligi(b, ad, maks=62):
    """Google ~60 karakterden sonrasını keser; sığmıyorsa site adını at, asıl başlık görünsün."""
    tam = f"{b} | {ad}"
    return tam if len(tam) <= maks else b


def tarih_tr(d):
    return f"{d.day} {AYLAR[d.month - 1]} {d.year}"


def jsonld(o):
    return '<script type="application/ld+json">' + json.dumps(o, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/") + "</script>"


def faq_sema(govde_html):
    """Yazı içindeki 'Sık sorulanlar' H2 bölümünden (H3 soru + altındaki metin) FAQPage şeması çıkarır."""
    m = re.search(r'<h2[^>]*>\s*[Ss][ıIiİ]k\s+[Ss]orul[^<]*</h2>(.*?)(?=<h2[^>]*>|\Z)', govde_html, re.S)
    if not m:
        return None
    temizle = lambda s: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()
    sorular = []
    for qm in re.finditer(r'<h3[^>]*>(.*?)</h3>((?:(?!<h[23][ >]).)*)', m.group(1), re.S):
        soru, cevap = temizle(qm.group(1)), temizle(qm.group(2))
        if soru and cevap:
            sorular.append({"@type": "Question", "name": soru, "acceptedAnswer": {"@type": "Answer", "text": cevap}})
    return {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": sorular} if sorular else None


def zaman(x):
    """Panelden gelen tarih (str/date/datetime) -> İstanbul saatli datetime"""
    if not x:
        return None
    if isinstance(x, datetime):
        t = x
    elif isinstance(x, date):
        t = datetime(x.year, x.month, x.day, 12)
    else:
        t = datetime.fromisoformat(str(x).strip().replace("Z", "+00:00"))
    return (t if t.tzinfo else t.replace(tzinfo=TR)).astimezone(TR)


def destinasyon(konum, ay):
    """'Paris, Fransa' -> 'Fransa'; 'Hindistan' -> 'Hindistan'; hariç tutulanlar -> None"""
    if not konum:
        return None
    d = str(konum).split(",")[-1].strip()
    return None if not d or d in ay.get("destinasyon_disi", []) else d


def konular_bul(ay, slug, v, seri, panel=None):
    """Yazının konu kategorileri. Öncelik: panelde seçilen > içerik JSON'undaki site.konu > ayarlar.konu_eslesme > seri'den tahmin."""
    gecerli = [k["ad"] for k in ay["konular"]]
    aday = panel or (v.get("site") or {}).get("konu") or ay.get("konu_eslesme", {}).get(slug) or [ay.get("seri_konu", {}).get(seri, "Gezi & Rota")]
    if isinstance(aday, str):
        aday = [aday]
    eski = {"Seyahat notları": "Gezi & Rota", "Rota": "Gezi & Rota", "Harita rehberi": "Gezi & Rota", "Deneyim rehberi": "Eğlence & Deneyim",
            "Pratik bilgi": "Pratik Bilgi", "Sokaktan": "Kültür & Tarih", "Belgesel": "Kültür & Tarih"}
    sonuc = []
    for k in aday:
        k = eski.get(k, k)
        if k in gecerli and k not in sonuc:
            sonuc.append(k)
    return sonuc or ["Gezi & Rota"]


def konu_alanlari(konular):
    return {"konular": konular, "konu": konular[0], "kat": slugla(konular[0]), "katlar": [slugla(k) for k in konular]}


# ---------- veri ----------

def dosya_listesi(veri):
    try:
        r = subprocess.run(["git", "-C", str(veri), "ls-tree", "-r", "--name-only", "HEAD"], capture_output=True, text=True, check=True)
        return set(r.stdout.split("\n"))
    except Exception:
        return {str(p.relative_to(veri)).replace(os.sep, "/") for p in veri.rglob("*") if p.is_file()}


def sosyal_yazilar(veri, ay, simdi, cikti=None):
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
                gorunur[s] = zaman(t)
    except FileNotFoundError:
        pass

    V = ay["veri_url"]

    def M(yol):
        """Görseli kendi alan adından ver (görsel arama, Discover ve hız için); dosya yoksa veri deposunun adresi."""
        kaynak = veri / yol
        if cikti is None or not kaynak.is_file():
            return V + yol
        hedef = cikti / "medya" / yol
        if not hedef.exists():
            hedef.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(kaynak, hedef)
        return ay["site_url"] + "medya/" + yol

    liste = []
    gizli = ay.get("gizli_icerik") or {}
    for slug, t in gorunur.items():
        if slug in gizli:
            continue  # sitede geçici olarak gösterilmiyor; eski adres _redirects ile hedefe yönleniyor
        p = veri / "icerik" / f"{slug}.json"
        if not p.exists():
            continue
        v = json.loads(p.read_text(encoding="utf-8"))
        if not v.get("baslik"):
            continue
        seri = v.get("seri") or "Rota"
        kapak = f"post/{slug}.jpg" if f"post/{slug}.jpg" in dosyalar else (f"carousel/{slug}/01.jpg" if f"carousel/{slug}/01.jpg" in dosyalar else None)
        kucuk = f"site/kucuk/{slug}.jpg" if f"site/kucuk/{slug}.jpg" in dosyalar else None
        liste.append({
            "slug": slug, "v": v, "tarih": t, "guncel": t, "seri": seri, **konu_alanlari(konular_bul(ay, slug, v, seri)), "baslik": tek(v["baslik"]),
            "seo_baslik": tek((v.get("site") or {}).get("seo_baslik")), "seo_aciklama": tek((v.get("site") or {}).get("seo_aciklama")),
            "ozet": v.get("alt_baslik") or "", "konum": v.get("konum") or "", "dest": destinasyon(v.get("konum"), ay),
            "kapak": M(kapak) if kapak else None, "kapak_wh": POST,
            "kucuk": M(kucuk) if kucuk else None, "kucuk_wh": KUCUK, "kapak_alt": tek(v["baslik"]),
            "video": V + f"reels/{slug}.mp4" if v.get("tur") == "reels" and f"reels/{slug}.mp4" in dosyalar else None,
            "slaytlar": [M(f) for f in sorted(x for x in dosyalar if re.fullmatch(rf"carousel/{re.escape(slug)}/\d+\.jpg", x))] if v.get("tur") == "carousel" else [],
            "etiketler": re.findall(r"#(\w+)", v.get("ilk_yorum") or ""), "kendi": None,
            "ek": (KOK / "ek" / f"{slug}.md").read_text(encoding="utf-8").strip() if (KOK / "ek" / f"{slug}.md").is_file() else "",
            "duraklar": [{"ad": s["ad"], "gun": None, "etiket": s.get("etiket", ""), "metin": s.get("metin", ""), "konum": s["konum"],
                          "renk": ((v["harita"].get("kategoriler") or {}).get(s.get("kat"), {}) or {}).get("renk", "#A9561A")}
                         for s in v["harita"]["duraklar"]] if v.get("harita") and v["harita"].get("duraklar") and not v["harita"].get("cikis") else [],
            "sehir": (v.get("harita") or {}).get("sehir") or (v.get("konum") or "").split(",")[0],
        })
    return liste


class Gorseller:
    """gorseller/ -> <cikti>/gorseller (en fazla 1600 px) + gorseller/k/ (kart için 600 px). Boyutları tutar."""

    def __init__(self, ay, cikti):
        self.ay, self.cikti, self.boyut = ay, cikti, {}
        kaynak = KOK / "gorseller"
        if not kaynak.exists():
            return
        try:
            from PIL import Image, ImageOps
        except ImportError:
            Image = None
        for f in sorted(kaynak.iterdir()):
            if not f.is_file() or f.name.startswith("."):
                continue
            hedef = cikti / "gorseller" / f.name
            hedef.parent.mkdir(parents=True, exist_ok=True)
            if Image is None or f.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
                shutil.copy(f, hedef)
                continue
            im = ImageOps.exif_transpose(Image.open(f))
            if f.suffix.lower() in (".jpg", ".jpeg"):
                im = im.convert("RGB")
            ayar = {"quality": 82, "optimize": True} | ({"progressive": True} if f.suffix.lower() in (".jpg", ".jpeg") else {})
            b = im.copy(); b.thumbnail((GORSEL_MAKS, GORSEL_MAKS * 2))
            b.save(hedef, **ayar)
            k = im.copy(); k.thumbnail((KUCUK_MAKS, KUCUK_MAKS * 2))
            (cikti / "gorseller/k").mkdir(exist_ok=True)
            k.save(cikti / "gorseller/k" / f.name, **ayar)
            self.boyut[f.name] = (b.size, k.size)

    def ad(self, yol):
        """'/gorseller/x.jpg' -> 'x.jpg'"""
        if not yol:
            return None
        m = re.search(r"gorseller/([^/?#]+)$", unquote(str(yol)))
        return m.group(1) if m else None

    def url(self, yol, kucuk=False):
        if not yol:
            return None
        if re.match(r"https?://", str(yol)):
            return yol
        a = self.ad(yol)
        return self.ay["site_url"] + ("gorseller/k/" if kucuk and a in self.boyut else "gorseller/") + quote(a or str(yol).lstrip("/"))


def taslak_yonlendirmeler():
    """yazilar/<slug>.md içinde taslak: true ve yonlendir: '/blog/...' olanlar için (slug, hedef) listesi."""
    import yaml
    sonuc = []
    for p in sorted((KOK / "yazilar").glob("*.md")):
        m = re.match(r"^---\s*\n(.*?)\n---", p.read_text(encoding="utf-8"), re.S)
        v = (yaml.safe_load(m.group(1)) or {}) if m else {}
        hedef = str(v.get("yonlendir") or "").strip()
        if v.get("taslak") and re.fullmatch(r"/[a-z0-9/_-]*", hedef):
            sonuc.append((p.stem, hedef))
    return sonuc


def kendi_yazilar(ay, simdi, gor):
    import yaml
    liste = []
    for p in sorted((KOK / "yazilar").glob("*.md")):
        m = re.match(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", p.read_text(encoding="utf-8"), re.S)
        if not m:
            print(f"uyarı: {p.name} ön bilgisi (front matter) yok, atlandı", file=sys.stderr)
            continue
        v = yaml.safe_load(m.group(1)) or {}
        v["body"] = m.group(2)
        if v.get("taslak") or not v.get("baslik"):
            continue
        try:
            t = zaman(v.get("tarih")) or datetime.fromtimestamp(p.stat().st_mtime, TR)
            g = zaman(v.get("guncellendi"))
        except ValueError:
            print(f"uyarı: {p.name} tarihi okunamadı, atlandı", file=sys.stderr)
            continue
        if t > simdi:
            continue  # ileri tarihli: zamanı gelince yayınlanır
        seri = v.get("tur") or "Seyahat notu"
        duraklar = []
        for d in v.get("duraklar") or []:
            try:
                gun = int(d.get("gun") or 0) or None
                duraklar.append({"ad": tek(d["ad"]), "gun": gun, "etiket": tek(d.get("etiket")) or (f"{gun}. gün" if gun else ""), "metin": tek(d.get("metin")),
                                 "konum": [float(d["boylam"]), float(d["enlem"])], "renk": GUN_RENK[(gun - 1) % len(GUN_RENK)] if gun else "#A9561A"})
            except (KeyError, TypeError, ValueError):
                print(f"uyarı: {p.name} durak okunamadı: {d}", file=sys.stderr)
        a = gor.ad(v.get("kapak"))
        bt = gor.boyut.get(a)
        liste.append({
            "slug": slugla(v.get("slug") or p.stem), "v": {}, "tarih": t, "guncel": max(t, g) if g else t, "seri": seri,
            **konu_alanlari(konular_bul(ay, p.stem, {}, seri, panel=[v.get("kategori")] + list(v.get("ek_kategoriler") or []) if v.get("kategori") else None)),
            "seo_baslik": tek(v.get("seo_baslik")), "seo_aciklama": tek(v.get("seo_aciklama")),
            "baslik": tek(v["baslik"]), "ozet": tek(v.get("ozet")), "konum": tek(v.get("konum")), "dest": destinasyon(v.get("konum"), ay),
            "kapak": gor.url(v.get("kapak")), "kapak_wh": bt[0] if bt else None,
            # isteğe bağlı "kart": kartlarda (4:5) gösterilecek ayrı görsel; yoksa kapak kırpılır
            "kucuk": gor.url(v.get("kart") or v.get("kapak"), kucuk=True),
            "kucuk_wh": (gor.boyut.get(gor.ad(v["kart"])) or [None, None])[1] if v.get("kart") else (bt[1] if bt else None),
            "kapak_alt": tek(v.get("kapak_alt")) or tek(v["baslik"]),
            "yazili": bool(v.get("kapak_yazili")),  # kapakta yazı var: üzerine başlık bindirilmez
            "video": None, "slaytlar": [], "etiketler": [str(x) for x in (v.get("etiketler") or []) if x], "kendi": v,
            "duraklar": duraklar, "sehir": tek(v.get("konum")).split(",")[0],
        })
    return liste


def paragraflar(v):
    """Instagram içeriğinin gövdesi: site.yazi varsa o, yoksa caption. [('h'|'p', metin) | ('ol'|'ul', [maddeler])]"""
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
    if y.get("seo_aciklama"):
        return kisalt(y["seo_aciklama"], 160)
    if y["kendi"]:
        return kisalt(y["ozet"] or y["baslik"], 158)
    ilk = ""
    for t, m in paragraflar(y["v"]):
        m = tek(m if isinstance(m, str) else " ".join(m))
        if t not in ("p", "ol", "ul") or len(m) < 25 or m.startswith("📍"):
            continue  # yalnızca konum satırı gibi kısa paragraflar açıklamayı boşa harcamasın
        ilk = (ilk + " " + m).strip()
        if len(ilk) >= 110:
            break
    s = y["ozet"].strip()
    if s and not s.endswith((".", "!", "?", ":")):
        s += "."
    return kisalt((s + " " + ilk).strip() or y["baslik"], 158)


def kart_ozet(y):
    if y["ozet"]:
        return kisalt(y["ozet"], 140)
    return kisalt(next((m for t, m in paragraflar(y["v"]) if t == "p"), ""), 140)


# ---------- site ----------

class Site:
    def __init__(self, ay, yazilar, cikti, surum, gor):
        self.ay, self.yazilar, self.cikti, self.surum, self.gor = ay, yazilar, cikti, surum, gor
        self.url = ay["site_url"]
        self.cf = bool(os.environ.get("CF_GORSEL"))
        self.base = urlparse(self.url).path
        self.konu = {slugla(k["ad"]): k for k in ay["konular"]}
        # "anasayfa": false olan kategoriler ana sayfada ve diğer yazıların sonsuz kaydırmasında görünmez
        self.gizli = {k for k, v in self.konu.items() if v.get("anasayfa") is False}
        sayac = {}
        for y in yazilar:
            for k in y["katlar"]:
                sayac[k] = sayac.get(k, 0) + 1
        self.kategoriler = [(k, [self.konu[k]["ad"], sayac[k]]) for k in self.konu if k in sayac]
        self.destinasyonlar = self._grupla("dest", "dest", [])
        self.sayfalar = []  # sitemap: (yol, lastmod, görsel, video)
        self.vize = None  # vize.Vize (veri varsa)

    def _grupla(self, anahtar, ad, sira):
        g = {}
        for y in self.yazilar:
            if y[anahtar]:
                k = slugla(y[anahtar])
                g.setdefault(k, [y[ad], 0])[1] += 1
        return sorted(g.items(), key=lambda kv: (sira.index(kv[1][0]) if kv[1][0] in sira else 99, -kv[1][1], kv[0]))

    def dest_yol(self, k, haric=None):
        """Ülke bağlantısı. Tek yazılı ülke sayfaları noindex olduğu için (ince içerik) onlara bağlantı verilmez:
        Google bu sayfaları bulup "noindex ile hariç tutuldu" diye raporlamasın. Onların yerine doğrudan o tek yazıya gidilir."""
        n = dict(self.destinasyonlar).get(k, [None, 0])[1]
        if n >= 2:
            return self.yol("destinasyon/" + k + "/")
        y = next((x for x in self.yazilar if x["dest"] and slugla(x["dest"]) == k), None)
        return self.yol("blog/" + y["slug"] + "/") if y and y is not haric else None

    dizinde = lambda self, k: dict(self.destinasyonlar).get(k, [None, 0])[1] >= 2

    renk = lambda self, k: self.konu.get(k, {}).get("renk", "#A9561A")
    yol = lambda self, p="": self.base + p
    tam = lambda self, p="": self.url + p

    def yaz(self, p, icerik):
        f = self.cikti / p
        f.parent.mkdir(parents=True, exist_ok=True)
        if str(p).endswith(".html"):
            # Arama dizinine girmesin: kırıntı, etiket çipleri, imza, bilgi kartları, içindekiler, paylaş, sonsuz kaydırma
            icerik = re.sub(r'<(nav|p|div|section|aside) class="((?:kirinti|cipler|imza|bkartlar|icindekiler|paylas|yan-vize|sonsuz|ilgili|onceki-sonraki)\b[^"]*)"',
                            r'<\1 class="\2" data-pagefind-ignore', icerik)
        if self.cf and str(p).endswith(".html"):
            icerik = self.cf_gorseller(icerik)
        f.write_text(icerik, encoding="utf-8")

    # ----- Cloudflare Images: format=auto (AVIF/WebP) + boyutlandırma -----
    CF_RESIM = re.compile(r"\.(jpe?g|png)$", re.I)

    def cf_adres(self, u, w):
        """Sitedeki bir görseli Cloudflare dönüşüm adresine çevirir; başka adresleri olduğu gibi bırakır."""
        u = html.unescape(u)
        if not u.startswith(self.url) or not self.CF_RESIM.search(u.split("?")[0]):
            return u
        return f"{self.url}cdn-cgi/image/format=auto,width={int(w)},quality=80,fit=scale-down,onerror=redirect/{u[len(self.url):]}"

    def cf_gorseller(self, h):
        """Kotayı korumak için görsel başına en fazla 2 sabit boyut: 640 ve 1200.
        fit=scale-down sayesinde küçük görselde de aynı adres kullanılır, yeni varyant oluşmaz."""
        K, B = 640, 1200
        def img(m):
            t = m.group(0)
            sm = re.search(r'\ssrc="([^"]+)"', t)
            if not sm or not sm.group(1).startswith(self.url):
                return t
            src = sm.group(1)
            wm = re.search(r'\swidth="(\d+)"', t)
            wa = int(wm.group(1)) if wm else B
            t = re.sub(r'\s(srcset|sizes)="[^"]*"', "", t)
            if "fetchpriority" in t:  # LCP: preload ile aynı tek adres
                return t.replace(f' src="{src}"', f' src="{e(self.cf_adres(src, B))}"', 1)
            if wa <= K:
                return t.replace(f' src="{src}"', f' src="{e(self.cf_adres(src, K))}"', 1)
            set_ = f"{e(self.cf_adres(src, K))} {K}w, {e(self.cf_adres(src, B))} {B}w"
            return t.replace(f' src="{src}"', f' src="{e(self.cf_adres(src, K))}" srcset="{set_}" sizes="auto, (max-width:760px) 100vw, 760px"', 1)
        h = re.sub(r"<img\s[^>]*>", img, h)
        h = re.sub(r'(<link rel="preload" as="image" href=")([^"]+)(")', lambda m: m.group(1) + e(self.cf_adres(m.group(2), B)) + m.group(3), h)
        h = re.sub(r'(poster=")([^"]+)(")', lambda m: m.group(1) + e(self.cf_adres(m.group(2), K)) + m.group(3), h)
        h = re.sub(r"(--poster:url\(')([^']+)('\))", lambda m: m.group(1) + e(self.cf_adres(m.group(2), K)) + m.group(3), h)
        return h

    # ----- iskelet -----
    def sayfa(self, *, yol, baslik, aciklama, govde, gorsel=None, gorsel_wh=None, gorsel_alt="", tur="website", ek_bas="", sema=(), aktif="",
              index=True, lcp=None, sitemap=None, tema=None):
        ay = self.ay
        kanonik = self.tam(yol)
        # izleme sayfaları yazının kopyası, ana sayfa ve arşiv yalnızca liste: aramada tekrar etmesinler
        pf_govde = index and not yol.endswith("/video/") and yol not in ("", "arsiv/")
        pf = self.pf_meta(yol, gorsel) if pf_govde else ""
        if not gorsel and self.yazilar:
            y0 = next((x for x in self.yazilar if self.acik(x)), self.yazilar[0])
            gorsel, gorsel_wh, gorsel_alt = y0["kapak"], y0["kapak_wh"], y0["kapak_alt"]
        if index and sitemap is not False:
            self.sayfalar.append((yol,) + (sitemap or (None, None, None)))
        nav = "".join(f'<a href="{self.yol("kategori/" + k + "/")}" style="--tema:{self.renk(k)}"{" aria-current=page" if aktif == k else ""}><i></i>{e(ad)}</a>' for k, (ad, n) in self.kategoriler)
        dg = ay.get("dogrulama", {})
        og_g = ""
        if gorsel:
            og_g = f'<meta property="og:image" content="{e(gorsel)}">' + (f'<meta property="og:image:width" content="{gorsel_wh[0]}"><meta property="og:image:height" content="{gorsel_wh[1]}">' if gorsel_wh else "") + \
                   f'<meta property="og:image:alt" content="{e(gorsel_alt or baslik)}"><meta name="twitter:card" content="summary_large_image">'
        else:
            og_g = '<meta name="twitter:card" content="summary">'
        return f"""<!doctype html>
<html lang="{ay["dil"]}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(baslik)}</title>
<meta name="description" content="{e(aciklama)}">
<meta name="robots" content="{"index,follow,max-image-preview:large,max-snippet:-1,max-video-preview:-1" if index else "noindex,follow"}">
<link rel="canonical" href="{e(kanonik)}">
<link rel="alternate" hreflang="tr" href="{e(kanonik)}"><link rel="alternate" hreflang="x-default" href="{e(kanonik)}">
<meta name="author" content="{e(ay["yazar"]["ad"])}">
<meta property="og:site_name" content="{e(ay["site_adi"])}">
<meta property="og:locale" content="tr_TR">
<meta property="og:type" content="{tur}">
<meta property="og:title" content="{e(baslik)}">
<meta property="og:description" content="{e(aciklama)}">
<meta property="og:url" content="{e(kanonik)}">
{og_g}
{f'<meta name="google-site-verification" content="{e(dg["google"])}">' if dg.get("google") else ""}{f'<meta name="msvalidate.01" content="{e(dg["bing"])}">' if dg.get("bing") else ""}{f'<meta name="yandex-verification" content="{e(dg["yandex"])}">' if dg.get("yandex") else ""}
<meta name="theme-color" content="#FFFFFF"><meta name="color-scheme" content="only light">{self.analitik_bas()}{self.reklam_bas()}
<link rel="alternate" type="application/rss+xml" title="{e(ay["site_adi"])}" href="{self.tam("feed.xml")}">
<link rel="alternate" type="application/feed+json" title="{e(ay["site_adi"])}" href="{self.tam("feed.json")}">
<link rel="preconnect" href="{e("https://" + urlparse(ay["veri_url"]).netloc)}">
<link rel="preload" href="{self.yol("site/font/inter-SemiBold.woff2")}" as="font" type="font/woff2" crossorigin>
<link rel="preload" href="{self.yol("site/font/literata-SemiBold.woff2")}" as="font" type="font/woff2" crossorigin>
{f'<link rel="preload" as="image" href="{e(lcp)}" fetchpriority="high">' if lcp else ""}
<link rel="stylesheet" href="{self.yol("site/stil.css")}?v={self.surum}">
<link rel="icon" href="{self.yol("site/img/favicon.svg")}" type="image/svg+xml">
<link rel="icon" href="{self.yol("site/img/favicon-32.png")}" sizes="32x32" type="image/png">
<link rel="apple-touch-icon" href="{self.yol("site/img/apple-touch-icon.png")}">
<link rel="manifest" href="{self.yol("site.webmanifest")}">
{ek_bas}{"".join(jsonld(s) for s in sema)}
</head>
<body{f' style="--tema:{tema}"' if tema else ""}>
<a class="atla" href="#ana">İçeriğe geç</a>
<header class="ust"><div class="kap">
  <a class="logo" href="{self.yol()}">{e(ay["kisa_ad"])} <span>· {e(ay.get("site_turu", "Blog"))}</span></a>
  <nav class="menu" aria-label="Site">{f'<a href="{self.yol("vize/")}"' + (" aria-current=page" if aktif == "vize" else "") + ">Vize</a>" if self.vize else ""}<a class="m-ulke" href="{self.yol("destinasyon/")}"{" aria-current=page" if aktif == "destinasyon" else ""}>Ülkeler</a><a href="{self.yol("hakkimda/")}"{" aria-current=page" if aktif == "hakkimda" else ""}>Hakkımda</a><a class="m-ara" href="{self.yol("ara/")}"{" aria-current=page" if aktif == "ara" else ""} aria-label="Sitede ara"><svg viewBox="0 0 24 24" aria-hidden="true" width="18" height="18"><circle cx="11" cy="11" r="7" fill="none" stroke="currentColor" stroke-width="2"/><path d="m20 20-3.5-3.5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg></a><a class="ig" href="{e(ay["yazar"]["instagram"])}" target="_blank" rel="noopener me" aria-label="Instagram"><svg viewBox="0 0 24 24" aria-hidden="true" width="18" height="18"><rect x="3" y="3" width="18" height="18" rx="5" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="12" cy="12" r="4" fill="none" stroke="currentColor" stroke-width="2"/><circle cx="17.3" cy="6.7" r="1.2" fill="currentColor"/></svg><span>Instagram</span></a></nav>
</div>
<nav class="kategoriler" aria-label="Kategoriler"><div class="kap"><a href="{self.yol()}"{" aria-current=page" if aktif == "anasayfa" else ""}>Son yazılar</a>{nav}<a href="{self.yol("arsiv/")}"{" aria-current=page" if aktif == "arsiv" else ""}>Arşiv</a></div></nav>
</header>
<main id="ana" class="kap"{" data-pagefind-body" if pf_govde else ""}>
{pf}{govde}
</main>
<footer><div class="kap">
  <p class="f-ad"><b>{e(ay["site_adi"])}</b> · {e(ay["slogan"])}</p>
  <nav aria-label="Alt menü"><a href="{self.yol("hakkimda/")}">Hakkımda</a><a href="{self.yol("destinasyon/")}">Ülkeler</a>{f'<a href="{self.yol("vize/")}">Vize rehberi</a>' if self.vize else ""}<a href="{self.yol("arsiv/")}">Arşiv</a><a href="{self.tam("feed.xml")}">RSS</a><a href="{self.tam("llms.txt")}">llms.txt</a><a href="{self.yol("gizlilik/")}">Gizlilik ve çerezler</a><a href="{self.yol("iletisim/")}">İletişim</a><a href="{e(ay["yazar"]["instagram"])}" rel="noopener me">Instagram</a></nav>
  <p>© {datetime.now(TR).year} {e(ay["yazar"]["ad"])} · Harita verisi © OpenStreetMap katkıcıları, OpenFreeMap</p>
</div></footer>
</body>
</html>
"""

    # ----- parçalar -----
    def resim(self, y, buyuk=False):
        if buyuk:
            src, wh = y["kapak"], y["kapak_wh"]
            set_ = f' srcset="{e(y["kucuk"])} {y["kucuk_wh"][0]}w, {e(y["kapak"])} {y["kapak_wh"][0]}w" sizes="(max-width:760px) 100vw, 46vw"' if y["kucuk"] and y["kucuk_wh"] and y["kapak_wh"] and y["kucuk"] != y["kapak"] else ""
            ek = 'fetchpriority="high"'
        else:
            src, wh = (y["kucuk"], y["kucuk_wh"]) if y["kucuk"] else (y["kapak"], y["kapak_wh"])
            set_, ek = "", 'loading="lazy"'
        if not src:
            return ""
        boy = f' width="{wh[0]}" height="{wh[1]}"' if wh else ""
        return f'<img src="{e(src)}"{set_}{boy} alt="{e(y["kapak_alt"])}" {ek} decoding="async">'

    def kart(self, y, buyuk=False):
        t = f'<time datetime="{y["tarih"].isoformat()}">{tarih_tr(y["tarih"])}</time>' if y["tarih"] else ""
        link = self.yol("blog/" + y["slug"] + "/")
        rozet = '<span class="rozet">Harita</span>' if y["v"].get("harita") else ('<span class="rozet">Video</span>' if y["video"] else "")
        h = "h2" if buyuk else "h3"
        return f"""<article class="kart{" buyuk" if buyuk else ""}" data-ulke="{e(slugla(y["dest"] or ""))}">
  <a class="gor" href="{link}" tabindex="-1" aria-hidden="true">{self.resim(y, buyuk)}{rozet}</a>
  <div class="metin">
    <p class="ust-bilgi"><a class="cip" style="--tema:{self.renk(y["kat"])}" href="{self.yol("kategori/" + y["kat"] + "/")}"><i></i>{e(y["konu"])}</a>{t}</p>
    <{h} class="baslik"><a href="{link}">{e(y["baslik"])}</a></{h}>
    <p class="ozet">{e(kart_ozet(y))}</p>
    {f'<p class="konum"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 22s7-6.2 7-12a7 7 0 1 0-14 0c0 5.8 7 12 7 12z"/><circle cx="12" cy="10" r="2.6"/></svg>{e(y["konum"])}</p>' if y["konum"] else ""}
  </div>
</article>"""

    def izgara(self, liste, bos="Burada henüz yazı yok."):
        return '<div class="izgara">' + "".join(self.kart(y) for y in liste) + "</div>" if liste else f'<p class="bos">{bos}</p>'

    def kirinti(self, ogeler):
        h = '<nav class="kirinti" aria-label="Sayfa konumu"><ol>' + "".join(
            f'<li><a href="{self.yol(p)}">{e(a)}</a></li>' if i < len(ogeler) - 1 else f'<li aria-current="page">{e(a)}</li>' for i, (a, p) in enumerate(ogeler)) + "</ol></nav>"
        s = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": a, "item": self.tam(p)} for i, (a, p) in enumerate(ogeler)]}
        return h, s

    def cta(self):
        ay = self.ay
        return f"""<aside class="cta"><b>Daha fazla rota için takip et</b><p>Kısa videolar ve yeni haritalar önce Instagram'da.</p>
      <a class="btn" href="{e(ay["yazar"]["instagram"])}" target="_blank" rel="noopener">Instagram'da takip et</a></aside>"""

    def yazar_kutusu(self):
        ay = self.ay
        return f"""<aside class="yazar" aria-label="Yazar">
  <img src="{self.yol(ay["yazar"]["foto"])}" width="88" height="88" alt="{e(ay["yazar"]["ad"])}" loading="lazy">
  <div><p class="k">Yazar</p><p class="yad"><a href="{self.yol("hakkimda/")}" rel="author">{e(ay["yazar"]["ad"])}</a></p><p>{e(ay["yazar"].get("bilgi", ay["yazar"]["unvan"]))}</p></div>
</aside>"""

    def kisi(self):
        ay = self.ay
        return {"@type": "Person", "@id": self.tam("hakkimda/#kisi"), "name": ay["yazar"]["ad"], "jobTitle": ay["yazar"]["unvan"],
                "description": ay["yazar"].get("bilgi", ""), "alternateName": ay["yazar"].get("diger_adlar", []), "url": self.tam("hakkimda/"),
                "image": {"@type": "ImageObject", "url": self.tam(ay["yazar"]["foto"]), "width": 800, "height": 986},
                "sameAs": ay["yazar"].get("sosyal") or [ay["yazar"]["instagram"]], "knowsAbout": ["Seyahat", "Yazılım"],
                **({"email": "mailto:" + ay["yazar"]["eposta"]} if ay["yazar"].get("eposta") else {})}

    def ilgili(self, y):
        aday = [x for x in self.yazilar if x is not y and set(x["katlar"]) & set(y["katlar"]) & self.gizli]
        aday += [x for x in self.yazilar if x is not y and y["dest"] and x["dest"] == y["dest"] and x not in aday]
        aday += [x for x in self.yazilar if x is not y and set(x["katlar"]) & set(y["katlar"]) and x not in aday]
        aday += [x for x in self.yazilar if x is not y and x not in aday]
        return aday[:3]

    def komsu(self, y):
        """Aynı ana kategorideki bir önceki (eski) ve bir sonraki (yeni) yazı."""
        ayni = [x for x in self.yazilar if y["kat"] in x["katlar"]]
        i = next((n for n, x in enumerate(ayni) if x is y), None)
        if i is None:
            return None, None
        sonraki = ayni[i - 1] if i > 0 else None
        onceki = ayni[i + 1] if i + 1 < len(ayni) else None
        return onceki, sonraki

    def komsu_nav(self, y):
        onceki, sonraki = self.komsu(y)
        if not onceki and not sonraki:
            return ""
        def oge(y2, sira, ok):
            if not y2:
                return "<span></span>"
            gor = self.resim(y2).replace(f' alt="{e(y2["kapak_alt"])}"', ' alt=""')
            gor = f'<span class="komsu-gor" aria-hidden="true">{gor}</span>' if gor else ""
            return f'<a class="komsu-link {ok}" href="{self.yol("blog/" + y2["slug"] + "/")}">{gor}<span class="komsu-metin"><span class="k">{sira}</span><b>{e(y2["baslik"])}</b></span></a>'
        return f"""<nav class="komsu" aria-label="Diğer yazılar">
  {oge(onceki, "← Önceki yazı", "onceki")}
  {oge(sonraki, "Sonraki yazı →", "sonraki")}
</nav>"""

    def paylas(self, y, yol):
        url, baslik = self.tam(yol), quote(y["baslik"])
        u = quote(url, safe="")
        return f"""<div class="paylas" aria-label="Paylaş">
  <span class="k">Paylaş</span>
  <span class="pay-grup">
  <a class="pay-ikon" href="https://wa.me/?text={baslik}%20{u}" target="_blank" rel="noopener" title="WhatsApp'ta paylaş" aria-label="WhatsApp'ta paylaş"><svg viewBox="0 0 24 24" aria-hidden="true" width="18" height="18"><path fill="currentColor" d="M12 2a10 10 0 0 0-8.6 15L2 22l5.2-1.4A10 10 0 1 0 12 2Zm0 18.2a8.1 8.1 0 0 1-4.1-1.1l-.3-.2-3 .8.8-2.9-.2-.3A8.2 8.2 0 1 1 12 20.2Zm4.5-6.1-1.7-.8c-.2-.1-.4-.1-.6.1s-.7.8-.8 1-.3.2-.6.1a6.7 6.7 0 0 1-2-1.2 7.4 7.4 0 0 1-1.4-1.7c-.1-.2 0-.4.1-.5l.4-.5.2-.3a.6.6 0 0 0 0-.5c-.1-.1-.6-1.5-.8-2s-.4-.4-.6-.4h-.5a1 1 0 0 0-.7.3 3 3 0 0 0-1 2.3 5.3 5.3 0 0 0 1.1 2.8 12 12 0 0 0 4.6 4c.6.3 1.1.4 1.5.6a3.6 3.6 0 0 0 1.6.1 2.7 2.7 0 0 0 1.8-1.3 2.2 2.2 0 0 0 .1-1.3c-.1-.1-.2-.2-.5-.3Z"/></svg></a>
  <a class="pay-ikon" href="https://t.me/share/url?url={u}&amp;text={baslik}" target="_blank" rel="noopener" title="Telegram'da paylaş" aria-label="Telegram'da paylaş"><svg viewBox="0 0 24 24" aria-hidden="true" width="18" height="18"><path fill="currentColor" d="m21.9 4.3-3.2 15.6c-.2 1.1-.9 1.3-1.8.8l-5-3.7-2.4 2.3c-.3.3-.5.5-1 .5l.3-5 9.3-8.4c.4-.4-.1-.6-.6-.2L7 13l-4.9-1.5c-1-.3-1.1-1 .2-1.5L20.5 3.1c.9-.3 1.7.2 1.4 1.2Z"/></svg></a>
  <a class="pay-ikon" href="https://twitter.com/intent/tweet?url={u}&amp;text={baslik}" target="_blank" rel="noopener" title="X'te paylaş" aria-label="X'te paylaş"><svg viewBox="0 0 24 24" aria-hidden="true" width="16" height="16"><path fill="currentColor" d="M18.3 2H21l-6.4 7.3L22.5 22h-6.8l-5.3-6.9L4.3 22H1.6l6.9-7.8L1 2h7l4.8 6.3L18.3 2Zm-1.2 18h1.9L7 4h-2l12.1 16Z"/></svg></a>
  <button type="button" class="pay-ikon paylas-kopya" data-url="{e(url)}" title="Bağlantıyı kopyala" aria-label="Bağlantıyı kopyala"><svg viewBox="0 0 24 24" aria-hidden="true" width="16" height="16"><path fill="none" stroke="currentColor" stroke-width="1.8" d="M9 7V5a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-2M7 9h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2Z"/></svg></button>
  </span>
</div>"""

    def okuma(self, kelime):
        return f"{max(1, round(kelime / 200))} dk okuma"

    # ----- sayfalar -----
    def acik(self, y):
        return y["kat"] not in self.gizli

    def anasayfa(self):
        ay, Y = self.ay, [y for y in self.yazilar if self.acik(y)]
        n = min(SWIPER_ADET, len(Y))
        govde = f"""{self.swiper(Y[:n])}
<section class="anasayfa-giris">
  <div><h1>{e(ay["site_adi"])} <span>· Seyahat blogu</span></h1>
  <p>Haritalı rotalar, deneyim rehberleri ve yoldan yazılar.</p></div>
  <a href="{self.yol("hakkimda/")}">Hakkımda →</a>
</section>
<section aria-labelledby="son"><h2 id="son" class="bolum">Son yazılar</h2>{self.izgara(Y[n:n + ANASAYFA_ADET])}
{f'<p class="hepsi"><a class="btn ikinci" href="{self.yol("arsiv/")}">Tüm yazılar ({len(Y)}) →</a></p>' if len(Y) > n + ANASAYFA_ADET else ""}</section>
{self.ulke_seridi()}
{self.vize.serit() if self.vize else ""}"""
        sema = [{"@context": "https://schema.org", "@graph": [
            {"@type": "WebSite", "@id": self.tam("#site"), "name": ay["site_adi"], "alternateName": f'{ay["site_adi"]} {ay.get("site_turu", "")}'.strip(),
             "url": self.url, "inLanguage": "tr-TR", "description": ay["aciklama"], "publisher": {"@id": self.tam("hakkimda/#kisi")},
             "potentialAction": {"@type": "SearchAction", "target": {"@type": "EntryPoint", "urlTemplate": self.tam("ara/") + "?q={search_term_string}"},
                                 "query-input": "required name=search_term_string"}},
            {"@type": "Blog", "@id": self.tam("#blog"), "name": ay["site_adi"], "url": self.url, "inLanguage": "tr-TR", "description": ay["aciklama"],
             "author": {"@id": self.tam("hakkimda/#kisi")}, "publisher": {"@id": self.tam("hakkimda/#kisi")},
             "blogPost": [{"@type": "BlogPosting", "@id": self.tam("blog/" + y["slug"] + "/#yazi"), "headline": kisalt(y["baslik"], 110), "url": self.tam("blog/" + y["slug"] + "/"),
                           **({"datePublished": y["tarih"].isoformat()} if y["tarih"] else {}), **({"image": y["kapak"]} if y["kapak"] else {})} for y in Y[:ANASAYFA_ADET]]},
            self.kisi()]}]
        y0 = Y[0]
        self.yaz("index.html", self.sayfa(yol="", baslik=f'{ay["site_adi"]} · {ay["slogan"]}', aciklama=ay["aciklama"], govde=govde, sema=sema, aktif="anasayfa",
                                          lcp=y0["kapak"] if not y0["kucuk_wh"] else None, sitemap=(Y[0]["guncel"], None, None)))

    def swiper(self, liste):
        """Ana sayfanın başındaki kaydırmalı yazı şeridi (CSS scroll-snap + küçük betik, kütüphane yok)."""
        if not liste:
            return ""
        def gorsel(y, i):
            src, wh = (y["kapak"], y["kapak_wh"]) if y["kapak"] else (y["kucuk"], y["kucuk_wh"])
            if not src:
                return ""
            set_ = f' srcset="{e(y["kucuk"])} {y["kucuk_wh"][0]}w, {e(y["kapak"])} {y["kapak_wh"][0]}w" sizes="(max-width:1180px) 100vw, 1180px"' \
                if y["kapak"] and y["kucuk"] and y["kucuk_wh"] and y["kapak_wh"] and y["kucuk"] != y["kapak"] else ""
            boy = f' width="{wh[0]}" height="{wh[1]}"' if wh else ""
            ek = 'fetchpriority="high"' if i == 0 else 'loading="lazy"'
            return f'<img src="{e(src)}"{set_}{boy} alt="{e(y["kapak_alt"])}" {ek} decoding="async">'
        slaytlar = []
        for i, y in enumerate(liste):
            link = self.yol("blog/" + y["slug"] + "/")
            t = f'<time datetime="{y["tarih"].isoformat()}">{tarih_tr(y["tarih"])}</time>' if y["tarih"] else ""
            h = "h2"
            # yazılı kapak: masaüstündeki bölünmüş kartta görsel gösterilir (üzerine yazı binmiyor), mobildeki kaplama düzende desenli zemin
            gor_html = ('<span class="sw-desen"></span>' + gorsel(y, i)) if y.get("yazili") else gorsel(y, i)
            slaytlar.append(f"""<article class="sw-slayt{" aktif" if i == 0 else ""}{" duz" if y.get("yazili") else ""}" role="group" aria-roledescription="slayt" aria-label="{i + 1} / {len(liste)}" style="--tema:{self.renk(y["kat"])}">
  <a class="sw-gor" href="{link}" tabindex="-1" aria-hidden="true">{gor_html}</a>
  <div class="sw-metin">
    <p class="ust-bilgi"><a class="cip" href="{self.yol("kategori/" + y["kat"] + "/")}"><i></i>{e(y["konu"])}</a>{t}</p>
    <{h} class="sw-baslik"><a href="{link}">{e(y["baslik"])}</a></{h}>
    <p class="sw-ozet">{e(kart_ozet(y))}</p>
    <p class="sw-alt">{f'<span class="sw-konum">{e(y["konum"])}</span>' if y["konum"] else ""}<a class="sw-oku" href="{link}" tabindex="-1">Yazıyı oku →</a></p>
  </div>
</article>""")
        kontrol = ""
        if len(liste) > 1:
            kontrol = ('<div class="sw-kontrol"><div class="sw-ilerleme">' + "".join(
                f'<button type="button" aria-label="{i + 1}. yazı: {e(y["baslik"])}"{" aria-current=true" if i == 0 else ""}><i></i></button>' for i, y in enumerate(liste)) +
                f'</div><div class="sw-sag"><span class="sw-sayac" aria-hidden="true"><b>01</b> / {len(liste):02d}</span>'
                '<button type="button" class="sw-ok" data-y="-1" aria-label="Önceki yazı"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m15 5-7 7 7 7"/></svg></button>'
                '<button type="button" class="sw-ok" data-y="1" aria-label="Sonraki yazı"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m9 5 7 7-7 7"/></svg></button></div></div>')
        betik = """<script>(function(){var s=document.querySelector('.swiper');if(!s)return;var iz=s.querySelector('.sw-iz'),sl=[].slice.call(iz.children),cb=[].slice.call(s.querySelectorAll('.sw-ilerleme button')),say=s.querySelector('.sw-sayac b'),n=sl.length,a=0;
if(n<2)return;var az=matchMedia('(prefers-reduced-motion: reduce)').matches;if(az)s.classList.add('sabit');
function merkez(el){return el.offsetLeft+el.offsetWidth/2-iz.clientWidth/2}
function isaret(i){if(i===a&&sl[a].classList.contains('aktif'))return;a=i;sl.forEach(function(x,j){x.classList.toggle('aktif',j===a)});
cb.forEach(function(b,j){b.classList.toggle('gecti',j<a);b.removeAttribute('aria-current')});void cb[a].offsetWidth;cb[a].setAttribute('aria-current','true');say.textContent=(a+1<10?'0':'')+(a+1)}
function git(i){i=(i+n)%n;iz.scrollTo({left:merkez(sl[i]),behavior:az?'auto':'smooth'});a=-1;isaret(i)}
var z;iz.addEventListener('scroll',function(){clearTimeout(z);z=setTimeout(function(){var m=iz.scrollLeft,en=0,f=1e9;sl.forEach(function(x,j){var d=Math.abs(merkez(x)-m);if(d<f){f=d;en=j}});isaret(en)},80)},{passive:true});
s.querySelectorAll('.sw-ok').forEach(function(b){b.addEventListener('click',function(){git(a+ +b.dataset.y)})});
cb.forEach(function(b,i){b.addEventListener('click',function(){git(i)});b.querySelector('i').addEventListener('animationend',function(){if(i===a&&!document.hidden)git(a+1)})});
sl.forEach(function(x,i){x.addEventListener('click',function(e){if(i!==a){e.preventDefault();git(i)}},true)});
iz.addEventListener('keydown',function(e){if(e.key==='ArrowRight'){e.preventDefault();git(a+1)}if(e.key==='ArrowLeft'){e.preventDefault();git(a-1)}});
function dur(d){s.classList.toggle('durdu',d)}
s.addEventListener('mouseenter',function(){dur(true)});s.addEventListener('mouseleave',function(){dur(false)});
s.addEventListener('focusin',function(){dur(true)});s.addEventListener('focusout',function(){dur(false)});
iz.addEventListener('touchstart',function(){dur(true)},{passive:true});iz.addEventListener('touchend',function(){setTimeout(function(){dur(false)},2500)},{passive:true});
iz.scrollLeft=merkez(sl[0]);sl[0].classList.add('aktif')})();</script>"""
        return (f'<section class="swiper" aria-roledescription="carousel" aria-label="Öne çıkan yazılar">'
                f'<div class="sw-iz" tabindex="0">{"".join(slaytlar)}</div>{kontrol}</section>{betik if len(liste) > 1 else ""}')

    def ulke_seridi(self):
        gorunur = {slugla(y["dest"]) for y in self.yazilar if y["dest"] and self.acik(y)}
        D = [(k, v) for k, v in self.destinasyonlar if k in gorunur]
        if not D:
            return ""
        return '<section aria-labelledby="ulkeler" class="ulke-serit"><h2 id="ulkeler" class="bolum">Ülkelere göre</h2><div class="ulkeler">' + "".join(
            f'<a href="{self.dest_yol(k)}">{e(ad)} <span>{n}</span></a>' for k, (ad, n) in D) + "</div></section>"

    def liste_sayfasi(self, *, yol, ust, baslik_h1, acik, liste, aktif, ad_kirinti, title, index=True, ek=""):
        krt, ks = self.kirinti([("Ana sayfa", ""), (ad_kirinti, yol)])
        govde = f"""{krt}<section class="giris kucuk"><p class="k">{e(ust)}</p><h1>{e(baslik_h1)}</h1><p class="alt">{e(acik)}</p></section>{ek}{self.izgara(liste)}"""
        sema = [ks, {"@context": "https://schema.org", "@type": "CollectionPage", "name": baslik_h1, "description": acik, "url": self.tam(yol), "inLanguage": "tr-TR",
                     "isPartOf": {"@id": self.tam("#site")}, "mainEntity": {"@type": "ItemList", "numberOfItems": len(liste), "itemListElement": [
                         {"@type": "ListItem", "position": i + 1, "url": self.tam("blog/" + y["slug"] + "/"), "name": y["baslik"]} for i, y in enumerate(liste)]}}]
        y0 = liste[0]
        self.yaz(yol + "index.html", self.sayfa(yol=yol, baslik=title, aciklama=kisalt(acik, 158), govde=govde, sema=sema, aktif=aktif, index=index,
                                                gorsel=y0["kapak"], gorsel_wh=y0["kapak_wh"], gorsel_alt=y0["kapak_alt"], sitemap=(y0["guncel"], None, None)))

    def kategori(self, k, ad):
        """Konu kategorisi sayfası: renkli giriş, sayılar, görsel mozaik, ülke filtresi, öne çıkan yazı, ızgara, haritalı yazılardaki duraklar."""
        ay, K = self.ay, self.konu[k]
        liste = [y for y in self.yazilar if k in y["katlar"]]
        yol = f"kategori/{k}/"
        renk = K["renk"]
        ulkeler = {}
        for y in liste:
            if y["dest"]:
                ulkeler.setdefault(slugla(y["dest"]), [y["dest"], 0])[1] += 1
        duraklar = []
        for y in liste:
            for s in y["duraklar"]:
                duraklar.append((s, y, y["sehir"]))
        mozaik = "".join(f'<a href="{self.yol("blog/" + y["slug"] + "/")}" tabindex="-1" aria-hidden="true">{self.resim(y)}</a>' for y in [x for x in liste if x["kucuk"] or x["kapak"]][:3])
        sayilar = f'<li><b>{len(liste)}</b> yazı</li>' + (f'<li><b>{len(ulkeler)}</b> ülke</li>' if ulkeler else "") + (f'<li><b>{len(duraklar)}</b> durak</li>' if duraklar else "")
        filtre = ""
        if len(ulkeler) > 1:
            filtre = '<div class="filtre" role="group" aria-label="Ülkeye göre süz"><button type="button" class="on" data-u="">Hepsi</button>' + "".join(
                f'<button type="button" data-u="{u}">{e(a_)} <span>{n}</span></button>' for u, (a_, n) in sorted(ulkeler.items(), key=lambda x: -x[1][1])) + "</div>"
        durak_html = ""
        if duraklar:
            gm = lambda q: "https://www.google.com/maps/search/?api=1&query=" + quote(q)
            durak_html = f'''<section aria-labelledby="duraklar-b" class="konu-duraklar"><h2 id="duraklar-b" class="bolum">{e(K.get("duraklar", "Duraklar"))}</h2>
<ol class="duraklar">{"".join(f'''<li data-ulke="{e(slugla(y["dest"] or ""))}"><span class="no">{i + 1}</span>
<div><h3 class="dad">{e(s["ad"])}</h3>{f'<span class="det">{e(s["etiket"])}</span>' if s.get("etiket") else ""}<p class="dmet">{e(s.get("metin", ""))} <a class="kaynak" href="{self.yol("blog/" + y["slug"] + "/")}">{e(y["baslik"])} →</a></p></div>
<a class="git" target="_blank" rel="noopener" href="{e(gm(s["ad"] + ", " + sehir))}">Haritada aç ↗</a></li>''' for i, (s, y, sehir) in enumerate(duraklar))}</ol></section>'''
        diger = "".join(f'<a href="{self.yol("kategori/" + kk + "/")}" style="--tema:{self.renk(kk)}"><i></i>{e(a_)} <span>{n}</span></a>' for kk, (a_, n) in self.kategoriler if kk != k)
        krt, ks = self.kirinti([("Ana sayfa", ""), (ad, yol)])
        govde = f"""{krt}
<section class="konu-giris">
  <div>
    <p class="k">Kategori · {e(ad)}</p>
    <h1>{e(K.get("h1", ad))}</h1>
    <p class="alt">{e(K["aciklama"])}</p>
    <ul class="sayilar">{sayilar}</ul>
  </div>
  <div class="mozaik n{min(3, len(liste))}">{mozaik}</div>
</section>
{filtre}
{self.kart(liste[0], buyuk=True)}
{f'<section aria-labelledby="hepsi" class="konu-liste"><h2 id="hepsi" class="bolum">Tüm {e(ad.lower())} yazıları</h2>{self.izgara(liste[1:])}</section>' if len(liste) > 1 else ""}
{durak_html}
{self.vize.serit("Ülke ülke vize rehberi") if self.vize and k == "pratik-bilgi" else ""}
{f'<section aria-labelledby="diger"><h2 id="diger" class="bolum">Diğer kategoriler</h2><div class="ulkeler konu-cipler">{diger}</div></section>' if diger else ""}
{'''<script>(function(){var f=document.querySelector('.filtre');if(!f)return;f.addEventListener('click',function(e){var b=e.target.closest('button');if(!b)return;f.querySelectorAll('button').forEach(function(x){x.classList.toggle('on',x===b)});var u=b.dataset.u;document.querySelectorAll('[data-ulke]').forEach(function(k){k.hidden=!!u&&k.dataset.ulke!==u})})})();</script>''' if filtre else ""}"""
        acik = f'{K["aciklama"]} {len(liste)} yazı' + (f', {len(ulkeler)} ülke' if ulkeler else "") + "."
        sema = [ks, {"@context": "https://schema.org", "@type": "CollectionPage", "name": K.get("h1", ad), "description": acik, "url": self.tam(yol), "inLanguage": "tr-TR",
                     "isPartOf": {"@id": self.tam("#site")}, "about": {"@type": "Thing", "name": ad},
                     "mainEntity": {"@type": "ItemList", "numberOfItems": len(liste), "itemListElement": [
                         {"@type": "ListItem", "position": i + 1, "url": self.tam("blog/" + y["slug"] + "/"), "name": y["baslik"]} for i, y in enumerate(liste)]}}]
        y0 = liste[0]
        self.yaz(yol + "index.html", self.sayfa(yol=yol, baslik=f'{K.get("h1", ad).capitalize()} · {ay["site_adi"]}', aciklama=kisalt(acik, 158), govde=govde, sema=sema,
                                                aktif=k, tema=renk, gorsel=y0["kapak"], gorsel_wh=y0["kapak_wh"], gorsel_alt=y0["kapak_alt"], sitemap=(y0["guncel"], None, None)))

    def destinasyon(self, k, ad):
        liste = [y for y in self.yazilar if y["dest"] and slugla(y["dest"]) == k]
        yerler = sorted({y["konum"].split(",")[0].strip() for y in liste if "," in y["konum"]})
        vize_var = bool(self.vize and self.vize.ulke_baglantisi(k))
        acik = f"{ad} gezi rehberi: " + (", ".join(yerler) + " için " if yerler else "") + "rotalar, haritalar ve pratik bilgiler" \
            + (f"; {ad} vize rehberi de burada" if vize_var else "") + f". {len(liste)} yazı."
        # tek yazılı ülke sayfaları ince içerik sayılmasın diye dizine eklenmez (yazının kendisi eklenir)
        self.liste_sayfasi(yol=f"destinasyon/{k}/", ust="Ülke", baslik_h1=f"{ad} gezi rehberi", acik=acik, liste=liste, aktif="destinasyon", ad_kirinti=ad,
                           title=f"{ad} Gezi Rehberi ve Rotaları · {self.ay['site_adi']}", index=len(liste) >= 2,
                           ek=self.vize.ulke_baglantisi(k) if self.vize else "")

    def destinasyon_dizini(self):
        krt, ks = self.kirinti([("Ana sayfa", ""), ("Ülkeler", "destinasyon/")])
        kartlar = ""
        for k, (ad, n) in self.destinasyonlar:
            y = next(x for x in self.yazilar if x["dest"] and slugla(x["dest"]) == k)
            kartlar += f'<a class="ulke-kart" href="{self.dest_yol(k)}"><span class="gor">{self.resim(y)}</span><b>{e(ad)}</b><span>{n} yazı</span></a>'
        govde = f"""{krt}<section class="giris kucuk"><p class="k">Ülkeler</p><h1>Gezdiğim yerler</h1><p class="alt">Ülke ülke rotalar, haritalar ve yoldan yazılar.</p></section>
<div class="izgara ulke-izgara">{kartlar}</div>"""
        sema = [ks, {"@context": "https://schema.org", "@type": "CollectionPage", "name": "Gezdiğim yerler", "url": self.tam("destinasyon/"), "inLanguage": "tr-TR",
                     "mainEntity": {"@type": "ItemList", "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": ad, "url": self.tam("destinasyon/" + k + "/")}
                                                                            for i, (k, (ad, n)) in enumerate([d for d in self.destinasyonlar if self.dizinde(d[0])])]}}]
        self.yaz("destinasyon/index.html", self.sayfa(yol="destinasyon/", baslik=f"Ülkelere göre seyahat rehberleri · {self.ay['site_adi']}",
                                                      aciklama="Ülke ülke seyahat rehberleri: rotalar, haritalar, deneyimler ve yoldan yazılar.", govde=govde, sema=sema, aktif="destinasyon"))

    def arsiv(self):
        krt, ks = self.kirinti([("Ana sayfa", ""), ("Arşiv", "arsiv/")])
        gruplar, h = {}, ""
        for y in self.yazilar:
            gruplar.setdefault(f'{AYLAR[y["tarih"].month - 1]} {y["tarih"].year}' if y["tarih"] else "Daha eski", []).append(y)
        for ay_ad, liste in gruplar.items():
            h += f'<h2 class="bolum">{e(ay_ad)}</h2><ul class="arsiv">' + "".join(
                f'<li><time datetime="{y["tarih"].isoformat() if y["tarih"] else ""}">{y["tarih"].day if y["tarih"] else ""}</time><a href="{self.yol("blog/" + y["slug"] + "/")}">{e(y["baslik"])}</a><span>{e(y["konu"])}{" · " + e(y["konum"]) if y["konum"] else ""}</span></li>'
                for y in liste) + "</ul>"
        govde = f'{krt}<section class="giris kucuk"><p class="k">Arşiv</p><h1>Tüm yazılar</h1><p class="alt">{len(self.yazilar)} yazı, en yeniden eskiye.</p></section>{h}'
        self.yaz("arsiv/index.html", self.sayfa(yol="arsiv/", baslik=f"Tüm yazılar · {self.ay['site_adi']} Seyahat Blogu", aciklama=f"{self.ay['site_adi']} seyahat blogundaki tüm yazılar, en yeniden eskiye: gezi rotaları, haritalı rehberler, yeme-içme durakları ve vize bilgileri.",
                                                govde=govde, sema=[ks], aktif="arsiv"))

    def hakkimda(self):
        ay = self.ay
        krt, ks = self.kirinti([("Ana sayfa", ""), ("Hakkımda", "hakkimda/")])
        govde = f"""{krt}<section class="hakkimda">
  <img class="portre" src="{self.yol(ay["yazar"]["foto"])}" width="800" height="986" alt="{e(ay["yazar"]["ad"])}" fetchpriority="high">
  <div>
    <p class="k">{e(ay["yazar"]["unvan"])}</p>
    <h1>Hakkımda</h1>
    <div class="yazi">{"".join(f"<p>{e(p)}</p>" for p in ay["hakkimda"])}</div>
    <p class="iletisim-btn"><a class="btn" href="{e(ay["yazar"]["instagram"])}" target="_blank" rel="noopener me">Instagram'da takip et</a>{f' <a class="btn ikinci" href="mailto:{e(ay["yazar"]["eposta"])}">{e(ay["yazar"]["eposta"])}</a>' if ay["yazar"].get("eposta") else ""}</p>
  </div>
</section>
<section aria-labelledby="son"><h2 id="son" class="bolum">Son yazılar</h2>{self.izgara(self.yazilar[:4])}</section>"""
        sema = [ks, {"@context": "https://schema.org", "@type": "ProfilePage", "url": self.tam("hakkimda/"), "name": f'Hakkımda · {ay["yazar"]["ad"]}', "inLanguage": "tr-TR",
                     "mainEntity": self.kisi()}]
        self.yaz("hakkimda/index.html", self.sayfa(yol="hakkimda/", baslik=f'Hakkımda · {ay["yazar"]["ad"]}, {ay["yazar"]["unvan"].lower()}',
                                                   aciklama=kisalt(f'{ay["yazar"]["ad"]}: ' + " ".join(ay["hakkimda"][:2]), 158), govde=govde,
                                                   gorsel=self.tam(ay["yazar"]["foto"]), gorsel_wh=(800, 986), gorsel_alt=ay["yazar"]["ad"], tur="profile", sema=sema, aktif="hakkimda"))

    def iletisim(self):
        ay, y = self.ay, self.ay["yazar"]
        krt, ks = self.kirinti([("Ana sayfa", ""), ("İletişim", "iletisim/")])
        eposta = y.get("eposta")
        govde = f"""{krt}<section class="giris kucuk"><p class="k">İletişim</p><h1>Bana ulaş</h1><p class="alt">Soru, öneri, düzeltme ya da iş birliği için.</p></section>
<div class="yazi">
<h2>Nasıl ulaşabilirsin?</h2>
<ul>
{f'<li><strong>E-posta:</strong> <a href="mailto:{e(eposta)}">{e(eposta)}</a></li>' if eposta else ""}
<li><strong>Instagram:</strong> <a href="{e(y["instagram"])}" target="_blank" rel="noopener me">@ugrkrakas</a> (mesaj ya da gönderi yorumu)</li>
</ul>
<p>E-postalara genellikle birkaç gün içinde dönüyorum. Yolculuktayken bu süre uzayabilir.</p>
<h2>Hangi konularda yazabilirsin?</h2>
<ul>
<li><strong>Rota soruları:</strong> Bir yazıdaki rota, ulaşım ya da plan hakkında merak ettiklerin.</li>
<li><strong>Düzeltmeler:</strong> Bir yazıda ya da vize sayfasında eskimiş ya da hatalı bir bilgi gördüysen haber ver. Kontrol edip sayfayı güncelliyorum.</li>
<li><strong>İş birliği:</strong> Turizm, ulaşım ve konaklama alanındaki iş birliği teklifleri.</li>
</ul>
<h2>İçerikler nasıl hazırlanıyor?</h2>
<p>Bu site {e(y["ad"])} tarafından hazırlanan kişisel bir seyahat blogudur. Yazıların bir kısmı kendi yolculuklarımdan, bir kısmı araştırmaya dayalı rehberlerden oluşuyor. Vize, giriş şartları, açılış saatleri gibi değişebilen bilgileri resmi kaynaklardan kontrol ediyor ve sayfada hangi tarih itibarıyla geçerli olduğunu belirtiyorum. Yine de yola çıkmadan önce güncel durumu resmi kaynaklardan teyit etmeni öneririm.</p>
<p>Sitede Google AdSense reklamları gösterilebilir. Reklamlar içeriği etkilemez. Ayrıntılar için <a href="{self.yol("gizlilik/")}">gizlilik ve çerez politikasına</a> bak. Ben kimim diye merak ediyorsan <a href="{self.yol("hakkimda/")}">hakkımda sayfasına</a> göz at.</p>
</div>"""
        sema = [ks, {"@context": "https://schema.org", "@type": "ContactPage", "url": self.tam("iletisim/"), "name": f'İletişim · {ay["site_adi"]}', "inLanguage": "tr-TR",
                     "mainEntity": self.kisi()}]
        self.yaz("iletisim/index.html", self.sayfa(yol="iletisim/", baslik=f'İletişim · {ay["site_adi"]} Seyahat Blogu',
                                                   aciklama=f'{ay["site_adi"]} ile iletişim: rota soruları, hatalı bilgi bildirimi ve iş birliği teklifleri için e-posta ve Instagram üzerinden ulaşabilirsin.',
                                                   govde=govde, sema=sema, aktif="iletisim"))

    def pf_meta(self, yol, gorsel):
        """Arama sonuç kartları için Pagefind meta verisi: küçük görsel ve sayfa türü etiketi."""
        if yol.startswith("blog/"):
            y = next((x for x in self.yazilar if yol.startswith("blog/" + x["slug"] + "/")), None)
            etiket = self.konu.get(y["kat"], {}).get("ad", "Yazı") if y else "Yazı"
        elif yol.startswith("vize/"):
            etiket = "Vize rehberi"
        elif yol.startswith("destinasyon/"):
            etiket = "Ülke"
        elif yol.startswith("kategori/"):
            etiket = "Kategori"
        else:
            etiket = "Sayfa"
        m = f'<span hidden data-pagefind-meta="etiket:{e(etiket)}"></span>'
        if gorsel:
            g = self.cf_adres(gorsel, 640) if self.cf else gorsel
            m += f'<span hidden data-pagefind-meta="gorsel:{e(g)}"></span>'
        return m

    def arama(self):
        """Pagefind JS API ile özel arama arayüzü. Derlemeden sonra `npx pagefind --site <çıktı>` çalıştırılmalı."""
        krt, ks = self.kirinti([("Ana sayfa", ""), ("Ara", "ara/")])
        populer = ["Schengen vizesi", "Kimlikle gidilebilen ülkeler", "Resmi tatiller 2027", "Bagaj hakkı", "Paris", "Oturum izni",
                   "IMEI kayıt ücreti", "Pasaport ücretleri", "Amsterdam", "Vizesiz ülkeler"]
        cipler = "".join(f'<button type="button" class="ara-cip" data-q="{e(q)}">{e(q)}</button>' for q in populer)
        katlar = "".join(f'<a class="ara-kat" href="{self.yol("kategori/" + k + "/")}" style="--tema:{self.renk(k)}"><i></i>{e(ad)}<span>{n}</span></a>'
                         for k, (ad, n) in self.kategoriler)
        son = "".join(self.kart(y) for y in [x for x in self.yazilar if self.acik(x)][:6])
        ikon = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7" fill="none" stroke="currentColor" stroke-width="2"/><path d="m20 20-3.5-3.5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg>'
        govde = f"""{krt}<section class="ara-hero">
  <p class="k">Sitede ara</p>
  <h1>Ne arıyorsun?</h1>
  <p class="alt">Rotalar, vize rehberleri, ülke sayfaları ve pratik bilgiler; {len(self.yazilar)} yazı ve {len(self.vize.liste) if self.vize else "onlarca"} ülkenin vize rehberi içinde.</p>
  <form class="ara-form" role="search" action="{self.yol("ara/")}" method="get" onsubmit="return false">
    <label class="gizli" for="ara-q">Arama</label>
    {ikon}<input id="ara-q" name="q" type="search" placeholder="Örn. Schengen vizesi, Paris, bagaj hakkı" autocomplete="off" spellcheck="false" enterkeyhint="search">
    <button type="button" class="ara-temizle" aria-label="Aramayı temizle" hidden>&times;</button><kbd>/</kbd>
  </form>
  <div class="ara-cipler" aria-label="Popüler aramalar"><span>Popüler:</span>{cipler}</div>
</section>
<section class="ara-sonuc" aria-live="polite">
  <p class="ara-durum" hidden></p>
  <ol class="ara-liste"></ol>
  <button type="button" class="btn ara-daha" hidden>Daha fazla sonuç</button>
</section>
<section class="ara-bos">
  <h2 class="bolum">Kategorilere göz at</h2>
  <div class="ara-katlar">{katlar}</div>
  <h2 class="bolum">Son yazılar</h2>
  <div class="izgara">{son}</div>
</section>
<script type="module">
const kutu=document.getElementById('ara-q'),liste=document.querySelector('.ara-liste'),durum=document.querySelector('.ara-durum'),
  daha=document.querySelector('.ara-daha'),bos=document.querySelector('.ara-bos'),temizle=document.querySelector('.ara-temizle');
let pf=null,sonuclar=[],gosterilen=0,sira=0;const ADIM=10;
const kacis=t=>String(t).replace(/[&<>"]/g,c=>({{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}}[c]));
async function yukle(){{if(!pf){{pf=await import('{self.yol("pagefind/pagefind.js")}');await pf.options({{excerptLength:26}});pf.init();}}return pf}}
function iskelet(){{liste.innerHTML=Array.from({{length:4}},()=>'<li class="ara-kart iskelet"><span class="a-gor"></span><span class="a-metin"><i></i><i></i><i></i></span></li>').join('')}}
function kart(d){{const g=d.meta.gorsel?`<img src="${{kacis(d.meta.gorsel)}}" alt="" loading="lazy" width="160" height="120">`:'<span class="a-yok"></span>';
  const yol=decodeURIComponent(d.url).replace(/^\/|\/$/g,'').split('/').slice(0,2).join(' › ');
  return `<li class="ara-kart"><a href="${{kacis(d.url)}}"><span class="a-gor">${{g}}</span><span class="a-metin">${{d.meta.etiket?`<span class="a-etiket">${{kacis(d.meta.etiket)}}</span>`:''}}<b>${{kacis(d.meta.title||'')}}</b><span class="a-ozet">${{d.excerpt}}</span><span class="a-yol">${{kacis(yol)}}</span></span></a></li>`}}
async function devam(){{const parca=await Promise.all(sonuclar.slice(gosterilen,gosterilen+ADIM).map(r=>r.data()));
  liste.insertAdjacentHTML('beforeend',parca.map(kart).join(''));gosterilen+=parca.length;daha.hidden=gosterilen>=sonuclar.length}}
async function ara(q){{const no=++sira;q=q.trim();temizle.hidden=!q;
  const u=new URL(location.href);q?u.searchParams.set('q',q):u.searchParams.delete('q');history.replaceState(null,'',u);
  if(!q){{liste.innerHTML='';durum.hidden=true;daha.hidden=true;bos.hidden=false;return}}
  bos.hidden=true;durum.hidden=false;durum.textContent='Aranıyor…';iskelet();
  const p=await yukle();const s=await p.debouncedSearch(q,{{}},220);if(s===null||no!==sira)return;
  sonuclar=s.results;gosterilen=0;liste.innerHTML='';
  if(!sonuclar.length){{durum.innerHTML=`<b>“${{kacis(q)}}”</b> için sonuç bulunamadı. Daha kısa bir kelime dene ya da aşağıdaki popüler aramalardan birini seç.`;daha.hidden=true;bos.hidden=false;return}}
  durum.innerHTML=`<b>“${{kacis(q)}}”</b> için ${{sonuclar.length}} sonuç`;await devam();
  if(window.gtag)gtag('event','search',{{search_term:q}})}}
kutu.addEventListener('input',()=>ara(kutu.value));
temizle.addEventListener('click',()=>{{kutu.value='';ara('');kutu.focus()}});
daha.addEventListener('click',devam);
document.querySelectorAll('.ara-cip').forEach(b=>b.addEventListener('click',()=>{{kutu.value=b.dataset.q;ara(b.dataset.q);kutu.focus()}}));
document.addEventListener('keydown',ev=>{{if(ev.key==='/'&&document.activeElement!==kutu){{ev.preventDefault();kutu.focus()}}else if(ev.key==='Escape'&&document.activeElement===kutu){{kutu.value='';ara('')}}}});
const ilk=new URLSearchParams(location.search).get('q');if(ilk){{kutu.value=ilk;ara(ilk)}}else{{kutu.focus({{preventScroll:true}});yukle()}}
</script>"""
        self.yaz("ara/index.html", self.sayfa(yol="ara/", baslik=f"Sitede ara · {self.ay['site_adi']}", aciklama="Yazı, ülke ve vize sayfalarında ara.",
                                              govde=govde, sema=[ks], aktif="ara", index=False))

    def adsense(self):
        """ayarlar.json > reklam > adsense: 'ca-pub-1234567890123456' (boşsa reklam yok)."""
        k = str((self.ay.get("reklam") or {}).get("adsense") or "").strip()
        if k.startswith("pub-"):
            k = "ca-" + k
        return k if re.fullmatch(r"ca-pub-\d{10,20}", k) else ""

    def analitik_bas(self):
        """ayarlar.json > analitik > ga4: 'G-XXXXXXX' (boşsa yok). AB/İngiltere/İsviçre'de izin verilene kadar
        çerezsiz çalışır (Consent Mode v2); izin AdSense'in Google CMP mesajından gelir."""
        k = str((self.ay.get("analitik") or {}).get("ga4") or "").strip().upper()
        if not re.fullmatch(r"G-[A-Z0-9]{4,15}", k):
            return ""
        bolge = ("AT","BE","BG","HR","CY","CZ","DK","EE","FI","FR","DE","GR","HU","IS","IE","IT","LV","LI","LT","LU","MT","NL","NO","PL","PT","RO","SK","SI","ES","SE","GB","CH")
        return (f'\n<script async src="https://www.googletagmanager.com/gtag/js?id={k}"></script>'
                "\n<script>window.dataLayer=window.dataLayer||[];function gtag(){dataLayer.push(arguments)}"
                "gtag('consent','default',{ad_storage:'denied',ad_user_data:'denied',ad_personalization:'denied',analytics_storage:'denied',wait_for_update:500,"
                f"region:{json.dumps(list(bolge))}}});"
                f"gtag('js',new Date());gtag('config','{k}');</script>")

    def reklam_bas(self):
        k = self.adsense()
        if not k:
            return ""
        return (f'\n<meta name="google-adsense-account" content="{k}">'
                f'\n<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={k}" crossorigin="anonymous"></script>')

    def gizlilik(self):
        ay = self.ay
        reklam = bool(self.adsense())
        krt, ks = self.kirinti([("Ana sayfa", ""), ("Gizlilik ve çerezler", "gizlilik/")])
        bolumler = [
            ("Kısaca", [
                f"Bu site ({self.url.rstrip('/')}) {ay['yazar']['ad']} tarafından yayınlanan kişisel bir seyahat blogudur. Üyelik, yorum ya da form yoktur; senden ad, e-posta ya da başka bir kişisel bilgi istemiyoruz.",
                "Siteyi gezerken bazı teknik bilgiler (IP adresi, tarayıcı türü, ziyaret edilen sayfa gibi) aşağıda adı geçen hizmet sağlayıcılar tarafından işlenebilir. Bu sayfa hangi hizmetlerin neyi, neden işlediğini anlatır.",
            ]),
            ("Barındırma ve güvenlik: Cloudflare", [
                "Site Cloudflare altyapısında yayınlanır. Cloudflare, siteyi hızlı sunmak ve saldırılara karşı korumak için ziyaret sırasında IP adresi gibi teknik bilgileri işler; kötü niyetli trafiği ayırt etmek için gerekli güvenlik çerezleri kullanabilir. Bu çerezler reklam ya da takip için kullanılmaz.",
            ]),
            *([("Ziyaret istatistikleri: Google Analytics", [
                "Sitenin nasıl kullanıldığını (hangi sayfaların okunduğu, ziyaretçilerin hangi ülkeden ve hangi kaynaktan geldiği) anlamak için Google Analytics kullanılır. Google Analytics bu amaçla çerez kullanır ve bilgileri toplu raporlar halinde sunar; seni kişisel olarak tanımlamaz.",
                "Avrupa Ekonomik Alanı, Birleşik Krallık ve İsviçre'de istatistik çerezleri yalnızca onay penceresinde izin verirsen kullanılır. Google Analytics'i tüm sitelerde engellemek için Google'ın tarayıcı eklentisini (tools.google.com/dlpage/gaoptout) kullanabilirsin.",
            ])] if self.analitik_bas() else []),
            ("Reklamlar: Google AdSense", [
                "Sitede Google AdSense aracılığıyla reklam gösterilir." if reklam else "Sitede Google AdSense aracılığıyla reklam gösterilebilir.",
                "Google dahil üçüncü taraf sağlayıcılar, bu siteye ve internetteki diğer sitelere yaptığın önceki ziyaretlere dayalı reklamlar göstermek için çerez kullanır. Google'ın reklam çerezlerini kullanması, Google ve iş ortaklarının bu siteye ve/veya internetteki diğer sitelere yaptığın ziyaretlere göre sana reklam sunmasına olanak tanır.",
                "Kişiselleştirilmiş reklamları Google Reklam Ayarları sayfasından kapatabilirsin. Üçüncü taraf sağlayıcıların kişiselleştirilmiş reklam çerezlerini www.aboutads.info/choices adresinden de devre dışı bırakabilirsin.",
                "Avrupa Ekonomik Alanı, Birleşik Krallık ve İsviçre'den gelen ziyaretçilere reklam çerezleri için onay penceresi gösterilir; tercihini istediğin zaman değiştirebilirsin.",
            ]),
            ("Haritalar ve görseller", [
                "Haritalı yazılardaki harita karoları OpenFreeMap sunucularından yüklenir (harita verisi © OpenStreetMap katkıcıları). Bazı görseller sitenin içerik deposundan (GitHub Pages) yüklenir. Bu sunucular, içeriği sana iletmek için IP adresin gibi teknik bilgileri görebilir.",
            ]),
            ("Çerezleri yönetmek", [
                "Çerezleri tarayıcının ayarlarından silebilir ya da engelleyebilirsin. Reklam çerezlerini engellemek siteyi kullanmana engel olmaz; yalnızca gördüğün reklamlar kişiselleştirilmez.",
            ]),
            ("Haklar ve iletişim", [
                "6698 sayılı Kişisel Verilerin Korunması Kanunu (KVKK) ve geçerli olduğu durumlarda GDPR kapsamındaki hakların için ya da bu sayfayla ilgili bir sorun için "
                + (f"{ay['yazar']['eposta']} adresine e-posta gönderebilir ya da " if ay["yazar"].get("eposta") else "") + "Instagram üzerinden yazabilirsin.",
            ]),
        ]
        baglanti = {"Google Reklam Ayarları": "https://adssettings.google.com/", "tools.google.com/dlpage/gaoptout": "https://tools.google.com/dlpage/gaoptout",
                    "www.aboutads.info/choices": "https://www.aboutads.info/choices"}
        def p_html(x):
            x = e(x)
            for ad, u in baglanti.items():
                x = x.replace(e(ad), f'<a href="{u}" target="_blank" rel="noopener">{e(ad)}</a>', 1)
            return f"<p>{x}</p>"
        ic = "".join(f'<h2>{e(b)}</h2>{"".join(p_html(x) for x in ps)}' for b, ps in bolumler)
        ic += ('<p>Google\'ın verileri nasıl kullandığını <a href="https://policies.google.com/technologies/partner-sites" target="_blank" rel="noopener">'
               'Google iş ortağı sitelerinde veri kullanımı</a> sayfasında okuyabilirsin.</p>')
        govde = f"""{krt}<article class="makale gizlilik">
<header class="rbas"><p class="k">Yasal</p><h1>Gizlilik ve çerez politikası</h1><p class="alt">Bu sitede hangi verilerin, hangi hizmetler tarafından ve neden işlendiği.</p></header>
<div class="yazi">{ic}
<p>{f'<a class="btn" href="mailto:{e(ay["yazar"]["eposta"])}">E-posta gönder</a> ' if ay["yazar"].get("eposta") else ""}<a class="btn ikinci" href="{e(ay["yazar"]["instagram"])}" target="_blank" rel="noopener">Instagram'dan yaz</a></p></div>
</article>"""
        sema = [ks, {"@context": "https://schema.org", "@type": "WebPage", "name": "Gizlilik ve çerez politikası", "url": self.tam("gizlilik/"), "inLanguage": "tr-TR",
                     "isPartOf": {"@id": self.tam("#site")}}]
        self.yaz("gizlilik/index.html", self.sayfa(yol="gizlilik/", baslik=f"Gizlilik ve çerez politikası · {ay['site_adi']}",
                                                   aciklama="Bu sitede hangi verilerin hangi hizmetlerce işlendiği: Cloudflare, Google AdSense reklam çerezleri, haritalar ve çerez tercihleri.",
                                                   govde=govde, sema=sema, aktif=""))
        k = self.adsense()
        if k:
            self.yaz("ads.txt", f"google.com, {k[3:]}, DIRECT, f08c47fec0942fa0\n")

    def makale_sema(self, y, yol, acik, kelime=None):
        m = {"@context": "https://schema.org", "@type": "BlogPosting", "@id": self.tam(yol + "#yazi"), "mainEntityOfPage": {"@type": "WebPage", "@id": self.tam(yol)},
             "url": self.tam(yol), "headline": kisalt(y["baslik"], 110), "description": acik, "inLanguage": "tr-TR", "articleSection": y["konular"], "genre": y["seri"],
             "author": self.kisi(), "publisher": {"@id": self.tam("hakkimda/#kisi")}, "isPartOf": {"@type": "Blog", "@id": self.tam("#blog"), "name": self.ay["site_adi"]}}
        if y["kapak"]:
            img = {"@type": "ImageObject", "url": y["kapak"]}
            if y["kapak_wh"]:
                img |= {"width": y["kapak_wh"][0], "height": y["kapak_wh"][1]}
            m["image"] = [img]
            m["thumbnailUrl"] = y["kucuk"] or y["kapak"]
        if y["tarih"]:
            m["datePublished"] = y["tarih"].isoformat()
            m["dateModified"] = y["guncel"].isoformat()
        if y["etiketler"]:
            m["keywords"] = ", ".join(y["etiketler"])
        if y["konum"]:
            m["contentLocation"] = {"@type": "Place", "name": y["konum"]}
            if y["dest"]:
                m["about"] = [{"@type": "Country" if "," in y["konum"] or y["konum"] == y["dest"] else "Place", "name": y["dest"]}]
        if kelime:
            m["wordCount"] = kelime
        return m

    def yazi_basligi(self, y, kelime=None):
        ay, t = self.ay, y["tarih"]
        guncel = f' · Güncellendi <time datetime="{y["guncel"].isoformat()}">{tarih_tr(y["guncel"])}</time>' if t and y["guncel"].date() > t.date() else ""
        cipler = "".join(f'<a class="cip" style="--tema:{self.renk(slugla(k))}" href="{self.yol("kategori/" + slugla(k) + "/")}"><i></i>{e(k)}</a>' for k in y["konular"]) + \
            f'<span class="cip">{e(y["seri"])}</span>'
        return f"""<header class="rbas">
  <p class="cipler">{cipler}</p>
  <h1>{e(y["baslik"])}</h1>
  {f'<p class="alt">{e(y["ozet"])}</p>' if y["ozet"] else ""}
  <p class="imza"><img src="{self.yol(ay["yazar"]["foto"])}" width="36" height="36" alt="" loading="lazy"><span><a href="{self.yol("hakkimda/")}" rel="author">{e(ay["yazar"]["ad"])}</a>{f' · <time datetime="{t.isoformat()}">{tarih_tr(t)}</time>' if t else ""}{guncel}</span></p>
</header>"""

    def vize_sayfasi(self, y):
        """Yazının ülkesinin vize sayfası (varsa): (ülke adı, adres)."""
        if not (self.vize and y["dest"]):
            return None
        v = next((x for x in self.vize.liste if slugla(x["ulke"]) == slugla(y["dest"])), None)
        return (v["ulke"], self.yol(self.vize.yol(v))) if v else None

    def bilgi_kartlari(self, y, kelime):
        """Başlığın altındaki hızlı bilgi kartları: konum, okuma süresi, tür, vize (vize sayfası varsa)."""
        ik = lambda d: f'<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" d="{d}"/></svg>'
        kart = lambda ikon, ust, alt, href=None, cls="": (f'<a class="bk {cls}" href="{href}">' if href else f'<div class="bk {cls}">') + \
            f'{ik(ikon)}<span><small>{ust}</small><b>{alt}</b></span>' + ("</a>" if href else "</div>")
        k = []
        if y["konum"]:
            k.append(kart("M12 21s-7-6.2-7-11a7 7 0 0 1 14 0c0 4.8-7 11-7 11ZM12 12.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5Z", "Konum", e(y["konum"]),
                          self.dest_yol(slugla(y["dest"]), haric=y) if y["dest"] else None))
        k.append(kart("M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM12 7v5l3 2", "Okuma süresi", self.okuma(kelime).replace(" okuma", "")))
        k.append(kart("M4 6h16M4 12h16M4 18h10", "Yazı türü", e(y["seri"])))
        vs = self.vize_sayfasi(y)
        if vs:
            k.append(kart("M6 3h12a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2ZM12 13a3 3 0 1 0 0-6 3 3 0 0 0 0 6ZM8 17h8", "Vize",
                          f"{e(vs[0])} vizesi ›", vs[1], "vize"))
        return '<div class="bkartlar">' + "".join(k) + "</div>"

    def icindekiler(self, toc, cls=""):
        return (f'<nav class="icindekiler {cls}" aria-label="İçindekiler"><p class="k">Bu yazıda</p><ol>' + "".join(
            f'<li><a href="#{t["id"]}">{e(html.unescape(t["name"]))}</a></li>' for t in toc) + "</ol></nav>") if toc and len(toc) >= 3 else ""

    def yan_panel(self, y, yol, kisaca="", toc=None, video=""):
        """Masaüstünde yazının yanında yapışkan duran panel; mobilde başlığın altına iner.
        Video yazılarında panelde video + paylaş durur (içindekiler yazının içine, vize kutusu yazının sonuna geçer)."""
        if video:
            return (f'<aside class="d-yan"><div class="yan-video">{video}</div>'
                    f'<a class="video-link" href="{self.yol(yol + "video/")}">Videoyu büyük izle →</a>{self.paylas(y, yol)}</aside>')
        p = []
        if kisaca:
            p.append(f'<section class="kisaca" aria-label="Kısaca">{kisaca}</section>')
        if toc and len(toc) >= 3:
            p.append(self.icindekiler(toc))
        vs = self.vize_sayfasi(y)
        if vs:
            p.append(f'<div class="yan-vize"><b>{e(vs[0])} vizesi</b><p>Evraklar, randevu ve ücretler ülke sayfasında.</p><a class="btn" href="{vs[1]}">Vize rehberine git</a></div>')
        p.append(self.paylas(y, yol))
        return '<aside class="d-yan">' + "".join(p) + "</aside>"

    def detay(self, y, yol, *, medya, medya_cls, govde, kelime, kisaca="", toc=None, sonra=""):
        """Yazı sayfası iskeleti (kendi ve Instagram yazıları): kart içinde yazı + yan panel."""
        krt, ks = self.kirinti([("Ana sayfa", ""), (y["konu"], f'kategori/{y["kat"]}/'), (y["baslik"], yol)])
        etik = ('<p class="etiketler">' + "".join(f"<span>#{e(x)}</span>" for x in y["etiketler"]) + "</p>") if y["etiketler"] else ""
        video = medya if medya_cls == "dikey" and medya else ""
        if video:
            medya = ""
            govde = self.icindekiler(toc, "satir") + govde
        html_ = f"""{krt}
<article class="detay{" video" if video else ""}">
<div class="d-bas">
{f'<div class="d-medya {medya_cls}">{medya}</div>' if medya else ""}
<div class="d-bas-ic">
{self.yazi_basligi(y, kelime)}
{self.bilgi_kartlari(y, kelime)}
</div>
</div>
{self.yan_panel(y, yol, kisaca, toc, video)}
<div class="d-govde">
{govde}
{etik}
{self.cta()}
</div>
</article>
{self.yazi_sonu(y)}
{self.sonsuz(y)}
{sonra}"""
        return html_, ks

    def sonsuz(self, y):
        """Sonsuz kaydırma: bu yazıdan sonra (daha eski) gelen yazılar; sona gelince baştan."""
        Y = [x for x in self.yazilar if self.acik(x) == self.acik(y)]
        i = next((n for n, x in enumerate(Y) if x is y), 0)
        sira = [x for x in Y[i + 1:] + Y[:i] if x is not y][:5]
        if not sira:
            return ""
        return (f'<div class="sonsuz" aria-hidden="true" data-sonraki="{" ".join(self.yol("blog/" + x["slug"] + "/") for x in sira)}">'
                f'<a href="{self.yol("arsiv/")}">Tüm yazılar →</a></div>'
                f'<script src="{self.yol("site/sonsuz.js")}?v={self.surum}" defer></script>')

    def yazi_sonu(self, y):
        il = self.ilgili(y)
        vize_kutu = self.vize.ulke_baglantisi(slugla(y["dest"])) if self.vize and y["dest"] else ""
        return f"""{vize_kutu}
{self.yazar_kutusu()}
{self.komsu_nav(y)}
{f'<section aria-labelledby="ilgili"><h2 id="ilgili" class="bolum">Bunlar da ilgini çekebilir</h2>{self.izgara(il)}</section>' if il else ""}"""

    def ek_meta(self, y):
        t = y["tarih"]
        return (f'<meta property="article:published_time" content="{t.isoformat()}"><meta property="article:modified_time" content="{y["guncel"].isoformat()}">' if t else "") + \
               f'<meta property="article:author" content="{self.tam("hakkimda/")}"><meta property="article:section" content="{e(y["konu"])}">' + \
               "".join(f'<meta property="article:tag" content="{e(x)}">' for x in y["etiketler"][:6]) + \
               f'<link rel="alternate" type="text/markdown" title="Markdown" href="{self.tam("blog/" + y["slug"] + "/index.md")}">'

    # ----- yapay zekâ ve makine okunur içerik -----
    def yazi_md(self, y):
        """Yazının sade Markdown hali (llms-full.txt, blog/<slug>/index.md, api)."""
        ay = self.ay
        sat = [f"# {y['baslik']}", ""]
        if y["ozet"]:
            sat += [f"> {tek(y['ozet'])}", ""]
        bilgi = [f"Yazar: {ay['yazar']['ad']}"]
        if y["tarih"]:
            bilgi.append(f"Yayın: {y['tarih'].date().isoformat()}")
            if y["guncel"].date() > y["tarih"].date():
                bilgi.append(f"Güncelleme: {y['guncel'].date().isoformat()}")
        bilgi += [f"Kategori: {y['seri']}"] + ([f"Konum: {y['konum']}"] if y["konum"] else []) + [f"Adres: {self.tam('blog/' + y['slug'] + '/')}"]
        sat += ["- " + b for b in bilgi] + [""]
        if y["kendi"] and y["duraklar"]:
            sat += ["## Haritadaki duraklar", ""] + [f"{i + 1}. **{s['ad']}**" + (f" ({s['etiket']})" if s["etiket"] else "") + f": {s['metin']} [{s['konum'][1]}, {s['konum'][0]}]"
                                                   for i, s in enumerate(y["duraklar"])] + [""]
        if y["kendi"]:
            govde = re.sub(r"\]\(<?(/gorseller/[^)>\s]+)>?", lambda m: "](" + self.gor.url(m.group(1)) + "", str(y["kendi"].get("body") or "")).strip()
            sat += [govde, ""]
        else:
            v = y["v"]
            H = v.get("harita")
            if H and H.get("duraklar"):
                sat += [f"## {len(H['duraklar'])} durak", ""]
                for i, s in enumerate(H["duraklar"]):
                    ek = f" ({s['etiket']})" if s.get("etiket") else ""
                    sat.append(f"{i + 1}. **{s['ad']}**{ek}: {s.get('metin', '')} [{s['konum'][1]}, {s['konum'][0]}]")
                sat.append("")
            for tur_, m in paragraflar(v):
                if tur_ == "h":
                    sat += [f"## {m}", ""]
                elif tur_ == "ol":
                    sat += [f"{i + 1}. {x}" for i, x in enumerate(m)] + [""]
                elif tur_ == "ul":
                    sat += [f"- {x}" for x in m] + [""]
                else:
                    sat += [m, ""]
            if y.get("ek"):
                sat += [y["ek"], ""]
            if v.get("soru"):
                sat += [v["soru"], ""]
            if y["video"]:
                sat += [f"Video: {y['video']}", ""]
            if v.get("fotograf_kredisi"):
                sat += [f"_{v['fotograf_kredisi']}_", ""]
        return "\n".join(sat).strip() + "\n"

    def makine_okunur(self):
        ay, Y = self.ay, self.yazilar
        md = {y["slug"]: self.yazi_md(y) for y in Y}
        for y in Y:
            self.yaz(f"blog/{y['slug']}/index.md", md[y["slug"]])

        # llms.txt (llmstxt.org biçimi)
        s = [f"# {ay['site_adi']} · {ay.get('site_turu', '')}".strip(), "", f"> {ay['aciklama']}", "",
             f"{ay['yazar']['ad']} ({ay['yazar']['unvan'].lower()}) gezdiği yerleri, haritalı rotaları ve yoldan yazılarını Türkçe paylaşıyor. "
             f"Her yazının sade Markdown hali yazı adresinin sonuna `index.md` eklenerek alınabilir; tüm metinler tek dosyada: {self.tam('llms-full.txt')}", "",
             "## Yazılar", ""]
        s += [f"- [{y['baslik']}]({self.tam('blog/' + y['slug'] + '/index.md')}): {aciklama(y)}" for y in Y]
        s += ["", "## Ülkeler", ""] + [f"- [{ad}]({self.tam('destinasyon/' + k + '/')}): {n} yazı" for k, (ad, n) in self.destinasyonlar if self.dizinde(k)]
        s += ["", "## Kategoriler", ""] + [f"- [{ad}]({self.tam('kategori/' + k + '/')}): {self.konu[k]['aciklama']}" for k, (ad, n) in self.kategoriler]
        if self.vize and self.vize.liste:
            s += self.vize.llms()
        s += ["", "## Optional", "", f"- [Hakkımda]({self.tam('hakkimda/')}): {ay['yazar'].get('bilgi', '')}",
              f"- [Tüm yazılar (JSON)]({self.tam('api/yazilar.json')})", f"- [JSON Feed]({self.tam('feed.json')})", f"- [RSS]({self.tam('feed.xml')})",
              f"- [Site haritası]({self.tam('sitemap.xml')})", f"- [Instagram]({ay['yazar']['instagram']})"]
        self.yaz("llms.txt", "\n".join(s) + "\n")
        self.yaz("llms-full.txt", f"# {ay['site_adi']} · {ay.get('site_turu', '')}\n\n> {ay['aciklama']}\n\n" + "\n---\n\n".join(md[y["slug"]] for y in Y))

        # JSON Feed 1.1
        oge = lambda y: {k: v for k, v in {
            "id": self.tam("blog/" + y["slug"] + "/"), "url": self.tam("blog/" + y["slug"] + "/"), "title": y["baslik"], "summary": aciklama(y),
            "content_text": md[y["slug"]], "image": y["kapak"], "date_published": y["tarih"].isoformat() if y["tarih"] else None,
            "date_modified": y["guncel"].isoformat() if y["guncel"] else None, "tags": y["konular"] + [y["seri"]] + y["etiketler"], "language": "tr"}.items() if v}
        self.yaz("feed.json", json.dumps({"version": "https://jsonfeed.org/version/1.1", "title": f"{ay['site_adi']} · {ay.get('site_turu', '')}",
                                          "home_page_url": self.url, "feed_url": self.tam("feed.json"), "description": ay["aciklama"], "language": "tr",
                                          "icon": self.tam("site/img/ikon-512.png"), "favicon": self.tam("site/img/favicon-32.png"),
                                          "authors": [{"name": ay["yazar"]["ad"], "url": self.tam("hakkimda/"), "avatar": self.tam(ay["yazar"]["foto"])}],
                                          "items": [oge(y) for y in Y[:50]]}, ensure_ascii=False, indent=1))

        # Tüm yazılar: yapılandırılmış veri
        def kayit(y):
            k = {"slug": y["slug"], "url": self.tam("blog/" + y["slug"] + "/"), "markdown": self.tam("blog/" + y["slug"] + "/index.md"), "baslik": y["baslik"],
                 "ozet": y["ozet"] or None, "aciklama": aciklama(y), "kategori": y["konular"], "tur": y["seri"], "kategori_url": self.tam("kategori/" + y["kat"] + "/"),
                 "konum": y["konum"] or None, "ulke": y["dest"], "ulke_url": self.tam("destinasyon/" + slugla(y["dest"]) + "/") if y["dest"] and self.dizinde(slugla(y["dest"])) else None,
                 "yayin": y["tarih"].isoformat() if y["tarih"] else None, "guncelleme": y["guncel"].isoformat() if y["guncel"] else None,
                 "kapak": y["kapak"], "video": y["video"], "gorseller": y["slaytlar"] or None, "etiketler": y["etiketler"] or None,
                 "kaynak": "blog" if y["kendi"] else "instagram"}
            if y["duraklar"]:
                k["duraklar"] = [{"ad": s["ad"], "aciklama": s["metin"] or None, "etiket": s["etiket"] or None, "gun": s["gun"], "enlem": s["konum"][1], "boylam": s["konum"][0]} for s in y["duraklar"]]
            return {a: b for a, b in k.items() if b is not None}
        self.yaz("api/yazilar.json", json.dumps({"site": ay["site_adi"], "url": self.url, "dil": "tr", "yazar": ay["yazar"]["ad"],
                                                 "guncelleme": max((y["guncel"] for y in Y if y["guncel"]), default=None).isoformat() if Y else None,
                                                 "adet": len(Y), "yazilar": [kayit(y) for y in Y]}, ensure_ascii=False, indent=1))

    def yazi(self, y):
        yol = f"blog/{y['slug']}/"
        acik = aciklama(y)
        if y["kendi"]:
            return self.kendi_yazi(y, yol, acik)
        ay, v = self.ay, y["v"]
        H = v.get("harita")

        if y["slaytlar"]:
            n = len(y["slaytlar"])
            medya = f'<div class="galeri" aria-roledescription="carousel" aria-label="{e(y["baslik"])} · {n} görsel"><div class="serit" tabindex="0">' + "".join(
                f'<img src="{e(s)}" width="{POST[0]}" height="{POST[1]}" alt="{e(y["baslik"])} · {i + 1}/{n}" {"fetchpriority=high" if i == 0 else "loading=lazy"} decoding="async">'
                for i, s in enumerate(y["slaytlar"])) + f'</div><span class="sayac" aria-hidden="true">1 / {n}</span>' + \
                (f'<button class="ok onceki" type="button" aria-label="Önceki görsel" hidden>‹</button><button class="ok sonraki" type="button" aria-label="Sonraki görsel">›</button><div class="noktalar" aria-hidden="true">' + "<i></i>" * n + "</div>" if n > 1 else "") + "</div>"
            lcp = y["slaytlar"][0]
        elif y["video"]:
            # Yazı sayfasında <video> öğesi yok: Google videoyu burada bulursa "Video, izleme sayfasında yer almıyor" diye
            # raporluyor (video yazının ana içeriği değil). Kapak + oynat düğmesi; tıklayınca video aynı yerde açılır (site/video.js).
            # Videonun dizine girdiği yer izleme sayfası: blog/<slug>/video/.
            medya = (f'<div class="vkutu" style="--poster:url(\'{e(y["kapak"])}\')"><button class="voynat" type="button" data-video="{e(y["video"])}" aria-label="{e(y["baslik"])} videosunu oynat">'
                     f'<img src="{e(y["kapak"])}" width="1080" height="1920" alt="{e(y["kapak_alt"] or y["baslik"])}" fetchpriority="high" decoding="async"><span class="voynat-ikon" aria-hidden="true"></span></button></div>')
            lcp = y["kapak"]
        elif y["kapak"]:
            medya = f'<img src="{e(y["kapak"])}" width="{POST[0]}" height="{POST[1]}" alt="{e(y["kapak_alt"])}" fetchpriority="high">'
            lcp = y["kapak"]
        else:
            medya, lcp = "", None

        harita, ek_bas, yerler = "", "", []
        if H and H.get("duraklar"):
            D = H["duraklar"]
            sehir = "" if H.get("cikis") else ", " + (H.get("sehir") or "")
            renk = lambda s: (H.get("kategoriler", {}).get(s.get("kat"), {}) or {}).get("renk", "#A9561A")
            tumu = ""
            if not H.get("cikis") and len(D) > 1:
                tumu = f'<a class="btn rota-btn" target="_blank" rel="noopener" href="{e(rota_linki([s["konum"] for s in D]))}">{IKON_ROTA}Tüm rotayı Google Haritalar\'da aç</a>'
            veri = {"duraklar": [{"ad": s["ad"], "konum": s["konum"], "renk": renk(s)} for s in D], "cikis": H.get("cikis")}
            gm = lambda q: "https://www.google.com/maps/search/?api=1&query=" + quote(q)
            harita = f"""<section aria-labelledby="duraklar-b" class="harita-bolum">
<div class="hb-bas"><h2 id="duraklar-b">{len(D)} durak</h2>{tumu}</div>
<div id="harita" role="img" aria-label="{e(y["baslik"])} haritası"></div>
<script type="application/json" id="harita-veri">{json.dumps(veri, ensure_ascii=False).replace("</", "<\\/")}</script>
<ol class="duraklar">{"".join(f'''<li><span class="no" style="background:{e(renk(s))}">{i + 1}</span>
<div><h3 class="dad">{e(s["ad"])}</h3>{f'<span class="det">{e(s["etiket"])}</span>' if s.get("etiket") else ""}<p class="dmet">{e(s.get("metin", ""))}</p></div>
<a class="git" target="_blank" rel="noopener" href="{e(gm(s["ad"] + sehir))}">Haritada aç ↗</a></li>''' for i, s in enumerate(D))}</ol>
</section>"""
            yerler = [{"@type": "Place", "name": s["ad"], "geo": {"@type": "GeoCoordinates", "latitude": s["konum"][1], "longitude": s["konum"][0]},
                       **({"address": {"@type": "PostalAddress", "addressLocality": H.get("sehir")}} if H.get("sehir") and not H.get("cikis") else {})} for s in D]

        parcalar = []
        for t_, m in paragraflar(v):
            if t_ == "h":
                parcalar.append(f"<h2>{e(m)}</h2>")
            elif t_ in ("ol", "ul"):
                parcalar.append(f"<{t_}>" + "".join(f"<li>{e(x)}</li>" for x in m) + f"</{t_}>")
            else:
                parcalar.append("<p>" + e(m).replace("\n", "<br>") + "</p>")
        ek_html, ek_toc = self.markdown_html(y["ek"]) if y.get("ek") else ("", [])  # ek/<slug>.md: Instagram metnini genişleten rehber bölümü
        parcalar.append(ek_html)
        if v.get("soru"):
            parcalar.append(f'<p class="soru">{e(v["soru"])}</p>')

        metin = "".join(parcalar)
        kelime = len(re.sub(r"<[^>]+>", " ", harita + metin).split())
        govde, ks = self.detay(y, yol, medya=medya, medya_cls="dikey" if y["video"] else "kare", kelime=kelime, toc=ek_toc,
                               govde=f"""{harita}
<div class="yazi">{metin}</div>
{f'<p class="kredi">{e(v["fotograf_kredisi"])}</p>' if v.get("fotograf_kredisi") else ""}""",
                               sonra=f"""{f'<script src="{self.yol("site/harita.js")}?v={self.surum}" defer></script>' if harita else ""}
{f'<script src="{self.yol("site/galeri.js")}?v={self.surum}" defer></script>' if len(y["slaytlar"]) > 1 else ""}
{f'<script src="{self.yol("site/video.js")}?v={self.surum}" defer></script>' if y["video"] and not y["slaytlar"] else ""}
<script src="{self.yol("site/paylas.js")}?v={self.surum}" defer></script>""")

        m = self.makale_sema(y, yol, acik, kelime)
        if yerler:
            m["mentions"] = yerler
        # Video şeması ve video site haritası ayrı izleme sayfasında (blog/<slug>/video/): Google videoyu ancak
        # sayfanın ana içeriği olduğunda dizine ekliyor; yazı sayfası metin ağırlıklı kalıyor.
        vid = None
        if y["video"] and y["tarih"]:
            self.video_sayfasi(y, yol, acik)
        baslik = y["baslik"]
        if y["konum"] and y["konum"].split(",")[0].lower() not in y["baslik"].lower():
            # aranan yer adı başlıkta kalsın: önce "Şehir, Ülke", sığmazsa yalnızca şehir; o da sığmazsa yalnızca başlık
            for k in (y["konum"], y["konum"].split(",")[0].strip()):
                aday = f'{y["baslik"]} · {k}'
                if len(sayfa_basligi(aday, ay["kisa_ad"])) > len(aday):
                    baslik = aday
                    break

        self.yaz(yol + "index.html", self.sayfa(yol=yol, baslik=y["seo_baslik"] or sayfa_basligi(baslik, ay["kisa_ad"]), aciklama=acik, govde=govde, gorsel=y["kapak"], gorsel_wh=y["kapak_wh"],
                                               gorsel_alt=y["kapak_alt"], tur="article", ek_bas=self.ek_meta(y) + ek_bas, sema=[ks, m] + ([faq_sema(ek_html)] if faq_sema(ek_html) else []), aktif=y["kat"], lcp=lcp, tema=self.renk(y["kat"]),
                                               sitemap=(y["guncel"], y["kapak"], vid)))

    def video_sayfasi(self, y, yol, acik):
        """Videonun ana içerik olduğu izleme sayfası: blog/<slug>/video/.
        noindex: sayfada video dışında birkaç cümle var; AdSense "düşük değerli içerik" saymasın diye arama ve site haritası dışında."""
        ay, vyol = self.ay, yol + "video/"
        krt, ks = self.kirinti([("Ana sayfa", ""), (y["konu"], f'kategori/{y["kat"]}/'), (y["baslik"], yol), ("Video", vyol)])
        t = y["tarih"]
        aciklama_v = kisalt(f'{y["baslik"]} videosu' + (f' · {y["konum"]}' if y["konum"] else "") + ". " + acik, 158)
        govde = f"""{krt}
<article class="izle">
<div class="izle-video"><div class="vkutu" style="--poster:url('{e(y["kapak"])}')"><video controls playsinline preload="metadata" poster="{e(y["kapak"])}" src="{e(y["video"])}" width="1080" height="1920" aria-label="{e(y["baslik"])} videosu"></video></div></div>
<div class="izle-bilgi">
<p class="cipler"><a class="cip" style="--tema:{self.renk(y["kat"])}" href="{self.yol("kategori/" + y["kat"] + "/")}"><i></i>{e(y["konu"])}</a><span class="cip">Video</span></p>
<h1>{e(y["baslik"])}</h1>
<p class="imza"><img src="{self.yol(ay["yazar"]["foto"])}" width="36" height="36" alt="" loading="lazy"><span><a href="{self.yol("hakkimda/")}" rel="author">{e(ay["yazar"]["ad"])}</a> · <time datetime="{t.isoformat()}">{tarih_tr(t)}</time>{" · " + e(y["konum"]) if y["konum"] else ""}</span></p>
<p class="izle-acik">{e(acik)}</p>
<a class="btn" href="{self.yol(yol)}">Rehberin tamamını oku →</a>
{self.paylas(y, vyol)}
</div>
</article>
<script src="{self.yol("site/paylas.js")}?v={self.surum}" defer></script>"""
        sema = {"@context": "https://schema.org", "@type": "VideoObject", "@id": self.tam(vyol) + "#video", "name": y["baslik"], "description": acik,
                "thumbnailUrl": [y["kapak"]] if y["kapak"] else [], "uploadDate": t.isoformat(), "contentUrl": y["video"], "embedUrl": self.tam(vyol),
                "inLanguage": "tr-TR", "author": {"@id": self.tam("hakkimda/#kisi")}, "isPartOf": {"@type": "BlogPosting", "url": self.tam(yol), "headline": y["baslik"]}}
        self.yaz(vyol + "index.html", self.sayfa(yol=vyol, baslik=sayfa_basligi(f'{y["baslik"]} (video)', ay["kisa_ad"]), aciklama=aciklama_v, govde=govde,
                                                gorsel=y["kapak"], gorsel_wh=y["kapak_wh"], gorsel_alt=y["kapak_alt"], tur="video.other", sema=[ks, sema],
                                                aktif=y["kat"], lcp=y["kapak"], tema=self.renk(y["kat"]), index=False))

    def markdown_html(self, metin):
        import markdown
        from markdown.extensions.toc import TocExtension
        md = markdown.Markdown(extensions=["extra", "sane_lists", TocExtension(slugify=lambda s, sep: slugla(s), toc_depth="2-3", permalink=False)], output_format="html")
        h = md.convert(metin or "")
        gor = self.gor

        def img(m):
            etiket = m.group(0)
            src = re.search(r'src="([^"]+)"', etiket).group(1)
            a = gor.ad(src) if "gorseller/" in src else None
            if a:
                etiket = etiket.replace(f'src="{src}"', f'src="{gor.url(src)}"')
                if a in gor.boyut and "width=" not in etiket:
                    w, hh = gor.boyut[a][0]
                    etiket = etiket.replace("<img ", f'<img width="{w}" height="{hh}" ', 1)
            return etiket.replace("<img ", '<img loading="lazy" decoding="async" ', 1)
        h = re.sub(r"<img [^>]*>", img, h)
        h = re.sub(r'<p>(<img [^>]*?title="([^"]*)"[^>]*>)</p>', r"<figure>\1<figcaption>\2</figcaption></figure>", h)
        h = re.sub(r"<p>(<img [^>]*>)</p>", r"<figure>\1</figure>", h)
        # Art arda üç görsel: mozaik (ilki büyük, diğer ikisi yanında üst üste); iki görsel yan yana (ikili);
        # tek görseller sırayla sağa/sola, yazı yanından akar.
        h = re.sub(r"<figure>((?:(?!</figure>).)*)</figure>\s*<figure>((?:(?!</figure>).)*)</figure>\s*<figure>((?:(?!</figure>).)*)</figure>",
                   r'<div class="uclu"><figure class="cift">\1</figure><figure class="cift">\2</figure><figure class="cift">\3</figure></div>', h, flags=re.S)
        h = re.sub(r"<figure>((?:(?!</figure>).)*)</figure>\s*<figure>((?:(?!</figure>).)*)</figure>",
                   r'<div class="ikili"><figure class="cift">\1</figure><figure class="cift">\2</figure></div>', h, flags=re.S)
        # tek görseller: yazının arasında tam genişlik (yan yana akan dar görseller listeleri ve kısa paragrafları bozuyordu);
        # dikey görseller ortada ve daha dar
        def tek(m):
            icerik = m.group(1)
            w, hh = re.search(r'width="(\d+)"', icerik), re.search(r'height="(\d+)"', icerik)
            dikey = w and hh and int(hh.group(1)) > int(w.group(1))
            return f'<figure class="tek{" dikey" if dikey else ""}">{icerik}</figure>'
        h = re.sub(r"<figure>((?:(?!</figure>).)*)</figure>", tek, h, flags=re.S)
        h = re.sub(r'<a href="(https?://(?!' + re.escape(urlparse(self.url).netloc) + r')[^"]+)"', r'<a href="\1" target="_blank" rel="noopener"', h)
        # "Sık sorulanlar" bölümü: her soru tıklanınca açılan bir kutu (details). h3 summary içinde kalır,
        # böylece içindekiler bağlantıları ve FAQPage şeması aynı şekilde çalışır.
        def sss(m):
            govde = re.sub(r'(<h3[^>]*>.*?</h3>)((?:(?!<h3[ >]).)*)',
                           lambda q: f'<details class="sss"><summary>{q.group(1)}</summary><div class="sss-cevap">{q.group(2).strip()}</div></details>', m.group(2), flags=re.S)
            return m.group(1) + '<div class="sss-liste">' + govde + "</div>"
        h = re.sub(r'(<h2[^>]*>\s*[Ss][ıIiİ]k\s+[Ss]orul[^<]*</h2>)(.*?)(?=<h2[^>]*>|\Z)', sss, h, count=1, flags=re.S)
        return h, md.toc_tokens

    def harita_bolumu(self, y, baslik="Haritadaki duraklar"):
        """Kendi yazıları için harita + durak listesi. Çok günlü rotada gün sekmeleri; numaralar her gün 1'den başlar."""
        D = y["duraklar"]
        gm = lambda q: "https://www.google.com/maps/search/?api=1&query=" + quote(q)
        gunler = sorted({s["gun"] for s in D if s["gun"]})
        cok = len(gunler) > 1
        gruplar = [(g, [(i, s) for i, s in enumerate(D) if s["gun"] == g]) for g in gunler] if cok else [(None, list(enumerate(D)))]
        if cok and any(not s["gun"] for s in D):
            gruplar.append((0, [(i, s) for i, s in enumerate(D) if not s["gun"]]))
        no = {}
        for g, ss in gruplar:
            for n, (i, _) in enumerate(ss):
                no[i] = n + 1
        cizgi = [(g, [s["konum"] for _, s in ss]) for g, ss in gruplar]
        cizgi = [(g, c) for g, c in cizgi if len(c) > 1]
        veri = {"duraklar": [{"ad": s["ad"], "konum": s["konum"], "renk": s["renk"], "no": no[i], "gun": s["gun"] or 0} for i, s in enumerate(D)],
                "cizgiler": [c for _, c in cizgi], "cizgi_gunleri": [g or 0 for g, _ in cizgi]}
        renk = lambda g: GUN_RENK[(g - 1) % len(GUN_RENK)] if g else "#8E8E93"
        gad = lambda g: f"{g}. gün" if g else "Diğer"
        ikon_pin = '<svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true"><path fill="currentColor" d="M12 2a7 7 0 0 0-7 7c0 5.2 7 13 7 13s7-7.8 7-13a7 7 0 0 0-7-7Zm0 9.5A2.5 2.5 0 1 1 12 6.5a2.5 2.5 0 0 1 0 5Z"/></svg>'
        ikon_dis = '<svg viewBox="0 0 24 24" width="17" height="17" aria-hidden="true"><path fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" d="M14 4h6v6M20 4l-9 9M18 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h5"/></svg>'
        sekmeler = ""
        if cok:
            sekmeler = '<div class="sekmeler" role="tablist" aria-label="Günler" hidden>' + "".join(
                f'<button type="button" role="tab" data-gun="{g}" aria-selected="false" style="--g:{renk(g)}"><i></i>{gad(g)}<small>{len(ss)} durak</small></button>'
                for g, ss in gruplar) + '<button type="button" role="tab" data-gun="hepsi" aria-selected="false">Tümü</button></div>'

        def satir(i, s):
            det = f'<span class="det">{e(s["etiket"])}</span>' if s["etiket"] else ""
            return (f'<li data-i="{i}"><span class="no" style="background:{e(s["renk"])}">{no[i]}</span>'
                    f'<div class="dbilgi"><h4 class="dad">{e(s["ad"])}</h4>{det}'
                    f'<p class="dmet">{e(s["metin"])}</p></div>'
                    f'<div class="islem"><button type="button" class="goster" aria-label="{e(s["ad"])}: haritada göster" title="Haritada göster" hidden>{ikon_pin}</button>'
                    f'<a class="dis" target="_blank" rel="noopener" href="{e(gm(s["ad"] + ", " + y["sehir"]))}" aria-label="{e(s["ad"])}: Google Haritalar\'da aç" title="Google Haritalar\'da aç">{ikon_dis}</a></div></li>')
        liste = "".join(
            (f'<section class="gun" data-gun="{g}" style="--g:{renk(g)}"><h3 class="gun-bas"><i></i>{gad(g)}<span>{len(ss)} durak</span>'
             + (f'<a class="gun-rota" target="_blank" rel="noopener" href="{e(rota_linki([s["konum"] for _, s in ss]))}">{IKON_ROTA}Bu günün rotası</a>' if len(ss) > 1 else "")
             + '</h3>' if cok else '<section class="gun">')
            + '<ol class="rota-liste">' + "".join(satir(i, s) for i, s in ss) + "</ol></section>"
            for g, ss in gruplar)
        tum = rota_linki([s["konum"] for s in D])
        tumu = f'<a class="btn rota-btn" target="_blank" rel="noopener" href="{e(tum)}">{IKON_ROTA}Tüm rotayı Google Haritalar\'da aç</a>' if tum else ""
        return f"""<section aria-labelledby="duraklar-b" class="harita-bolum rota">
<div class="hb-bas"><h2 id="duraklar-b">{e(baslik)}</h2>{tumu}</div>
{sekmeler}
<div id="harita" role="img" aria-label="{e(y["baslik"])} haritası"></div>
<script type="application/json" id="harita-veri">{json.dumps(veri, ensure_ascii=False).replace("</", "<\\/")}</script>
<div class="gunler">{liste}</div>
</section>"""

    def kendi_yazi(self, y, yol, acik):
        ay, k = self.ay, y["kendi"]
        govde_html, toc = self.markdown_html(k.get("body"))
        kelime = len(re.sub(r"<[^>]+>", " ", govde_html).split())
        # "Kısaca ...:" kalın paragrafı ve hemen altındaki liste yan panele taşınır (yazının özeti)
        kisaca = ""
        km = re.search(r"<p><strong>(Kısaca[^<]*?):?</strong></p>\s*(<ul>.*?</ul>)", govde_html, re.S)
        if km:
            kisaca = f'<p class="k">{e(html.unescape(km.group(1)).rstrip(":"))}</p>{km.group(2)}'
            govde_html = govde_html.replace(km.group(0), "", 1)
        kapak = ""
        if y["kapak"]:
            boy = f' width="{y["kapak_wh"][0]}" height="{y["kapak_wh"][1]}"' if y["kapak_wh"] else ""
            kapak = f'<img src="{e(y["kapak"])}"{boy} alt="{e(y["kapak_alt"])}" fetchpriority="high">'
        if y["duraklar"]:
            hb = self.harita_bolumu(y)
            if "<p>[harita]</p>" in govde_html:
                govde_html = govde_html.replace("<p>[harita]</p>", '</div>' + hb + '<div class="yazi">', 1)
            else:
                govde_html = '</div>' + hb + '<div class="yazi">' + govde_html
        govde, ks = self.detay(y, yol, medya=kapak, medya_cls="genis", kelime=kelime, kisaca=kisaca, toc=toc,
                               govde=f'<div class="yazi">{govde_html}</div>'.replace('<div class="yazi"></div>', ""),
                               sonra=f"""{f'<script src="{self.yol("site/harita.js")}?v={self.surum}" defer></script>' if y["duraklar"] else ""}
{f'<script src="{self.yol("site/buyut.js")}?v={self.surum}" defer></script>' if "<figure" in govde_html else ""}
<script src="{self.yol("site/paylas.js")}?v={self.surum}" defer></script>""")
        m = self.makale_sema(y, yol, acik, kelime)
        if y["duraklar"]:
            m["mentions"] = [{"@type": "Place", "name": s["ad"], "geo": {"@type": "GeoCoordinates", "latitude": s["konum"][1], "longitude": s["konum"][0]},
                              "address": {"@type": "PostalAddress", "addressLocality": y["sehir"], **({"addressCountry": y["dest"]} if y["dest"] else {})}} for s in y["duraklar"]]
        faq = faq_sema(govde_html)
        self.yaz(yol + "index.html", self.sayfa(yol=yol, baslik=y["seo_baslik"] or sayfa_basligi(y["baslik"], ay["kisa_ad"]), aciklama=acik, govde=govde, gorsel=y["kapak"], gorsel_wh=y["kapak_wh"],
                                               gorsel_alt=y["kapak_alt"], tur="article", ek_bas=self.ek_meta(y), sema=[ks, m] + ([faq] if faq else []), aktif=y["kat"], lcp=y["kapak"], tema=self.renk(y["kat"]),
                                               sitemap=(y["guncel"], y["kapak"], None)))

    # ----- ekler -----
    def ekler(self, simdi, indexnow_dosya=None):
        ay, Y = self.ay, self.yazilar
        self.yaz("rota.html", f"""<!doctype html><html lang="tr"><head><meta charset="utf-8"><meta name="robots" content="noindex"><title>Yönlendiriliyor…</title>
<script>var r=new URLSearchParams(location.search).get('r');location.replace('{self.yol()}'+(r&&/^[a-z0-9-]+$/.test(r)?'blog/'+r+'/':''));</script>
</head><body><a href="{self.yol()}">{e(ay["site_adi"])}</a></body></html>
""")
        self.yaz("404.html", self.sayfa(yol="404.html", baslik=f"Sayfa bulunamadı · {ay['site_adi']}", aciklama=ay["aciklama"], index=False,
                                        govde=f'<section class="giris kucuk"><p class="k">404</p><h1>Bu sayfa bulunamadı</h1><p class="alt">Aradığın yazı taşınmış ya da henüz yayınlanmamış olabilir.</p><a class="btn" href="{self.yol()}">Son yazılara dön</a></section>{self.izgara(Y[:4])}'))
        self.yaz("robots.txt", f"# Arama motorları ve yapay zekâ tarayıcıları serbest. Yapay zekâ için özet: {self.tam('llms.txt')}\nUser-agent: *\nAllow: /\nDisallow: {self.yol('admin/')}\n\nSitemap: {self.tam('sitemap.xml')}\nSitemap: {self.tam('news-sitemap.xml')}\n")
        self.yaz("site.webmanifest", json.dumps({"name": f'{ay["site_adi"]} · {ay.get("site_turu", "")}', "short_name": ay["kisa_ad"], "lang": "tr", "start_url": self.yol(),
                                                 "display": "browser", "background_color": "#ffffff", "theme_color": "#ffffff",
                                                 "icons": [{"src": self.yol("site/img/apple-touch-icon.png"), "sizes": "180x180", "type": "image/png"},
                                                           {"src": self.yol("site/img/ikon-512.png"), "sizes": "512x512", "type": "image/png"}]}, ensure_ascii=False))
        if ay.get("indexnow_anahtari"):
            self.yaz(f'{ay["indexnow_anahtari"]}.txt', ay["indexnow_anahtari"])

        # site haritası (görsel + video uzantılı)
        sm = ['<?xml version="1.0" encoding="UTF-8"?>',
              '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:image="http://www.google.com/schemas/sitemap-image/1.1" xmlns:video="http://www.google.com/schemas/sitemap-video/1.1">']
        for yol, lastmod, gorsel, vid in self.sayfalar:
            s = f"<url><loc>{e(self.tam(yol))}</loc>" + (f"<lastmod>{lastmod.isoformat()}</lastmod>" if lastmod else "")
            if gorsel:
                s += f"<image:image><image:loc>{e(gorsel)}</image:loc></image:image>"
            if vid:
                s += (f"<video:video><video:thumbnail_loc>{e(vid['kapak'])}</video:thumbnail_loc><video:title>{e(vid['baslik'])}</video:title>"
                      f"<video:description>{e(aciklama(vid))}</video:description><video:content_loc>{e(vid['video'])}</video:content_loc>"
                      f"<video:publication_date>{vid['tarih'].isoformat()}</video:publication_date><video:family_friendly>yes</video:family_friendly></video:video>")
            sm.append(s + "</url>")
        sm.append("</urlset>")
        self.yaz("sitemap.xml", "\n".join(sm) + "\n")

        # Google News site haritası: son 2 gün
        ns = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">']
        for y in Y:
            if y["tarih"] and simdi - y["tarih"] <= timedelta(days=2):
                ns.append(f"<url><loc>{e(self.tam('blog/' + y['slug'] + '/'))}</loc><news:news><news:publication><news:name>{e(ay['site_adi'])}</news:name><news:language>tr</news:language></news:publication>"
                          f"<news:publication_date>{y['tarih'].isoformat()}</news:publication_date><news:title>{e(y['baslik'])}</news:title></news:news></url>")
        ns.append("</urlset>")
        self.yaz("news-sitemap.xml", "\n".join(ns) + "\n")

        # RSS
        en_yeni = next((y["guncel"] for y in Y if y["guncel"]), None)
        og = []
        for y in Y[:30]:
            link = self.tam("blog/" + y["slug"] + "/")
            og.append(f"<item><title>{e(y['baslik'])}</title><link>{e(link)}</link><guid isPermaLink=\"true\">{e(link)}</guid>"
                      + (f"<pubDate>{format_datetime(y['tarih'])}</pubDate>" if y["tarih"] else "")
                      + f"<dc:creator>{e(ay['yazar']['ad'])}</dc:creator><category>{e(y['seri'])}</category><description>{e(aciklama(y))}</description>"
                      + (f'<media:content url="{e(y["kapak"])}" medium="image"/>' if y["kapak"] else "") + "</item>")
        self.yaz("feed.xml", f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:media="http://search.yahoo.com/mrss/"><channel>
<title>{e(ay['site_adi'])} · {e(ay.get('site_turu', ''))}</title><link>{e(self.url)}</link><description>{e(ay['aciklama'])}</description><language>tr</language>
<atom:link href="{e(self.tam('feed.xml'))}" rel="self" type="application/rss+xml"/>
{f"<lastBuildDate>{format_datetime(en_yeni)}</lastBuildDate>" if en_yeni else ""}
{"".join(og)}
</channel></rss>
""")

        # IndexNow (Bing, Yandex...): son 75 dakikada yayına giren ya da güncellenen yazılar
        if indexnow_dosya:
            yeni = [y for y in Y if y["guncel"] and timedelta(0) <= simdi - y["guncel"] <= timedelta(minutes=75)]
            urller = [self.tam("blog/" + y["slug"] + "/") for y in yeni]
            if urller:
                urller += [self.url] + sorted({self.tam(f"kategori/{k}/") for y in yeni for k in y["katlar"]})
            Path(indexnow_dosya).write_text("\n".join(urller), encoding="utf-8")


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--veri", default=str(KOK.parent / "ugrkrakas-social"), help="ugrkrakas-social klasörü")
    a.add_argument("--cikti", default=str(KOK / "_site"))
    a.add_argument("--site-url", default=os.environ.get("SITE_URL"), help="ayarlar.json'daki site_url yerine")
    a.add_argument("--indexnow", help="IndexNow'a bildirilecek adresleri bu dosyaya yaz")
    g = a.parse_args()
    ay = json.loads((KOK / "uretici/ayarlar.json").read_text(encoding="utf-8"))
    if g.site_url:
        ay["site_url"] = g.site_url
    if os.environ.get("VERI_URL"):
        ay["veri_url"] = os.environ["VERI_URL"]
    ay["site_url"] = ay["site_url"].rstrip("/") + "/"
    ay["veri_url"] = ay["veri_url"].rstrip("/") + "/"
    simdi = datetime.strptime(os.environ["SIMDI"], "%Y-%m-%d %H:%M").replace(tzinfo=TR) if os.environ.get("SIMDI") else datetime.now(TR)

    cikti = Path(g.cikti)
    if cikti.exists():
        shutil.rmtree(cikti)
    shutil.copytree(KOK / "site", cikti / "site", ignore=shutil.ignore_patterns("favicon.ico"))
    shutil.copy(KOK / "site/favicon.ico", cikti / "favicon.ico")
    shutil.copytree(KOK / "admin", cikti / "admin")
    (cikti / ".nojekyll").touch()
    gor = Gorseller(ay, cikti)

    kendi = kendi_yazilar(ay, simdi, gor)
    ayni = {y["slug"] for y in kendi}
    yazilar = sorted(kendi + [y for y in sosyal_yazilar(Path(g.veri), ay, simdi, cikti) if y["slug"] not in ayni],
                     key=lambda y: (y["tarih"] or ESKI, y["slug"]), reverse=True)
    if not yazilar:
        sys.exit("Yayında yazı yok; site üretilmedi.")

    surum = hashlib.sha1(b"".join((KOK / "site" / f).read_bytes() for f in ("stil.css", "harita.js", "galeri.js", "sonsuz.js", "paylas.js", "buyut.js"))).hexdigest()[:8]
    s = Site(ay, yazilar, cikti, surum, gor)
    sys.modules.setdefault("olustur", sys.modules[__name__])  # vize.py yardımcıları buradan alır
    import vize
    vizeler = vize.yukle(Path(g.veri))
    if vizeler:
        s.vize = vize.Vize(s, vizeler)
    s.anasayfa()
    for k, (ad, _) in s.kategoriler:
        s.kategori(k, ad)
    for k, (ad, _) in s.destinasyonlar:
        s.destinasyon(k, ad)
    s.destinasyon_dizini()
    s.arsiv()
    s.hakkimda()
    s.gizlilik()
    s.iletisim()
    s.arama()
    for y in yazilar:
        s.yazi(y)
    if s.vize:
        s.vize.uret()
    s.ekler(simdi, g.indexnow)
    s.makine_okunur()
    # Cloudflare Pages önbellek kuralları: tekrar gelen ziyaretçide görseller ve stil yeniden indirilmesin (hız / Core Web Vitals)
    (cikti / "_headers").write_text(
        "/medya/*\n  Cache-Control: public, max-age=604800\n"
        "/gorseller/*\n  Cache-Control: public, max-age=604800\n"
        "/site/*\n  Cache-Control: public, max-age=2592000\n"
        # Search Console: akışlar ve makine verileri arama sonuçlarına girmesin
        "/feed.xml\n  X-Robots-Tag: noindex\n/feed.json\n  X-Robots-Tag: noindex\n/api/*\n  X-Robots-Tag: noindex\n", encoding="utf-8")
    # Yayından geçici olarak alınan yazılar (taslak: true + yonlendir: /hedef/): eski adres hedefe geçici (302) yönlensin, 404 vermesin
    yon = taslak_yonlendirmeler() + [(a, b) for a, b in (ay.get("gizli_icerik") or {}).items() if re.fullmatch(r"/[a-z0-9/_-]*", str(b))]
    if yon:
        (cikti / "_redirects").write_text("".join(f"/blog/{a}/ {b} 302\n/blog/{a}/* {b} 302\n" for a, b in yon), encoding="utf-8")
    print(f"{len(yazilar)} yazı ({len(kendi)} kendi), {len(s.kategoriler)} kategori, {len(s.destinasyonlar)} ülke, {len(vizeler)} vize sayfası -> {cikti}")


if __name__ == "__main__":
    main()
