#!/usr/bin/env python3
"""Yeni/güncellenen adresleri IndexNow ile Bing, Yandex ve diğer arama motorlarına bildirir.
  python3 uretici/indexnow.py indexnow.txt
Anahtar: ayarlar.json > indexnow_anahtari (sitede <anahtar>.txt olarak yayınlanır)."""
import json, sys, urllib.request
from pathlib import Path
from urllib.parse import urlparse

KOK = Path(__file__).resolve().parent.parent
ay = json.loads((KOK / "uretici/ayarlar.json").read_text(encoding="utf-8"))
dosya = Path(sys.argv[1]) if len(sys.argv) > 1 else None
urller = [u for u in (dosya.read_text(encoding="utf-8").split() if dosya and dosya.exists() else []) if u]
if not urller or not ay.get("indexnow_anahtari"):
    print("IndexNow: bildirilecek adres yok")
    sys.exit(0)
site = ay["site_url"].rstrip("/") + "/"
govde = json.dumps({"host": urlparse(site).netloc, "key": ay["indexnow_anahtari"], "keyLocation": site + ay["indexnow_anahtari"] + ".txt", "urlList": urller}).encode()
istek = urllib.request.Request("https://api.indexnow.org/indexnow", data=govde, headers={"Content-Type": "application/json; charset=utf-8"})
try:
    with urllib.request.urlopen(istek, timeout=20) as r:
        print(f"IndexNow: {len(urller)} adres bildirildi ({r.status})")
except Exception as h:  # bildirim başarısız olsa da yayın bozulmasın
    print(f"IndexNow: bildirilemedi: {h}")
