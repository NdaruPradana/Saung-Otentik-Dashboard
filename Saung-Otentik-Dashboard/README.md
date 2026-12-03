# Saung Otentik — Dashboard Manajemen Restoran

Dashboard interaktif berbasis **Streamlit** untuk analisis operasional tiga cabang Saung Otentik: Padang, Bukittinggi, dan Pesisir Selatan.

Dashboard memuat tujuh modul: Overview, Orders, Tables, Kitchen, Inventory, Sales / Reports, serta Food Cost & Profit. Data contoh proyek mencakup periode 1–30 November 2026 dan 16.201 pesanan.

> **Catatan dataset:** data proyek dibuat secara sintetis melalui `src/generate_data.py`. Dataset ini bukan catatan transaksi riil restoran.

## Fitur utama
- Filter periode, cabang, kategori menu, dan jenis layanan.
- KPI dan tren pendapatan serta pesanan.
- Analisis okupansi meja dan durasi makan.
- Analisis alur dapur dan waktu persiapan.
- Pemantauan stok dan food waste.
- Analisis penjualan, metode pembayaran, food cost, dan margin.
- Insight otomatis berdasarkan aturan pada modul analitik.

## Teknologi
Python, Streamlit, Pandas, NumPy, Matplotlib, Seaborn, Plotly, dan WordCloud.

## Struktur repository
```text
saung-otentik-dashboard/
├── app/
│   └── main.py
├── src/
│   ├── clean_data.py
│   ├── dashboard_data.py
│   ├── generate_data.py
│   └── metrics.py
├── data/
│   ├── raw/
│   ├── clean/
│   └── cleaning_log.json
├── assets/
│   └── style.css
├── .streamlit/
│   └── config.toml
├── erd.mmd
├── erd.png
├── requirements.txt
└── README.md
```

## Persyaratan
- Python 3.10–3.12 (direkomendasikan Python 3.12)
- Windows 10/11, macOS, atau Linux
- Browser modern

## Instalasi dan menjalankan
Jalankan perintah berikut dari direktori utama repository:

```bash
python -m venv .venv
```

Aktifkan virtual environment:

```bash
# Windows PowerShell
.venv\Scripts\Activate.ps1

# macOS / Linux
source .venv/bin/activate
```

Instal dependensi dan jalankan dashboard:

```bash
pip install -r requirements.txt
streamlit run app/main.py
```

Buka alamat lokal yang ditampilkan Streamlit (umumnya `http://localhost:8501`).

## Membuat ulang dataset
Jika ingin membuat ulang data mentah dan data bersih:

```bash
python src/generate_data.py
python src/clean_data.py
```

## Deployment Streamlit Community Cloud
1. Push seluruh isi repository ke GitHub.
2. Buka [Streamlit Community Cloud](https://share.streamlit.io/).
3. Buat aplikasi baru dan pilih repository serta branch `main`.
4. Isi **Main file path** dengan `app/main.py`.
5. Pilih Python 3.12 jika diminta, lalu deploy.

## Catatan GitHub
- Folder `.venv/`, cache Python, dan file rahasia tidak perlu diunggah.
- Jangan mengunggah token, password, atau kredensial.
- Dataset `data/raw/` dan `data/clean/` disertakan agar aplikasi dapat dijalankan tanpa membuat ulang data.
