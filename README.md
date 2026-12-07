# Pekanbaru SmartRoute AI

Aplikasi web mini berbasis FastAPI dan Leaflet untuk menganalisis hingga tiga rute alternatif berkendara di Kota Pekanbaru berdasarkan kondisi cuaca, kedekatan dengan titik rawan banjir historis/simulasi, kalkulator risiko transparan, serta penjelasan rekomendasi oleh AI (**Gemini** sebagai AI utama, **Groq** sebagai cadangan, dan **ringkasan lokal** sebagai fallback).

## Fitur Utama (Milestone 1–9)

1. **Fondasi Backend & Dashboard**: FastAPI + static frontend dengan endpoint `/api/health`.
2. **Peta Interaktif Pekanbaru**: Peta Leaflet/OpenStreetMap berpusat di Pekanbaru untuk memilih titik asal dan tujuan.
3. **Alternatif Rute OSRM**: Mengambil hingga 3 rute berkendara beserta jarak dan estimasi waktu tempuh.
4. **Data Cuaca & Penanganan Kegagalan**: Integrasi Open-Meteo (`/api/weather`) untuk Pekanbaru dengan fallback aman jika API cuaca tidak tersedia, plus mode simulasi hujan untuk demo.
5. **Dataset Titik Rawan Banjir (Historis/Simulasi)**: 10 titik rawan banjir di Pekanbaru pada `backend/data/flood_spots.json` (`/api/flood-spots`) dengan marker, radius zona, dan label eksplisit bahwa data bersifat historis/simulasi.
6. **Kalkulator Risiko Transparan**: Menghitung skor risiko banjir (`0–100`), risiko kemacetan (`0–100`), skor total (`0.55 * banjir + 0.45 * kemacetan`), kategori (`Rendah`, `Sedang`, `Tinggi`), dan daftar faktor penyebabnya.
7. **Rekomendasi Rute Konsisten**: Mengurutkan rute dari skor risiko total terendah dan menandai peringkat pertama sebagai **Rekomendasi Terbaik**.
8. **Penjelasan AI Terikat Data**:
   - **AI Utama**: Google Gemini (`GEMINI_API_KEY`) menjelaskan hasil perhitungan risiko tanpa mengarang skor atau prediksi sendiri.
   - **AI Cadangan**: Groq (`GROQ_API_KEY`) otomatis dipakai jika Gemini tidak tersedia atau gagal.
   - **Fallback Lokal**: Jika keduanya tidak tersedia/gagal, sistem tetap menghasilkan ringkasan terstruktur langsung dari skor terhitung.
9. **Skenario Demo & UX Lengkap**: Loading spinner aksesibel, penanganan error, toggle layer banjir, serta 3 tombol skenario demo satu klik.

## Prasyarat

- Python 3.10 atau lebih baru
- Koneksi internet (untuk tile peta OpenStreetMap, layanan rute OSRM, Open-Meteo, serta API Gemini/Groq jika digunakan)

## Menjalankan Secara Lokal (Windows PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Isi `GEMINI_API_KEY` (dan opsional `GROQ_API_KEY` sebagai cadangan) di file `.env`. Tanpa API key pun aplikasi tetap berjalan penuh dengan **Fallback Lokal**.

Jalankan server:

```powershell
uvicorn backend.main:app --reload
```

Buka browser ke [http://127.0.0.1:8000](http://127.0.0.1:8000).

Jika PowerShell memblokir aktivasi venv, jalankan perintah ini lebih dulu di terminal aktif:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

## Alur Demo Presentasi

1. **Tunjukkan konteks awal**: Panel cuaca menampilkan kondisi terkini Pekanbaru dari Open-Meteo, dan peta menampilkan 10 titik rawan banjir dengan keterangan *Data Historis / Simulasi*.
2. **Skenario 1 (Manual / Live)**: Klik dua titik di peta (atau klik **Sudirman → Panam (Live)**), lalu lihat rute diurutkan dari skor risiko total terendah.
3. **Skenario 2 (Simulasi Hujan Deras)**: Klik **Mall SKA → Rumbai (Hujan Deras)** untuk menunjukkan bagaimana pengali cuaca hujan menaikkan skor risiko banjir dan mengubah penjelasan AI.
4. **Skenario 3 / Uji Fallback**: Kosongkan key AI di `.env` (atau biarkan fallback aktif) untuk membuktikan aplikasi tetap memberi penjelasan rekomendasi berbasis perhitungan lokal.

## Endpoint API

| Method | Endpoint | Fungsi |
| --- | --- | --- |
| `GET` | `/api/health` | Mengecek status backend. |
| `GET` | `/api/weather?weather_mode=live\|rain_light\|rain_heavy` | Mengambil cuaca Pekanbaru (atau simulasi demo) dengan fallback aman. |
| `GET` | `/api/flood-spots` | Mengembalikan dataset titik rawan banjir historis/simulasi. |
| `GET` | `/api/routes?source_lat=...&source_lng=...&destination_lat=...&destination_lng=...&weather_mode=live` | Mengambil rute OSRM, menghitung risiko banjir & kemacetan, lalu mengurutkan rekomendasi terbaik. |
| `POST` | `/api/explain` | Menghasilkan penjelasan rekomendasi rute melalui Gemini → Groq (cadangan) → Lokal (fallback). |

## Menjalankan Pengujian

```powershell
python -m unittest discover -s tests -v
```

## Struktur Proyek

```text
backend/
  main.py                     Setup FastAPI, dotenv, dan static frontend
  data/
    flood_spots.json          Dataset titik rawan banjir historis/simulasi Pekanbaru
  routes/
    health.py                 Endpoint /api/health
    context.py                Endpoint /api/weather dan /api/flood-spots
    routing.py                Endpoint /api/routes (OSRM + risk ranking)
    ai.py                     Endpoint /api/explain
  services/
    osrm_service.py           Integrasi OSRM routing API
    weather_service.py        Integrasi Open-Meteo + mode simulasi + fallback aman
    flood_service.py          Loader dataset titik rawan banjir
    risk_calculator.py        Formula skor banjir, kemacetan, kategori, dan perankingan
    ai_service.py             Integrasi Gemini (utama), Groq (cadangan), & fallback lokal
frontend/
  index.html                  Markup dashboard
  style.css                   Tampilan dashboard & komponen loading/kartu
  app.js                      Interaksi peta Leaflet, skenario demo, & panel AI
tests/
  test_app.py                 Unit & integration tests
```
