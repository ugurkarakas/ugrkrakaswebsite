// Site ortak yardımcıları. Veri ugrkrakas-social deposundan canlı okunur (GitHub Pages): takvim.csv, icerik/<slug>.json,
// post/, carousel/, reels/, site/kucuk/, site/ekstra.json. Bu depoda yalnızca sayfalar, stil, yazı tipi ve harita kütüphanesi var.
// Yeni içerik takvimde paylaşım saati gelince (İstanbul saatiyle) sitede kendiliğinden görünür; derleme yok.
const VERI = document.querySelector('meta[name=veri]')?.content || 'https://ugurkarakas.github.io/ugrkrakas-social/';
const bugun = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Istanbul' }).format(new Date());
// İstanbul saatiyle "YYYY-MM-DD HH:MM"; içerik, takvimdeki paylaşım saati gelince görünür (öğle 13:00, akşam 20:00)
const simdi = () => bugun() + ' ' + new Intl.DateTimeFormat('en-GB', { timeZone: 'Europe/Istanbul', hour: '2-digit', minute: '2-digit', hour12: false }).format(new Date());
const SAAT = { ogle: '13:00', aksam: '20:00', sabah: '10:00' };
const kac = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const satirsiz = s => String(s ?? '').replace(/\n/g, ' ');

async function takvim() {
  const t = await (await fetch(VERI + 'takvim.csv', { cache: 'no-cache' })).text();
  const [bas, ...rows] = t.trim().split('\n').map(r => r.split(','));
  return rows.map(r => Object.fromEntries(bas.map((b, i) => [b.trim(), (r[i] || '').trim()])));
}
// yayınlanmış içerikler: tarihi bugün ya da önce olan (taslak hariç), en yeni önce; site/ekstra.json'daki eski içerikler de eklenir
async function yayinda() {
  const g = simdi(), gorulen = new Set(), liste = [];
  const rows = (await takvim()).filter(r => r.tarih + ' ' + (SAAT[r.slot] || '00:00') <= g && r.durum !== 'taslak').sort((a, b) => b.tarih.localeCompare(a.tarih));
  for (const r of rows) if (!gorulen.has(r.slug)) { gorulen.add(r.slug); liste.push({ slug: r.slug, tarih: r.tarih }); }
  try { for (const s of await (await fetch(VERI + 'site/ekstra.json')).json()) if (!gorulen.has(s)) { gorulen.add(s); liste.push({ slug: s, tarih: '' }); } } catch (e) {}
  return liste;
}
const icerik = async slug => (await fetch(VERI + 'icerik/' + slug + '.json')).json();
const kucuk = slug => VERI + 'site/kucuk/' + slug + '.jpg';
const kapak = slug => VERI + 'post/' + slug + '.jpg';
const carouselGorsel = (slug, n) => VERI + 'carousel/' + slug + '/' + String(n).padStart(2, '0') + '.jpg';
const reelsVideo = slug => VERI + 'reels/' + slug + '.mp4';
