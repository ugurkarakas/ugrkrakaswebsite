# Uğur Karakaş · Seyahat Blogu

https://ugrkrakas.com/

Arama motoruna uygun, statik bir seyahat blogu. Her yazı kendi adresinde (`blog/<slug>/`); metin, başlıklar ve şema işaretlemesi sayfanın içinde hazır gelir.

## İçerik iki yerden gelir

1. **Instagram içerikleri:** [ugrkrakas-social](https://github.com/ugurkarakas/ugrkrakas-social) deposundan (`takvim.csv`, `icerik/<slug>.json`, `site/ekstra.json`). Bir içerik, takvimdeki paylaşım saati gelince (İstanbul; sabah 10:00, öğle 13:00, akşam 20:00) en geç bir saat içinde siteye girer; `taslak` olanlar girmez. Görseller (`post/`, `carousel/`, `site/kucuk/`) derlemede sitenin kendi adresine (`/medya/`) kopyalanır; videolar o deponun Pages adresinden gösterilir, bu yüzden o deponun Pages yayını açık kalmalı.
1b. **Instagram içeriklerine ek metin:** `ek/<slug>.md` varsa (Markdown, H2/H3), o içeriğin site sayfasında Instagram metninin altına eklenir. "Sık sorulanlar" H2 bölümünden FAQPage şeması çıkar. Kısa kalan video sayfalarını gerçek bir rehbere çevirmek için kullanılır (AdSense "düşük değerli içerik" sorunu).
2. **Kendi yazıların:** bu depodaki `yazilar/<slug>.md` (YAML ön bilgi + Markdown), görselleri `gorseller/`. Panelden yazılır.

## Vize rehberi

`vize/` dizini ve `vize/<ülke>-vizesi/` sayfaları [ugrkrakas-social](https://github.com/ugurkarakas/ugrkrakas-social) deposundaki `site/vize/<slug>.json` dosyalarından üretilir (şema: o depoda `site/vize/_sema.md`, üretici: `uretici/vize.py`). Takvime bağlı değildir; dosya main'e girince bir sonraki derlemede yayına çıkar.

Her sayfada: hızlı bilgi kartları, adım adım başvuru, evrak listesi, randevu, ücret tablosu, vize türleri, uzun süreli vize, ipuçları, SSS (FAQPage şeması), kaynaklar ve son kontrol tarihi. Dizinde arama ve başvuru yoluna göre süzme var. Menüde "Vize", ana sayfada ve Pratik Bilgi kategorisinde popüler ülkeler şeridi, ülke sayfalarında o ülkenin vize kutusu çıkar. Makineler için `api/vize.json`, `vize/<slug>/index.md` ve `llms.txt` içinde vize bölümü.

## Yazı paneli: Pages CMS

1. https://app.pagescms.org → **Sign in with GitHub**
2. İlk seferde Pages CMS'in GitHub uygulamasını yükle ve yalnızca `ugrkrakaswebsite` deposuna izin ver.
3. Depoyu seç → **Yazılarım** → **Add an entry**.

Panel ayarları `.pages.yml` dosyasında (alanlar ve kategori listesi). Sitedeki `/admin/` adresi panele yönlendirir.

Alanlar: başlık, kısa özet (Google açıklaması), kapak görseli ve açıklaması, kategori, konum (`Şehir, Ülke`; ülke sayfaları buradan oluşur), etiketler, yayın tarihi (İstanbul saati; ileri tarih o saatte yayınlanır), güncellenme tarihi, taslak, yazı.
Yazıda H2/H3 ara başlıkları, kalın/italik, bağlantı, liste, alıntı ve araya görsel eklenebilir. Görselin başlığı (title) altında açıklama olarak görünür; 3 ve daha fazla H2 başlıkta otomatik içindekiler oluşur.
Yüklenen fotoğraflar sitede otomatik olarak küçültülür (en fazla 1600 px, kartlar için 600 px).

## Kategoriler

Konu kategorileri `uretici/ayarlar.json` → `konular` listesinde (ad, renk, sayfa başlığı, açıklama): Gezi & Rota, Yeme-İçme, Eğlence & Deneyim, Kültür & Tarih, Doğa & Macera, Pratik Bilgi, Haber, Yazılım.
Her kategorinin kendi rengi ve sayfası var: renkli giriş, sayılar (yazı / ülke / durak), görsel mozaik, ülkeye göre süzme, öne çıkan yazı, haritalı yazılardaki tüm duraklar (Yeme-İçme'de "Lezzet durakları").
Bir yazı birden fazla kategoride olabilir; ilki ana kategoridir (adres yolu ve renk ondan gelir). "Harita rehberi", "Deneyim rehberi" gibi etiketler yazının türü olarak kalır.

- Panel: Kategori + Ek kategoriler + Yazı türü
- Instagram içerikleri: `icerik/<slug>.json` içine `"site": {"konu": ["Yeme-İçme"]}`; yoksa `ayarlar.json` → `konu_eslesme`, o da yoksa `seri_konu` tahmini
- Yeni kategori eklemek için `konular` listesine ve `.pages.yml` içindeki iki listeye eklenir.

## Yazı sayfası düzeni

Yazı beyaz bir kartta, yanında masaüstünde yapışkan bir panel durur (mobilde başlığın altına iner): **Kısaca** kutusu (kendi yazılarındaki "**Kısaca …:**" kalın paragrafı ve altındaki liste buraya taşınır), **Bu yazıda** (3+ H2 başlıkta), ülkenin vize sayfası varsa **vize kutusu** ve paylaş butonları. Başlığın altında bilgi kartları: konum, okuma süresi, yazı türü, vize. Haritalı yazılarda "Tüm rotayı Google Haritalar'da aç" butonu, gün gün rotalarda her günün kendi rota bağlantısı var (Google en fazla ~10 nokta aldığı için daha uzun rotalar örneklenir).

## Google önizlemesi

Panelde isteğe bağlı **Google başlığı** ve **Google açıklaması** alanları var; boşsa başlık ve kısa özet kullanılır. Instagram içerikleri için `"site": {"seo_baslik": "...", "seo_aciklama": "..."}`.

## Yayın

`.github/workflows/yayin.yml` saat başı ve bu depoya her push'ta siteyi üretip GitHub Pages'e yayınlar, ardından yeni yazıları IndexNow ile Bing ve Yandex'e bildirir.
Pages ayarı: Settings → Pages → Source: **GitHub Actions**.

Yerelde üretmek:

```
pip install -r uretici/gereksinimler.txt
python3 uretici/olustur.py --veri ../ugrkrakas-social --cikti _site
```

`SIMDI="2026-12-02 21:00"` ile belirli bir saatte sitenin nasıl görüneceği, `--site-url http://localhost:8000/` ile yerelde gezilmesi denenebilir.

## Alan adı ve hosting

Site **https://ugrkrakas.com/** adresinde, Cloudflare Pages'te (proje `ugrkrakas`, ücretsiz plan) yayınlanır. Alan adı Cloudflare Registrar'da.

- Derleme GitHub Actions'ta yapılır, hazır site `wrangler pages deploy` ile yüklenir (Cloudflare'in aylık derleme sınırına takılmaz).
- Gereken sır: depo → Settings → Secrets and variables → Actions → `CLOUDFLARE_API_TOKEN` ("Cloudflare Pages: Edit" yetkili). Hesap kimliği akışın içinde yazılı.
- Sır yoksa akış siteyi eskisi gibi GitHub Pages'e yayınlar.
- Sır varken eski adres (`ugurkarakas.github.io/ugrkrakaswebsite/`) yalnızca her sayfayı yeni adresteki karşılığına yönlendiren sayfaları yayınlar (`uretici/yonlendir.py`).
- Alan adı değişirse yalnızca `uretici/ayarlar.json` → `site_url` ve Cloudflare Pages → Custom domains güncellenir.

## SEO

- Her sayfada başlık, açıklama, canonical, Open Graph (görsel boyutlarıyla), hreflang
- Şema: WebSite, Blog, BlogPosting (yazar, tarih, güncellenme, görsel, konum, haritalı yazılarda koordinatlı duraklar, Reels'lerde VideoObject), BreadcrumbList, CollectionPage, ProfilePage, Person
- Video yazılarında sayfada `<video>` öğesi yok, kapak + oynat düğmesi var (`site/video.js`); videonun şeması ve video site haritası `blog/<slug>/video/` izleme sayfasında. Böylece Search Console "Video, izleme sayfasında yer almıyor" uyarısı vermez
- Kendi yazılarında "Sık sorulanlar" (H2) bölümü varsa, altındaki H3 soru + metin çiftlerinden otomatik `FAQPage` şeması çıkarılır (`uretici/olustur.py` → `faq_sema`)
- Kategori, ülke (`destinasyon/<ülke>/`, tek yazılı olanlar dizine eklenmez ve onlara bağlantı verilmez; ülke bağlantısı doğrudan o yazıya gider), arşiv sayfaları; yazı sonunda vize kutusu (konumu bir ülkeye bağlıysa), yazar kutusu, aynı kategoriden önceki/sonraki yazı ve ilgili yazılar
- Her yazıda WhatsApp, Telegram, X ve bağlantı kopyalama paylaşım butonları (`site/paylas.js`)
- `sitemap.xml` (görsel ve video uzantılı), `news-sitemap.xml` (son 2 gün), `feed.xml` (RSS), `robots.txt`, `site.webmanifest`
- Yapay zekâ ve makineler için: `llms.txt` (site özeti + açıklamalı yazı listesi), `llms-full.txt` (tüm yazıların metni), her yazının Markdown hali `blog/<slug>/index.md`, `feed.json` (JSON Feed 1.1), `api/yazilar.json` (tüm yazılar, haritalı yazılarda durak koordinatlarıyla)
- IndexNow (Bing, Yandex), Google / Bing / Yandex doğrulama kodları için `ayarlar.json` → `dogrulama`
- Hız: statik HTML, görsel boyutları, LCP görseline öncelik, harita yalnızca görününce yüklenir; `_headers` ile görsel ve stil dosyaları tarayıcıda önbelleklenir
- Sayfa başlıkları 62 karakteri geçerse sondaki "| Uğur Karakaş" atılır (Google kesmesin); yer adı başlıkta yoksa sığdığı kadarıyla eklenir

## Arama

`/ara/` sayfası, derleme sonrası siteyi dizinleyen [Pagefind](https://pagefind.app)'in hazır arayüzünü kullanır (menüde büyüteç ikonu). `<main data-pagefind-body>` yalnızca sayfa içeriğini (menü/altbilgi hariç) dizinler.

Yerelde denemek için derlemeden sonra:
```
npx pagefind --site _site
```
GitHub Actions akışında bu adım site üretildikten, Cloudflare/Pages'e yüklenmeden önce otomatik çalışır.

## Dosyalar

| Yol | İçerik |
| --- | --- |
| `uretici/olustur.py` | Site üreticisi |
| `uretici/indexnow.py` | IndexNow bildirimi |
| `uretici/ayarlar.json` | Site ayarları, Hakkımda metni, kategori açıklamaları |
| `site/` | Stil, yazı tipi (Inter, SIL OFL), harita ve galeri betikleri, MapLibre GL, görseller, favicon |
| `yazilar/`, `gorseller/` | Kendi yazıların ve görselleri |
| `.pages.yml` | Panel ayarları |
| `admin/` | Panele yönlendirme |

## Görseller (Cloudflare Images)

Cloudflare'a yapılan üretimde `CF_GORSEL=1` açıktır: sayfalardaki görseller
`/cdn-cgi/image/format=auto,width=…/` adreslerine çevrilir (AVIF/WebP + `srcset`).
Ayar: Cloudflare paneli > Images > Transformations > ugrkrakas.com = Enabled.
Görsel başına en fazla 2 sabit boyut (640, 1200) kullanılır; tüm site ~150 dönüşüm. Ücretsiz kota ayda 5.000; aşılırsa `onerror=redirect` orijinal görsele döner.
