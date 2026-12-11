"""Vize rehberi: ugrkrakas-social/site/vize/<slug>.json -> vize/ (dizin) ve vize/<slug>/ (ülke sayfaları).

Şema: ugrkrakas-social/site/vize/_sema.md. Hedef okuyucu Türk vatandaşı (umuma mahsus pasaport).
Sayfalar takvime bağlı değildir; veri deposunda olan her dosya yayındadır.
"""
import json, re, sys
from datetime import date, datetime
from urllib.parse import urlparse

SEKIL = {  # ana başvuru yolu: ad, kısa ad, renk
    "konsolosluk": ("Konsolosluk vizesi", "Konsolosluk", "#FF9F0A"),
    "e-vize": ("E-vize", "E-vize", "#0A84FF"),
    "kapida": ("Kapıda vize", "Kapıda vize", "#30B158"),
    "eta": ("Elektronik seyahat izni (ETA)", "ETA", "#5E5CE6"),
}
CEVAP_RENK = {"Evet": "#30B158", "Mümkün": "#0A84FF", "Nadiren": "#FF9F0A", "Hayır": "#FF453A"}
BOLGE_SIRA = ["Avrupa", "Asya", "Orta Doğu", "Afrika", "Kuzey Amerika", "Orta ve Güney Amerika", "Karayipler", "Okyanusya"]
HIZLI = [("vize_tipi", "Vize türü"), ("kalis", "Kalış süresi"), ("islem_suresi", "İşlem süresi"),
         ("ucret", "Ücret"), ("basvuru", "Nereye başvurulur"), ("en_erken_basvuru", "En erken başvuru")]


def yukle(veri):
    """site/vize/*.json -> ülke adına göre sıralı liste. Klasör yoksa boş liste."""
    from olustur import slugla
    klasor = veri / "site" / "vize"
    if not klasor.exists():
        return []
    liste = []
    for p in sorted(klasor.glob("*.json")):
        if p.name.startswith(("_", "index")):
            continue
        try:
            v = json.loads(p.read_text(encoding="utf-8"))
            v["slug"] = slugla(v.get("slug") or p.stem)
            v["kontrol"] = date.fromisoformat(str(v.get("son_kontrol"))[:10]) if v.get("son_kontrol") else None
            if not v.get("ulke"):
                raise ValueError("ulke alanı boş")
        except (ValueError, KeyError) as h:
            print(f"uyarı: vize/{p.name} okunamadı, atlandı: {h}", file=sys.stderr)
            continue
        liste.append(v)
    return sorted(liste, key=lambda v: slugla(v["ulke"]))


def bayrak(iso):
    iso = str(iso or "").upper()
    return "".join(chr(0x1F1E6 + ord(c) - 65) for c in iso) if re.fullmatch(r"[A-Z]{2}", iso) else ""


def guvenli_url(u):
    u = str(u or "").strip()
    return u if urlparse(u).scheme in ("http", "https") else ""


def zamanli(d):
    """date -> İstanbul öğlen datetime (sitemap lastmod, şema)."""
    from olustur import TR
    return datetime(d.year, d.month, d.day, 12, tzinfo=TR) if d else None


class Vize:
    def __init__(self, site, liste):
        self.s, self.liste = site, liste
        self.tema = site.renk("pratik-bilgi") if "pratik-bilgi" in site.konu else "#5AC8FA"
        self.ulke_dest = {k: ad for k, (ad, n) in site.destinasyonlar}

    # ----- yardımcılar -----
    def yol(self, v=None):
        return f"vize/{v['slug']}/" if v else "vize/"

    def rozet(self, v, kisa=True):
        from olustur import e
        ad, kad, renk = SEKIL.get(v.get("vize_sekli"), ("Vize", "Vize", "#8E8E93"))
        return f'<span class="vrozet" style="--r:{renk}"><i></i>{e(kad if kisa else ad)}</span>'

    def guncel(self):
        return max((v["kontrol"] for v in self.liste if v["kontrol"]), default=None)

    def dest_k(self, v):
        from olustur import slugla
        k = slugla(v["ulke"])
        return k if k in self.ulke_dest else None

    # ----- dizin -----
    def dizin(self):
        from olustur import e, kisalt, tarih_tr
        s, L = self.s, self.liste
        g = self.guncel()
        yil = g.year if g else datetime.now().year
        sayi = {k: sum(1 for v in L if v.get("vize_sekli") == k) for k in SEKIL}

        def satir(v):
            h = v.get("hizli") or {}
            return (f'<li data-ad="{e(v["ulke"].lower())} {e(str(v.get("ulke_en", "")).lower())}" data-sekil="{e(v.get("vize_sekli", ""))}">'
                    f'<a href="{s.yol(self.yol(v))}"><span class="bayrak" aria-hidden="true">{bayrak(v.get("iso"))}</span>'
                    f'<span class="vad"><b>{e(v["ulke"])} vizesi</b><small>{e(kisalt(h.get("kalis", ""), 60))}</small></span>{self.rozet(v)}</a></li>')

        populer = [v for v in L if v.get("populer")]
        pop_html = ""
        if populer:
            pop_html = ('<section aria-labelledby="pop" class="vpop"><h2 id="pop" class="bolum">En çok aranan vizeler</h2><div class="vpop-izgara">' + "".join(
                f'<a href="{s.yol(self.yol(v))}"><span class="bayrak" aria-hidden="true">{bayrak(v.get("iso"))}</span><b>{e(v["ulke"])}</b>'
                f'<small>{e(kisalt((v.get("hizli") or {}).get("ucret", ""), 46))}</small>{self.rozet(v)}</a>' for v in populer) + "</div></section>")

        bolgeler = {}
        for v in L:
            bolgeler.setdefault(v.get("bolge") or "Diğer", []).append(v)
        sira = sorted(bolgeler, key=lambda b: BOLGE_SIRA.index(b) if b in BOLGE_SIRA else 99)
        bolge_html = "".join(
            f'<section class="vbolge" aria-labelledby="b-{i}"><h2 id="b-{i}" class="bolum">{e(b)} <span>{len(bolgeler[b])}</span></h2><ul class="vliste">{"".join(satir(v) for v in bolgeler[b])}</ul></section>'
            for i, b in enumerate(sira))

        filtre = ('<div class="vara"><label class="vara-kutu"><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>'
                  '<input type="search" id="vara" placeholder="Ülke ara: Fransa, ABD, Hindistan…" autocomplete="off" aria-label="Ülke ara"></label>'
                  '<div class="filtre" role="group" aria-label="Başvuru yoluna göre süz"><button type="button" class="on" data-s="">Hepsi <span>' + str(len(L)) + '</span></button>' +
                  "".join(f'<button type="button" data-s="{k}">{e(SEKIL[k][1])} <span>{n}</span></button>' for k, n in sayi.items() if n) +
                  '</div></div><p class="bos" id="vbos" hidden>Bu ülkenin vize sayfası henüz yok.</p>')
        betik = """<script>(function(){var q=document.getElementById('vara'),f=document.querySelector('.vara .filtre'),sk='';
function tr(x){return x.toLocaleLowerCase('tr').normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').replace(/ı/g,'i')}
function uygula(){var a=tr(q.value.trim()),toplam=0;document.querySelectorAll('.vbolge').forEach(function(b){var n=0;b.querySelectorAll('li').forEach(function(li){var g=(!a||tr(li.dataset.ad).indexOf(a)>-1)&&(!sk||li.dataset.sekil===sk);li.hidden=!g;if(g)n++});b.hidden=!n;toplam+=n});
document.getElementById('vbos').hidden=!!toplam;var p=document.querySelector('.vpop');if(p)p.hidden=!!(a||sk)}
q.addEventListener('input',uygula);f.addEventListener('click',function(e){var b=e.target.closest('button');if(!b)return;sk=b.dataset.s;f.querySelectorAll('button').forEach(function(x){x.classList.toggle('on',x===b)});uygula()})})();</script>"""

        acik = (f"Türk vatandaşları için {len(L)} ülkenin vize rehberi: hangi ülkeye konsolosluk, e-vize ya da kapıda vize gerekir, "
                f"evraklar, randevu, ücretler ve adım adım başvuru.")
        krt, ks = s.kirinti([("Ana sayfa", ""), ("Vize rehberi", "vize/")])
        govde = f"""{krt}
<section class="konu-giris vgiris">
  <div>
    <p class="k">Pratik bilgi · Vize</p>
    <h1>Vize rehberi</h1>
    <p class="alt">Türk vatandaşı olarak, umuma mahsus (bordo) pasaportla gideceğin ülkeye nasıl vize alırsın? Evraklar, randevu, ücret ve süreç, ülke ülke.</p>
    <ul class="sayilar"><li><b>{len(L)}</b> ülke</li>{"".join(f'<li><b>{n}</b> {e(SEKIL[k][1].lower() if k != "eta" else "ETA")}</li>' for k, n in sayi.items() if n)}</ul>
  </div>
  <div class="vnot"><p><b>Nasıl okunur?</b></p><p>Her sayfada ana başvuru yolu renkli etiketle gösterilir: <span class="vrozet" style="--r:{SEKIL["konsolosluk"][2]}"><i></i>Konsolosluk</span> <span class="vrozet" style="--r:{SEKIL["e-vize"][2]}"><i></i>E-vize</span> <span class="vrozet" style="--r:{SEKIL["kapida"][2]}"><i></i>Kapıda vize</span> <span class="vrozet" style="--r:{SEKIL["eta"][2]}"><i></i>ETA</span></p>
  <p>Bilgiler resmi kaynaklardan derlendi{f", son kontrol {tarih_tr(g)}" if g else ""}. Başvurudan önce sayfadaki resmi bağlantıdan güncel durumu kontrol et.</p></div>
</section>
{filtre}
{pop_html}
{bolge_html}
{betik}"""
        sema = [ks, {"@context": "https://schema.org", "@type": "CollectionPage", "name": "Vize rehberi", "description": acik, "url": s.tam("vize/"), "inLanguage": "tr-TR",
                     "isPartOf": {"@id": s.tam("#site")}, "about": {"@type": "Thing", "name": "Türk vatandaşları için vize"},
                     **({"dateModified": zamanli(g).isoformat()} if g else {}),
                     "mainEntity": {"@type": "ItemList", "numberOfItems": len(L), "itemListElement": [
                         {"@type": "ListItem", "position": i + 1, "url": s.tam(self.yol(v)), "name": f'{v["ulke"]} vizesi'} for i, v in enumerate(L)]}}]
        s.yaz("vize/index.html", s.sayfa(yol="vize/", baslik=f"Vize Rehberi {yil}: Türk Vatandaşları İçin {len(L)} Ülke · {s.ay['site_adi']}", aciklama=kisalt(acik, 158),
                                         govde=govde, sema=sema, aktif="vize", tema=self.tema, sitemap=(zamanli(g), None, None)))

    # ----- ülke sayfası -----
    def sayfa(self, v):
        from olustur import e, kisalt, tarih_tr, slugla
        s, ay = self.s, self.s.ay
        yol = self.yol(v)
        h = v.get("hizli") or {}
        R = v.get("randevu") or {}
        U = v.get("uzun_sureli") or {}
        bolumler = []  # (id, başlık, html)

        if v.get("surec"):
            bolumler.append(("surec", "Başvuru adım adım", '<ol class="vadim">' + "".join(
                f'<li><h3>{e(x.get("baslik"))}</h3><p>{e(x.get("metin"))}</p></li>' for x in v["surec"]) + "</ol>"))
        if v.get("evraklar"):
            bolumler.append(("evraklar", "Gerekli evraklar", '<div class="vevrak">' + "".join(
                f'<div><h3>{e(gr.get("grup"))}</h3><ul>' + "".join(f"<li>{e(x)}</li>" for x in gr.get("liste") or []) + "</ul></div>" for gr in v["evraklar"]) + "</div>"))
        if R:
            url = guvenli_url(R.get("url"))
            merk = R.get("merkezler") or []
            bolumler.append(("randevu", "Randevu ve başvuru", f"""<div class="vkutu-bilgi">
{f'<p><b>Başvuru yeri:</b> {e(R.get("kurum"))}</p>' if R.get("kurum") else ""}
{f'<p><b>Merkezler:</b> {e(", ".join(merk))}</p>' if merk else ""}
{f'<p>{e(R.get("not"))}</p>' if R.get("not") else ""}
{f'<a class="btn" href="{e(url)}" target="_blank" rel="noopener">Resmi başvuru sayfası ↗</a>' if url else ""}
</div>"""))
        not_ = lambda x: f"<small>{e(x['not'])}</small>" if x.get("not") else ""
        if v.get("ucretler"):
            bolumler.append(("ucretler", "Ücretler", '<div class="vtablo"><table><thead><tr><th scope="col">Kalem</th><th scope="col">Tutar</th></tr></thead><tbody>' + "".join(
                f'<tr><th scope="row">{e(x.get("kalem"))}{not_(x)}</th><td>{e(x.get("tutar"))}</td></tr>'
                for x in v["ucretler"]) + '</tbody></table></div><p class="vkucuk">Tutarlar resmi para birimiyle yazıldı; kur ve harçlar değişebilir.</p>'))
        if v.get("vize_turleri"):
            bolumler.append(("turler", "Vize türleri", '<dl class="vturler">' + "".join(
                f'<div><dt>{e(x.get("ad"))}</dt><dd>{e(x.get("aciklama"))}</dd></div>' for x in v["vize_turleri"]) + "</dl>"))
        if U.get("metin"):
            c = U.get("cevap") or ""
            bolumler.append(("uzun", "Çok girişli ya da uzun süreli vize alınır mı?",
                             f'<div class="vcevap" style="--r:{CEVAP_RENK.get(c, "#8E8E93")}">{f"<b>{e(c)}</b>" if c else ""}<p>{e(U["metin"])}</p></div>'))
        if v.get("ipuclari"):
            bolumler.append(("ipuclari", "İpuçları", '<ul class="vipucu">' + "".join(f"<li>{e(x)}</li>" for x in v["ipuclari"]) + "</ul>"))
        if v.get("sss"):
            bolumler.append(("sss", "Sık sorulan sorular", '<div class="vsss">' + "".join(
                f'<details><summary>{e(x.get("soru"))}</summary><p>{e(x.get("cevap"))}</p></details>' for x in v["sss"]) + "</div>"))
        kaynaklar = [(x.get("ad"), guvenli_url(x.get("url"))) for x in v.get("kaynaklar") or []]
        if kaynaklar:
            bolumler.append(("kaynaklar", "Kaynaklar", '<ol class="vkaynak">' + "".join(
                f'<li><a href="{e(u)}" target="_blank" rel="noopener">{e(a)} ↗</a></li>' if u else f"<li>{e(a)}</li>" for a, u in kaynaklar) +
                "</ol>" + (f'<p class="vkucuk">Bilgiler {tarih_tr(v["kontrol"])} tarihinde bu kaynaklardan kontrol edildi. Kurallar ve ücretler sık değişir; başvurmadan önce resmi sayfaya bak.</p>' if v["kontrol"] else "")))

        uyari = f'<aside class="vuyari" role="note"><b>Seyahat uyarısı</b><p>{e(v["seyahat_uyarisi"])}</p></aside>' if v.get("seyahat_uyarisi") else ""
        hizli = '<dl class="vhizli">' + "".join(f"<div><dt>{e(ad)}</dt><dd>{e(h[k])}</dd></div>" for k, ad in HIZLI if h.get(k)) + "</dl>"
        icindekiler = '<nav class="icindekiler" aria-label="İçindekiler"><p class="k">İçindekiler</p><ul>' + "".join(
            f'<li><a href="#{i}">{e(b)}</a></li>' for i, b, _ in bolumler) + "</ul></nav>" if len(bolumler) >= 3 else ""
        icerik = "".join(f'<section aria-labelledby="{i}"><h2 id="{i}">{e(b)}</h2>{x}</section>' for i, b, x in bolumler)

        # iç bağlantılar: aynı gruptaki (Schengen) ya da aynı bölgedeki ülkeler, ülkenin gezi yazıları
        grup = v.get("grup") if v.get("grup") and v.get("grup") != "yok" else None
        komsu = [x for x in self.liste if x is not v and ((grup and x.get("grup") == grup) or (not grup and x.get("bolge") == v.get("bolge")))]
        komsu = sorted(komsu, key=lambda x: (not x.get("populer"), slugla(x["ulke"])))[:12]
        dk = self.dest_k(v)
        gezi = f'<a class="btn ikinci" href="{s.dest_yol(dk)}">{e(v["ulke"])} gezi {"yazıları" if s.dizinde(dk) else "yazısı"} →</a>' if dk else ""
        diger = ""
        if komsu:
            diger = (f'<section aria-labelledby="diger" class="vdiger"><h2 id="diger" class="bolum">{e(grup + " ülkeleri" if grup else (v.get("bolge") or "Bölgedeki") + " vizeleri")}</h2>'
                     '<div class="ulkeler">' + "".join(f'<a href="{s.yol(self.yol(x))}"><span class="bayrak" aria-hidden="true">{bayrak(x.get("iso"))}</span> {e(x["ulke"])}</a>' for x in komsu) +
                     f'</div><p class="hepsi"><a class="btn ikinci" href="{s.yol("vize/")}">Tüm vize rehberi ({len(self.liste)} ülke) →</a> {gezi}</p></section>')

        k = v.get("kontrol")
        krt, ks = s.kirinti([("Ana sayfa", ""), ("Vize rehberi", "vize/"), (f'{v["ulke"]} vizesi', yol)])
        ust = " · ".join(x for x in ["Vize rehberi", v.get("bolge"), grup] if x)
        govde = f"""{krt}
<article class="makale vize-sayfa">
<header class="rbas">
  <p class="k"><a href="{s.yol("vize/")}">{e(ust)}</a></p>
  <h1><span class="bayrak" aria-hidden="true">{bayrak(v.get("iso"))}</span> {e(v["ulke"])} vizesi</h1>
  <p class="alt">{e(v.get("ozet"))}</p>
  <p class="imza"><img src="{s.yol(ay["yazar"]["foto"])}" width="36" height="36" alt="" loading="lazy"><span><a href="{s.yol("hakkimda/")}" rel="author">{e(ay["yazar"]["ad"])}</a>{f' · Son kontrol: <time datetime="{k.isoformat()}">{tarih_tr(k)}</time>' if k else ""}</span></p>
  <p class="vust">{self.rozet(v, kisa=False)}</p>
</header>
{uyari}
{hizli}
{icindekiler}
<div class="yazi">{icerik}</div>
</article>
{diger}"""

        baslik = v.get("seo_baslik") or f'{v["ulke"]} Vizesi: Evraklar, Randevu, Ücret ve Süreç'
        acik = kisalt(v.get("seo_aciklama") or v.get("ozet") or baslik, 160)
        yazar = s.kisi()
        m = {"@context": "https://schema.org", "@type": "Article", "@id": s.tam(yol + "#yazi"), "mainEntityOfPage": {"@type": "WebPage", "@id": s.tam(yol)},
             "url": s.tam(yol), "headline": kisalt(baslik, 110), "description": acik, "inLanguage": "tr-TR", "articleSection": "Vize rehberi",
             "author": yazar, "publisher": {"@id": s.tam("hakkimda/#kisi")}, "isPartOf": {"@id": s.tam("#site")},
             "about": [{"@type": "Country", "name": v["ulke"], **({"alternateName": v["ulke_en"]} if v.get("ulke_en") else {})}, {"@type": "Thing", "name": "Vize"}],
             "audience": {"@type": "Audience", "audienceType": "Türk vatandaşları", "geographicArea": {"@type": "Country", "name": "Türkiye"}},
             "citation": [u for _, u in kaynaklar if u]}
        if k:
            m["dateModified"] = zamanli(k).isoformat()
            m["datePublished"] = zamanli(k).isoformat()
        sema = [ks, m]
        if v.get("sss"):
            sema.append({"@context": "https://schema.org", "@type": "FAQPage", "url": s.tam(yol), "inLanguage": "tr-TR", "mainEntity": [
                {"@type": "Question", "name": x["soru"], "acceptedAnswer": {"@type": "Answer", "text": x["cevap"]}} for x in v["sss"] if x.get("soru") and x.get("cevap")]})
        ek = (f'<meta property="article:modified_time" content="{zamanli(k).isoformat()}">' if k else "") + \
             f'<meta property="article:section" content="Vize rehberi"><link rel="alternate" type="text/markdown" title="Markdown" href="{s.tam(yol + "index.md")}">'
        s.yaz(yol + "index.html", s.sayfa(yol=yol, baslik=baslik, aciklama=acik, govde=govde, tur="article", ek_bas=ek, sema=sema, aktif="vize", tema=self.tema,
                                          sitemap=(zamanli(k), None, None)))
        s.yaz(yol + "index.md", self.md(v))

    # ----- makine okunur -----
    def md(self, v):
        s = self.s
        h = v.get("hizli") or {}
        sat = [f"# {v['ulke']} vizesi (Türk vatandaşları için)", "", f"> {v.get('ozet', '')}", "",
               f"- Ana başvuru yolu: {SEKIL.get(v.get('vize_sekli'), ('',))[0]}", f"- Adres: {s.tam(self.yol(v))}"]
        if v.get("son_kontrol"):
            sat.append(f"- Son kontrol: {v['son_kontrol']}")
        if v.get("seyahat_uyarisi"):
            sat += ["", f"**Seyahat uyarısı:** {v['seyahat_uyarisi']}"]
        sat += ["", "## Özet", ""] + [f"- **{ad}:** {h[k]}" for k, ad in HIZLI if h.get(k)]
        if v.get("surec"):
            sat += ["", "## Başvuru adım adım", ""] + [f"{i + 1}. **{x.get('baslik')}:** {x.get('metin')}" for i, x in enumerate(v["surec"])]
        for gr in v.get("evraklar") or []:
            sat += ["", f"## Evraklar: {gr.get('grup')}", ""] + [f"- {x}" for x in gr.get("liste") or []]
        R = v.get("randevu") or {}
        if R:
            sat += ["", "## Randevu ve başvuru", ""] + [x for x in [f"- Başvuru yeri: {R['kurum']}" if R.get("kurum") else "", f"- Merkezler: {', '.join(R['merkezler'])}" if R.get("merkezler") else "",
                                                                    f"- Resmi sayfa: {R['url']}" if R.get("url") else "", R.get("not") or ""] if x]
        if v.get("ucretler"):
            sat += ["", "## Ücretler", "", "| Kalem | Tutar | Not |", "| --- | --- | --- |"] + [f"| {x.get('kalem')} | {x.get('tutar')} | {x.get('not') or ''} |" for x in v["ucretler"]]
        if v.get("vize_turleri"):
            sat += ["", "## Vize türleri", ""] + [f"- **{x.get('ad')}:** {x.get('aciklama')}" for x in v["vize_turleri"]]
        U = v.get("uzun_sureli") or {}
        if U.get("metin"):
            sat += ["", "## Çok girişli ya da uzun süreli vize alınır mı?", "", f"**{U.get('cevap', '')}.** {U['metin']}"]
        if v.get("ipuclari"):
            sat += ["", "## İpuçları", ""] + [f"- {x}" for x in v["ipuclari"]]
        if v.get("sss"):
            sat += ["", "## Sık sorulan sorular", ""]
            for x in v["sss"]:
                sat += [f"### {x.get('soru')}", "", x.get("cevap") or "", ""]
        if v.get("kaynaklar"):
            sat += ["", "## Kaynaklar", ""] + [f"- [{x.get('ad')}]({x.get('url')})" for x in v["kaynaklar"]]
        return "\n".join(sat).strip() + "\n"

    def api(self):
        s = self.s
        def kayit(v):
            return {"slug": v["slug"], "ulke": v["ulke"], "ulke_en": v.get("ulke_en"), "iso": v.get("iso"), "bolge": v.get("bolge"),
                    "grup": None if v.get("grup") in (None, "", "yok") else v["grup"], "vize_sekli": v.get("vize_sekli"),
                    "url": s.tam(self.yol(v)), "markdown": s.tam(self.yol(v) + "index.md"), "ozet": v.get("ozet"), "hizli": v.get("hizli"),
                    "seyahat_uyarisi": v.get("seyahat_uyarisi") or None, "son_kontrol": v.get("son_kontrol")}
        g = self.guncel()
        s.yaz("api/vize.json", json.dumps({"site": s.ay["site_adi"], "url": s.tam("vize/"), "dil": "tr", "okuyucu": "Türk vatandaşları (umuma mahsus pasaport)",
                                           "guncelleme": g.isoformat() if g else None, "adet": len(self.liste), "ulkeler": [kayit(v) for v in self.liste]},
                                          ensure_ascii=False, indent=1))

    def llms(self):
        """llms.txt'e eklenecek satırlar."""
        s = self.s
        return ["", "## Vize rehberi", "", f"Türk vatandaşları için ülke ülke vize bilgisi; dizin: {s.tam('vize/')}, tümü JSON: {s.tam('api/vize.json')}", ""] + \
               [f"- [{v['ulke']} vizesi]({s.tam(self.yol(v) + 'index.md')}): {v.get('seo_aciklama') or ''}" for v in self.liste]

    # ----- diğer sayfalara eklenen bağlantılar -----
    def serit(self, baslik="Vize rehberi", adet=12):
        """Ana sayfa ve Pratik Bilgi kategorisi için: popüler ülkeler + dizin bağlantısı."""
        from olustur import e
        s = self.s
        L = [v for v in self.liste if v.get("populer")] or self.liste
        return (f'<section aria-labelledby="vize-serit" class="ulke-serit"><h2 id="vize-serit" class="bolum">{e(baslik)}</h2><div class="ulkeler">' +
                "".join(f'<a href="{s.yol(self.yol(v))}"><span class="bayrak" aria-hidden="true">{bayrak(v.get("iso"))}</span> {e(v["ulke"])}</a>' for v in L[:adet]) +
                f'<a href="{s.yol("vize/")}">Tüm ülkeler <span>{len(self.liste)}</span></a></div></section>')

    def ulke_baglantisi(self, dest_k):
        """Ülke (destinasyon) sayfası için o ülkenin vize sayfasına kutu."""
        from olustur import e, slugla
        v = next((x for x in self.liste if slugla(x["ulke"]) == dest_k), None)
        if not v:
            return ""
        return (f'<aside class="vbag"><span class="bayrak" aria-hidden="true">{bayrak(v.get("iso"))}</span><div><b>{e(v["ulke"])} vizesi</b>'
                f'<p>{e((v.get("hizli") or {}).get("vize_tipi", ""))}</p></div><a class="btn" href="{self.s.yol(self.yol(v))}">Vize rehberi →</a></aside>')

    def uret(self):
        if not self.liste:
            return
        self.dizin()
        for v in self.liste:
            self.sayfa(v)
        self.api()
