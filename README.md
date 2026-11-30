# Uğur Karakaş · Seyahat Blogu

https://ugurkarakas.github.io/ugrkrakaswebsite/

Arama motoruna uygun, statik bir seyahat blogu. Her yazı kendi adresinde (`blog/<slug>/`), metni, başlıkları ve şema işaretlemesi (BlogPosting, BreadcrumbList, Person) sayfanın içinde hazır gelir.

## İçerik iki yerden gelir

1. **Instagram içerikleri:** [ugrkrakas-social](https://github.com/ugurkarakas/ugrkrakas-social) deposundan (`takvim.csv`, `icerik/<slug>.json`, `site/ekstra.json`). Bir içerik, takvimdeki paylaşım saati gelince (İstanbul; sabah 10:00, öğle 13:00, akşam 20:00) siteye girer; `taslak` olanlar girmez. Görseller ve videolar o deponun Pages adresinden gösterilir.
2. **Kendi yazıların:** bu depodaki `yazilar/<slug>.json`, görselleri `yazilar/gorseller/`. Panelden yazılır.

## Yazı paneli: `/admin/`

https://ugurkarakas.github.io/ugrkrakaswebsite/admin/

[Sveltia CMS](https://github.com/sveltia/sveltia-cms); sunucu gerekmez, yazılar doğrudan bu depoya kaydedilir.

İlk giriş için bir kez erişim anahtarı oluştur:

1. GitHub → Settings → Developer settings → Personal access tokens → **Fine-grained tokens** → Generate new token
2. Repository access: **Only select repositories** → `ugrkrakaswebsite`
3. Permissions → Repository permissions → **Contents: Read and write**
4. Panelde **Sign In Using Access Token** → anahtarı yapıştır (tarayıcı hatırlar)

Panelde: başlık, kısa özet (Google açıklaması), kapak görseli ve açıklaması, yazı (ara başlıklar, kalın/italik, bağlantı, liste, alıntı, yazı içine görsel), kategori, konum, etiketler, yayın tarihi, taslak.
Yüklenen fotoğraflar otomatik olarak en fazla 2000 px'e küçültülüp WebP'ye çevrilir. Görsele başlık (title) yazarsan altında açıklama olarak görünür.
İleri tarihli yazı o saatte, taslak hiç yayınlanmaz. Panel ayarları: `admin/config.yml` (kategori listesi dahil).

## Yayın

`.github/workflows/yayin.yml` saat başı (ve bu depoya her push'ta) siteyi üretip GitHub Pages'e yayınlar.
Pages ayarı: Settings → Pages → Source: **GitHub Actions**.

Yerelde üretmek:

```
pip install -r uretici/gereksinimler.txt
python3 uretici/olustur.py --veri ../ugrkrakas-social --cikti _site
```

`SIMDI="2026-12-02 21:00"` ile belirli bir saatte sitenin nasıl görüneceği denenebilir; `--site-url http://localhost:8000/` ile yerelde gezilebilir.

## Üretilen dosyalar

| Yol | İçerik |
| --- | --- |
| `index.html` | Ana sayfa: öne çıkan son yazı + son yazılar |
| `blog/<slug>/` | Yazı sayfası (harita, duraklar, video/carousel ya da kendi yazın) |
| `kategori/<kategori>/` | Kategori sayfaları |
| `hakkimda/` | Hakkımda (metin `uretici/ayarlar.json` > `hakkimda`, fotoğraf `site/img/ugur-karakas.jpg`) |
| `sitemap.xml`, `news-sitemap.xml` | Google için site haritaları (news: son 2 günün yazıları) |
| `feed.xml` | RSS |
| `rota.html` | Eski `rota.html?r=<slug>` bağlantılarını yeni adrese yönlendirir |
| `404.html`, `robots.txt` | |

Site adı, açıklama, kategori açıklamaları, Google Search Console doğrulama kodu (`google_dogrulama`) ve adresler `uretici/ayarlar.json`'da.
Özel alan adı (ör. ugurkarakas.com) alınırsa `site_url`, `admin/config.yml` içindeki `site_url`/`display_url`/`logo_url` güncellenir ve depoya `CNAME` yerine Pages ayarından alan adı girilir.

## Kaynak dosyalar

| Yol | İçerik |
| --- | --- |
| `uretici/olustur.py` | Site üreticisi |
| `uretici/ayarlar.json` | Site ayarları ve Hakkımda metni |
| `site/` | Stil, yazı tipi (Inter, SIL OFL), harita betiği, MapLibre GL, görseller |
| `admin/` | Yazı paneli |
| `yazilar/` | Kendi yazıların |
