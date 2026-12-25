import json, re, sys
import requests
from bs4 import BeautifulSoup

HEADERS = {"User-Agent": "Mozilla/5.0 (Linux; Android 13) AppleWebKit/537.36 Chrome/120 Mobile Safari/537.36"}

def ambil(url):
    vid = url.rstrip("/").split("-")[-1]
    kategori = url.split("/produk/")[1].split("/")[0].replace("-", "_") if "/produk/" in url else "paket_kuota"
    r = requests.get(url, headers=HEADERS, timeout=20)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    text = soup.get_text("\n", strip=True)
    def cari(pola):
        m = re.search(pola, text, re.I)
        return m.group(1).strip() if m else ""
    op = ""
    m = re.search(r'(?:operator|provider)[^0-9]{0,40}(\d{2,4})', r.text, re.I)
    if m:
        op = m.group(1)
    nama = cari(r"Voucher:\s*(.+)")
    desc = ""
    idx = text.rfind(nama) if nama else -1
    if idx >= 0:
        potong = re.split(r"Menampilkan|Testimonial|Beli Paket", text[idx:])[0]
        desc = re.sub(r"\n{2,}", "\n", potong).strip()
    return kategori, vid, {
        "name": nama, "operator": op, "voucher": vid,
        "price": "Rp " + cari(r"Rp\s*([\d.]+)"),
        "stok": cari(r"Stok:\s*(.+)"), "description": desc,
    }

urls = sys.argv[1:2]
if not urls:
    u = input("URL: ").strip()
    if u:
        urls.append(u)

hasil = {}
for url in urls:
    try:
        kat, vid, data = ambil(url)
        hasil.setdefault(kat, {})[vid] = data
        print(f"OK {vid} {data['name']} {data['price']}")
    except Exception as e:
        print(f"GAGAL {url}: {e}")

print(json.dumps(hasil, ensure_ascii=False, indent=4))
with open("hasil.json", "w", encoding="utf-8") as f:
    json.dump(hasil, f, ensure_ascii=False, indent=4)
print("Tersimpan: paket.json")
