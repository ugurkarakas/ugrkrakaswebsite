# ugrkrakaswebsite

Uğur Karakaş · Seyahat Haritaları web sitesi (Instagram biyografisindeki bağlantı).

Düz HTML; derleme ve deploy adımı yok. GitHub Pages ile `main` dalının kökünden yayınlanır.

## Veri nereden gelir

Bu depoda yalnızca sayfalar ve görünüm var. İçerik [ugrkrakas-social](https://github.com/ugurkarakas/ugrkrakas-social) deposundan, onun GitHub Pages adresi üzerinden canlı okunur:

`https://ugurkarakas.github.io/ugrkrakas-social/`

| Okunan | Ne için |
| --- | --- |
| `takvim.csv` | Hangi içeriğin yayında olduğu. Bir içerik, takvimdeki paylaşım saati gelince (İstanbul, sabah 10:00 / öğle 13:00 / akşam 20:00) sitede kendiliğinden görünür; `taslak` olanlar görünmez. |
| `icerik/<slug>.json` | Başlık, caption, `harita` bloğu, isteğe bağlı `site.yazi` (blog metni). |
| `site/ekstra.json` | Takvimde olmayan eski içerikler (slug dizisi). |
| `site/kucuk/<slug>.jpg` | Liste sayfasındaki küçük kapaklar (`araclar/site.py` üretir). |
| `post/`, `carousel/`, `reels/` | Kapak görseli, carousel slaytları, Reels videosu. |

Veri adresi iki sayfanın başındaki `<meta name="veri" content="...">` etiketinde; değişirse ikisinde de güncellenir (`site/ortak.js` aynı adresi varsayılan olarak da tutar).

Yeni içerik için bu depoya dokunmak gerekmez: ugrkrakas-social'a içerik JSON'u ve takvim satırı eklemek yeterli.

## Dosyalar

| Dosya | İçerik |
| --- | --- |
| `index.html` | Rota listesi (filtre: Hepsi / Haritalar / Belgesel) |
| `rota.html` | Rota sayfası: `rota.html?r=<slug>` (video ya da carousel, harita, duraklar, yazı) |
| `site/ortak.js` | Veri okuma yardımcıları |
| `site/stil.css` | Stil |
| `site/font/` | Inter (SIL Open Font License) |
| `site/vendor/` | MapLibre GL (harita; karolar OpenFreeMap) |
