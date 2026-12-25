#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
@TnError
"""

import os
import sys
import re
import json
import base64
import time
import datetime
import requests
from bs4 import BeautifulSoup

# =========================
# KONFIGURASI
# =========================
BASE = "https://isipulsa.web.id"
PROFILE_URL = f"{BASE}/akun/profil"
ORDER_AJAX = f"{BASE}/paket_kuota"
ORDER_API_V2 = f"{BASE}/api/v2/order"
TRX_VIEW_URL = f"{BASE}/akun/riwayat-transaksi/view/{{id}}"


AUTH_USER = "citrakampank1"
AUTH_TOKEN = "3780703:Gyh35Ewu8JlSIBrmCRMvpKAPjoqQ9sDa"
APP_REG_ID = "cX3-KojzSGaqI9iHtz0bnI:APA91bHC1ko3A7Ulkeh_0NoOcdu7ZMhgEHYLaWr2TDz4TReX0YV1ELQ1G3SDEXDtkk4x3QZk3zimxgmcsL_1tmaNt1LjqOe5_pcfyS72kI0gr0E2P7jc-kw"

UA_MOBILE = "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36"
UA_APP = "okhttp/4.12.0"

COOKIE_FILE = "cookie-login.txt"
COOKIE_NORMALIZED = "cookie-login-normalized.txt"
PAKET_FILE = "hasil.json"

# =========================
# FUNGSI HELPERS (dari keuy.py)
# =========================

def normalize_cookie_file(in_path, out_path):
    if not os.path.exists(in_path):
        return
    with open(in_path, "r", encoding="utf-8", errors="replace") as f:
        lines = [l.strip() for l in f if l.strip() and not l.startswith("#")]
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("# Netscape HTTP Cookie File\n")
        for line in lines:
            if len(line.split("\t")) >= 7:
                f.write(line + "\n")

def get_session(is_api_v2=False):
    normalize_cookie_file(COOKIE_FILE, COOKIE_NORMALIZED)
    s = requests.Session()
    ua = UA_APP if is_api_v2 else UA_MOBILE
    s.headers.update({
        "User-Agent": ua,
        "Accept-Encoding": "gzip",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache"
    })
    if os.path.exists(COOKIE_NORMALIZED):
        with open(COOKIE_NORMALIZED, "r") as f:
            for l in f:
                if not l.startswith("#"):
                    p = l.strip().split("\t")
                    if len(p) >= 7:
                        d = p[0].replace("#HttpOnly_", "")
                        s.cookies.set(p[5], p[6], domain=d, path=p[2])
    return s

def get_safe_csrf(session):
    try:
        return session.cookies.get("csrf_cookie", domain="isipulsa.web.id") or ""
    except:
        for c in session.cookies:
            if c.name == "csrf_cookie":
                return c.value
    return ""

def extract_qris_robust(session, html_content):
    res = {"payload": None, "image": None}
    m_p = re.search(r'(000201[0-9A-Za-z]{60,})', html_content)
    if m_p:
        res["payload"] = m_p.group(1)
    imgs = re.findall(r'<img[^>]+src=["\']([^"\']+)["\']', html_content, re.I)
    for src in imgs:
        if "data:image/" in src or ("qr" in src.lower() and "/assets/" not in src.lower()):
            res["image"] = src
            break
    if not res["payload"] and not res["image"]:
        soup = BeautifulSoup(html_content, "html.parser")
        for a in soup.find_all('a', href=True):
            if "duitku" in a['href'] or "payment" in a['href']:
                try:
                    r2 = session.get(a['href'])
                    m_p2 = re.search(r'(000201[0-9A-Za-z]{60,})', r2.text)
                    if m_p2:
                        res["payload"] = m_p2.group(1)
                except:
                    pass
                break
    return res

def parse_v36_debug(html):
  
    data = {"sn": "-", "status": "Pending", "kuota": "", "harga": "-", "produk": "-", "error": False}

    try:
        soup = BeautifulSoup(html, "html.parser")

        # Cek login
        if soup.title and ("login" in soup.title.string.lower() or "masuk" in soup.title.string.lower()):
            data['status'] = "Sesi Habis"
            data['error'] = True
            return data

        all_texts = list(soup.stripped_strings)

        # Iterator scanning
        for i, text in enumerate(all_texts):
            clean_text = text.strip()

            # Status
            if "Status" in clean_text:
                forward_check = " ".join(all_texts[i:i+3]).upper()
                if "SUKSES" in forward_check:
                    data['status'] = "Sukses"
                elif "GAGAL" in forward_check:
                    data['status'] = "Gagal"

            # SN / Ref
            if "SN" in clean_text or "Ref" in clean_text or "Serial" in clean_text:
                if i + 1 < len(all_texts):
                    val = all_texts[i+1].strip()
                    if val == ":" and i + 2 < len(all_texts):
                        val = all_texts[i+2].strip()
                    if "Harga" not in val and "Total" not in val:
                        data['sn'] = val

            # Harga
            if "Harga" in clean_text or "Total" in clean_text:
                if i + 1 < len(all_texts):
                    val = all_texts[i+1].strip()
                    if val == ":" and i + 2 < len(all_texts):
                        val = all_texts[i+2].strip()
                    if "Rp" in val or val == "0":
                        data['harga'] = val

            # Kuota (regex)
            m_kq = re.search(r'(\d+(?:\.\d+)?\s*(?:GB|MB|KB))', clean_text, re.IGNORECASE)
            if m_kq:
                data['kuota'] = m_kq.group(1)

        # Fallback
        full_raw = " ".join(all_texts).upper()
        if data['status'] == "Pending" and ("SUKSES" in full_raw or "BERHASIL" in full_raw):
            data['status'] = "Sukses"

        if data['sn'] == "-" and data['status'] == "Sukses":
            m_sn = re.search(r'(?:SN|Ref)\s*[:]\s*(.*?)(?=\s*(?:Harga|Rp))', full_raw, re.IGNORECASE)
            if m_sn:
                data['sn'] = m_sn.group(1).title()

    except Exception as e:
        print(f"\033[91m[ERROR PARSER]: {e}\033[0m")

    return data

# =========================
# FUNGSI CLI
# =========================

def print_header():
    os.system('clear')
    print("\033[92m" + "="*40)
    print("      TnError PULSA - TERMUX EDITION")
    print("="*40 + "\033[0m")

def print_menu():
    print("\n\033[93mMenu Utama:\033[0m")
    print("1. Lihat Daftar Paket")
    print("2. Beli Paket")
    print("3. Cek Status Transaksi")
    print("4. Reload Data (muat ulang paket.json)")
    print("5. Keluar")

def lihat_paket():
    if not os.path.exists(PAKET_FILE):
        input("\033[91mFile paket.json tidak ditemukan. Tekan Enter...\033[0m")
        return
    try:
        with open(PAKET_FILE, 'r') as f:
            paket = json.load(f).get("paket_kuota", {})
    except:
        input("\033[91mGagal membaca paket.json. Tekan Enter...\033[0m")
        return

    print("\n\033[94mDaftar Paket Tersedia:\033[0m")
    print("-" * 40)
    # Tampilkan dalam format nomor urut
    items = list(paket.items())
    for idx, (k, v) in enumerate(items, start=1):
        print(f"\033[1m{idx}.\033[0m {v['name']}")
        print(f"   Harga: {v['price']} | Operator: {v['operator']} | Voucher: {v['voucher']}")
    print("-" * 40)
    input("\nTekan Enter untuk kembali...")

def beli_paket():
    if not os.path.exists(PAKET_FILE):
        input("\033[91mFile paket.json tidak ditemukan. Tekan Enter...\033[0m")
        return
    try:
        with open(PAKET_FILE, 'r') as f:
            paket = json.load(f).get("paket_kuota", {})
    except:
        input("\033[91mGagal membaca paket.json. Tekan Enter...\033[0m")
        return

    if not paket:
        input("\033[91mTidak ada paket dalam daftar. Tekan Enter...\033[0m")
        return

    print("\n\033[94mPilih Paket:\033[0m")
    items = list(paket.items())
    for idx, (k, v) in enumerate(items, start=1):
        print(f"{idx}. {v['name']} - {v['price']}")
    print("0. Batal")

    try:
        pilihan = int(input("\nMasukkan nomor paket: ").strip())
        if pilihan == 0:
            return
        if pilihan < 1 or pilihan > len(items):
            print("\033[91mNomor tidak valid.\033[0m")
            time.sleep(1)
            return
    except:
        print("\033[91mInput harus angka.\033[0m")
        time.sleep(1)
        return

    key, v = items[pilihan-1]
    no_hp = input("Masukkan nomor HP tujuan: ").strip()
    if not no_hp:
        print("\033[91mNomor HP tidak boleh kosong.\033[0m")
        time.sleep(1)
        return

    # Konfirmasi
    print("\n\033[93mKonfirmasi Pembelian:\033[0m")
    print(f"Produk : {v['name']}")
    print(f"Harga  : {v['price']}")
    print(f"Nomor  : {no_hp}")
    konf = input("Lanjutkan? (y/n): ").strip().lower()
    if konf != 'y':
        print("Dibatalkan.")
        time.sleep(1)
        return

    # Proses order
    print("\n\033[92mMemproses...\033[0m")
    result = process_order_cli(v['operator'], v['voucher'], v['price'], v['name'], no_hp)

    if result and result.get('trx_id'):
        print(f"\n\033[92m✅ Transaksi berhasil dibuat!\033[0m")
        print(f"ID Transaksi: \033[1m{result['trx_id']}\033[0m")
        if result.get('qris_payload'):
            print(f"\n📋 \033[93mPayload QRIS:\033[0m\n{result['qris_payload']}")
        if result.get('qris_image'):
            print(f"\n📸 Gambar QRIS dapat diakses di: {result['qris_image']}")
    else:
        print(f"\n\033[91m❌ Gagal: {result.get('error', 'Unknown error')}\033[0m")
        # Tampilkan response mentah jika ada (untuk debug)
        if 'response_text' in result:
            print("\n\033[93m--- Response Mentah (debug) ---\033[0m")
            # Potong jika terlalu panjang
            resp = result['response_text']
            if len(resp) > 500:
                resp = resp[:500] + "... (truncated)"
            print(resp)
            print("\033[93m--------------------------------\033[0m")

    input("\nTekan Enter untuk kembali...")

def process_order_cli(operator, voucher, harga_label, nama_paket, no_hp):
    """Fungsi order yang mengembalikan dictionary hasil."""
    is_api_v2 = str(voucher) == "7476"
    session = get_session(is_api_v2=is_api_v2)

    if is_api_v2:
        payload = {
            "quantity": "1",
            "app_reg_id": APP_REG_ID,
            "phone": no_hp,
            "auth_username": AUTH_USER,
            "auth_token": AUTH_TOKEN,
            "voucher_id": "7476",
            "payment": "balance",
            "vss": "1",
            "app_version_code": "250608",
            "app_version_name": "25.06.08"
        }
        endpoint = ORDER_API_V2
        headers = {}
    else:
        # Kunjungi profile untuk dapat csrf token (diperlukan untuk order biasa)
        try:
            session.get(PROFILE_URL)
        except:
            pass
        payload = {
            "csrf_token": get_safe_csrf(session),
            "nomor_hp": no_hp,
            "pembayaran": "duitku",
            "produk": "paket_kuota",
            "operator": operator,
            "voucher": voucher,
            "json_format": "1"
        }
        endpoint = ORDER_AJAX
        headers = {"X-Requested-With": "XMLHttpRequest", "Referer": BASE + "/"}

    try:
        r = session.post(endpoint, data=payload, headers=headers)
        try:
            res = r.json()
        except:
            return {"error": "Respon server bukan JSON.", "response_text": r.text[:1000]}

        trx_id = res.get("id") or res.get("id_transaksi") or (res.get("results", {}).get("id") if isinstance(res.get("results"), dict) else None)

        if trx_id:
            result = {"trx_id": trx_id, "qris_payload": None, "qris_image": None}
            if not is_api_v2:
                # Coba ambil QRIS
                try:
                    r_view = session.get(TRX_VIEW_URL.format(id=trx_id))
                    qris = extract_qris_robust(session, r_view.text)
                    if qris["payload"]:
                        result["qris_payload"] = qris["payload"]
                    if qris["image"]:
                        result["qris_image"] = qris["image"]
                except:
                    pass
            return result
        else:
            err_msg = res.get('message', 'Gagal, cek response.')
            # Sertakan response mentah juga untuk debug
            return {"error": err_msg, "response_text": json.dumps(res, indent=2)}
    except Exception as e:
        return {"error": str(e), "response_text": getattr(e, 'response', None).text if hasattr(e, 'response') else None}

def cek_status():
    trx_id = input("Masukkan ID Transaksi: ").strip()
    if not trx_id:
        return

    session = get_session()
    try:
        r = session.get(TRX_VIEW_URL.format(id=trx_id))
        data = parse_v36_debug(r.text)

        print("\n\033[94mHasil Cek Status:\033[0m")
        print("-" * 40)
        print(f"ID Transaksi : {trx_id}")
        print(f"Status       : {data['status']}")
        if data['sn'] != "-":
            print(f"SN/Ref       : {data['sn']}")
        if data['kuota']:
            print(f"Kuota        : {data['kuota']}")
        if data['harga'] != "-":
            print(f"Harga        : {data['harga']}")
        if data['error']:
            print("\033[91m⚠️ Cookie mungkin expired.\033[0m")
        print("-" * 40)
    except Exception as e:
        print(f"\033[91mError: {e}\033[0m")
    input("\nTekan Enter untuk kembali...")

def reload_data():
    # Cukup membaca ulang file paket.json, dan memberitahu
    if os.path.exists(PAKET_FILE):
        print("\033[92mFile paket.json ditemukan.\033[0m")
    else:
        print("\033[91mFile paket.json tidak ditemukan.\033[0m")
    if os.path.exists(COOKIE_FILE):
        print("\033[92mFile cookie-login.txt ditemukan.\033[0m")
    else:
        print("\033[91mFile cookie-login.txt tidak ditemukan.\033[0m")
    input("\nTekan Enter untuk kembali...")

def main():
    # Cek file penting di awal
    if not os.path.exists(COOKIE_FILE):
        print("\033[91mPeringatan: File cookie-login.txt tidak ditemukan. Harap upload ke direktori ini.\033[0m")
    if not os.path.exists(PAKET_FILE):
        print("\033[91mPeringatan: File paket.json tidak ditemukan. Harap upload ke direktori ini.\033[0m")
    if not os.path.exists(COOKIE_FILE) or not os.path.exists(PAKET_FILE):
        input("Tekan Enter untuk melanjutkan...")

    while True:
        print_header()
        print_menu()
        choice = input("\nPilih menu (1-5): ").strip()
        if choice == '1':
            lihat_paket()
        elif choice == '2':
            beli_paket()
        elif choice == '3':
            cek_status()
        elif choice == '4':
            reload_data()
        elif choice == '5':
            print("\033[92mTerima kasih!\033[0m")
            break
        else:
            input("\033[91mPilihan tidak valid. Tekan Enter...\033[0m")

if __name__ == "__main__":
    main()
