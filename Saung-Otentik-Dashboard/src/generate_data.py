"""
generate_data.py - Membuat dataset SINTETIS restoran Saung Otentik (data mentah + masalah kualitas data).
Jalankan: python src/generate_data.py   (seed tetap -> hasil selalu sama)
Keluaran: data/raw/*.csv
"""
import os
import numpy as np
import pandas as pd

SEED = 42
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
os.makedirs(RAW, exist_ok=True)

START, N_DAYS = pd.Timestamp("2026-11-01"), 30
# ---- parameter simulasi (selaras dengan asumsi Bab I; nilai per cabang per hari) ----
BASE_ORDERS = {"BR01": 200, "BR02": 160, "BR03": 180}      # rata-rata 180 pesanan/hari/cabang
PREP_TARGET = {"BR01": 20.0, "BR02": 25.0, "BR03": 22.0}   # menit; rata-rata tertimbang ~22
WASTE_RATE = {"BR01": 0.065, "BR02": 0.097, "BR03": 0.080}  # ~8% biaya bahan
TARGET_AOV, TARGET_OCC, TARGET_COST_RATIO, TARGET_DELAY = 69444, 0.62, 0.72, 0.18
DOW = {0: .90, 1: .90, 2: .90, 3: .90, 4: 1.05, 5: 1.30, 6: 1.25}
SHOCK = {pd.Timestamp("2026-11-10"): .78, pd.Timestamp("2026-11-24"): .80}  # hari sepi (hujan deras)
HOUR_W = {10: .6, 11: 1.0, 12: 1.8, 13: 1.7, 14: 1.2, 15: 1.0, 16: 1.0, 17: 1.2, 18: 1.8, 19: 1.7, 20: 1.3, 21: .7}
STATION_BASE = {"Masak": 15, "Goreng": 14, "Bakar": 22, "Minuman": 4, "Dessert": 6, "Pelengkap": 3}

branches = pd.DataFrame({
    "branch_id": ["BR01", "BR02", "BR03"],
    "branch_name": ["Padang", "Pesisir Selatan", "Bukittinggi"],
    "city": ["Kota Padang", "Kab. Pesisir Selatan", "Kota Bukittinggi"],
    "latitude": [-0.9500, -1.3500, -0.3050],
    "longitude": [100.3500, 100.5700, 100.3700],
    "n_tables": [30, 30, 30]})

areas = pd.DataFrame([  # koordinat pendekatan titik tengah wilayah
    ("A01", "Padang Barat", "BR01", -0.9500, 100.3550), ("A02", "Padang Timur", "BR01", -0.9530, 100.3720),
    ("A03", "Kuranji", "BR01", -0.9200, 100.3900), ("A04", "Nanggalo", "BR01", -0.9000, 100.3700),
    ("A05", "Koto Tangah", "BR01", -0.8700, 100.3500), ("A06", "Lubuk Begalung", "BR01", -0.9800, 100.3900),
    ("A07", "Pauh", "BR01", -0.9300, 100.4400),
    ("A08", "Painan", "BR02", -1.3500, 100.5700), ("A09", "Batang Kapas", "BR02", -1.4500, 100.5200),
    ("A10", "Sutera", "BR02", -1.2800, 100.5700), ("A11", "Bayang", "BR02", -1.2000, 100.6000),
    ("A12", "Koto XI Tarusan", "BR02", -1.0300, 100.4000),
    ("A13", "Guguk Panjang", "BR03", -0.3050, 100.3700), ("A14", "Mandiangin Koto Selayan", "BR03", -0.3200, 100.3650),
    ("A15", "Aur Birugo Tigo Baleh", "BR03", -0.3000, 100.3720), ("A16", "Baso", "BR03", -0.3000, 100.4300),
    ("A17", "Banuhampu", "BR03", -0.3000, 100.3350), ("A18", "Ampek Angkek", "BR03", -0.3200, 100.4000)],
    columns=["area_id", "area_name", "branch_id", "latitude", "longitude"])

# ---- meja: 30 per cabang ----
tbl = []
for b in branches.branch_id:
    caps = [2] * 10 + [4] * 12 + [6] * 6 + [8] * 2
    for i, c in enumerate(caps, 1):
        tbl.append((f"{b}-T{i:02d}", b, c, "Indoor" if i % 2 else "Saung"))
tables = pd.DataFrame(tbl, columns=["table_id", "branch_id", "capacity", "zone"])

# ---- menu: (id, nama, kategori, station, harga, rasio_biaya_awal, popularitas) ----
M = [("M01", "Nasi Rendang", "Makanan Utama", "Masak", 38000, .74, 1.4), ("M02", "Ayam Pop", "Makanan Utama", "Goreng", 34000, .70, 1.3),
     ("M03", "Gulai Ikan Kakap", "Makanan Utama", "Masak", 42000, .82, .8), ("M04", "Sate Padang", "Makanan Utama", "Bakar", 32000, .72, 1.1),
     ("M05", "Nasi Goreng Kampung", "Makanan Utama", "Masak", 28000, .66, 1.0), ("M06", "Soto Padang", "Makanan Utama", "Masak", 30000, .70, .9),
     ("M07", "Dendeng Balado", "Lauk", "Goreng", 45000, .85, .7), ("M08", "Ayam Bakar Bumbu Rujak", "Makanan Utama", "Bakar", 36000, .74, 1.2),
     ("M09", "Ikan Bakar", "Makanan Utama", "Bakar", 44000, .79, .7), ("M10", "Gado-gado", "Makanan Utama", "Masak", 24000, .64, .6),
     ("M11", "Tempe Penyet", "Lauk", "Goreng", 18000, .60, .6), ("M12", "Perkedel Jagung", "Lauk", "Goreng", 12000, .58, .5),
     ("M13", "Es Teh Manis", "Minuman", "Minuman", 8000, .50, 1.6), ("M14", "Teh Talua", "Minuman", "Minuman", 15000, .55, .6),
     ("M15", "Es Jeruk", "Minuman", "Minuman", 12000, .55, .9), ("M16", "Jus Alpukat", "Minuman", "Minuman", 18000, .62, .7),
     ("M17", "Kopi Kawa", "Minuman", "Minuman", 12000, .52, .6), ("M18", "Es Campur", "Dessert", "Dessert", 18000, .60, .5),
     ("M19", "Pisang Goreng", "Dessert", "Dessert", 15000, .58, .5), ("M20", "Nasi Putih", "Pelengkap", "Pelengkap", 6000, .45, 1.5),
     ("M21", "Kerupuk Jangek", "Pelengkap", "Pelengkap", 8000, .55, .7)]
menu = pd.DataFrame(M, columns=["menu_id", "menu_name", "category", "station", "price", "cost_ratio", "pop"])
CAT_IDX = {c: np.where(menu.category == c)[0] for c in menu.category.unique()}


def daily_counts(rng):
    rows = []
    for d in pd.date_range(START, periods=N_DAYS):
        for b, base in BASE_ORDERS.items():
            n = base * DOW[d.dayofweek] / 1.0286 * SHOCK.get(d, 1.0) * rng.normal(1, .04)
            rows.append((d, b, n))
    df = pd.DataFrame(rows, columns=["d", "b", "n"])
    for b, base in BASE_ORDERS.items():        # normalisasi agar rata-rata tepat sesuai base
        m = df.b == b
        df.loc[m, "n"] *= base / df.loc[m, "n"].mean()
    df["n"] = df.n.round().astype(int)
    return df


def build(mpp, seed=SEED):
    rng = np.random.default_rng(seed)
    pop = menu["pop"].values
    P = {c: pop[i] / pop[i].sum() for c, i in CAT_IDX.items()}
    hours, hw = list(HOUR_W), np.array(list(HOUR_W.values()))
    hw = hw / hw.sum()
    orders, items = [], []
    oid = 0
    party_p = [.18, .34, .18, .17, .06, .04, .015, .015]
    for _, r in daily_counts(rng).iterrows():
        h = rng.choice(hours, r.n, p=hw)
        mins = rng.integers(0, 60, r.n)
        mins = np.where(h == 21, mins % 30, mins)
        for hh, mm in sorted(zip(h, mins)):
            oid += 1
            stype = rng.choice(["Dine-in", "Takeaway", "Delivery"], p=[.75, .10, .15])
            party = int(rng.choice(range(1, 9), p=party_p)) if stype == "Dine-in" else 1
            n_main = max(1, int(round(party * mpp + rng.normal(0, .4))))
            n_drink = max(1, int(round(party * .65 + rng.normal(0, .4))))
            picks = list(rng.choice(np.concatenate([CAT_IDX["Makanan Utama"], CAT_IDX["Lauk"]]), n_main,
                                    p=(lambda w: w / w.sum())(pop[np.concatenate([CAT_IDX["Makanan Utama"], CAT_IDX["Lauk"]])])))
            picks += list(rng.choice(CAT_IDX["Minuman"], n_drink, p=P["Minuman"]))
            if rng.random() < .55:
                picks.append(int(rng.choice(CAT_IDX["Pelengkap"], p=P["Pelengkap"])))
            if rng.random() < .30:
                picks.append(int(rng.choice(CAT_IDX["Dessert"], p=P["Dessert"])))
            cnt = pd.Series(picks).value_counts()
            total = 0
            stn = []
            for mi, q in cnt.items():
                price = int(menu.price[mi]); total += price * int(q)
                items.append((f"O{oid:06d}", menu.menu_id[mi], int(q), price, price * int(q)))
                stn.append(STATION_BASE[menu.station[mi]])
            orders.append((f"O{oid:06d}", r.b, r.d + pd.Timedelta(hours=int(hh), minutes=int(mm)), stype, party, total,
                           max(stn) * (1 + .04 * (len(cnt) - 1))))
    o = pd.DataFrame(orders, columns=["order_id", "branch_id", "order_datetime", "service_type", "party_size", "total_amount", "_base"])
    it = pd.DataFrame(items, columns=["order_id", "menu_id", "qty", "unit_price", "subtotal"])
    return o, it, rng


# ---- kalibrasi AOV lewat bisection pada mpp ----
lo, hi = .2, 1.2
for _ in range(9):
    mid = (lo + hi) / 2
    o_, _, _ = build(mid)
    lo, hi = (mid, hi) if o_.total_amount.mean() < TARGET_AOV else (lo, mid)
mpp = (lo + hi) / 2
orders, items, rng = build(mpp)
orders["hour"] = orders.order_datetime.dt.hour
orders["date"] = orders.order_datetime.dt.normalize()

# ---- waktu persiapan: lognormal, rata-rata per cabang = target, sigma dikalibrasi ke ~18% terlambat ----
peak = orders.hour.isin([12, 13, 18, 19]).map({True: 1.12, False: 1.0}).values
z = rng.standard_normal(len(orders))
best = None
for sg in np.arange(.20, .80, .02):
    p = orders._base.values * peak * np.exp(sg * z - sg ** 2 / 2)
    for b, tgt in PREP_TARGET.items():
        m = (orders.branch_id == b).values
        p[m] *= tgt / p[m].mean()
    dl = (p > 30).mean()
    if best is None or abs(dl - TARGET_DELAY) < best[0]:
        best = (abs(dl - TARGET_DELAY), sg, p.copy())
orders["prep_time_min"] = best[2].round(1)

# ---- durasi makan & penempatan meja (tanpa tumpang-tindih) ----
dine = orders.service_type == "Dine-in"
dur = np.exp(.35 * rng.standard_normal(dine.sum()) - .35 ** 2 / 2) * (1 + .04 * (orders.loc[dine, "party_size"].values - 2))
dur *= TARGET_OCC * 30 * 720 * N_DAYS * 3 / dur.sum() * (orders.loc[dine, "party_size"].count() / orders.loc[dine, "party_size"].count())
orders["dining_duration_min"] = np.nan
orders.loc[dine, "dining_duration_min"] = np.clip(dur, 25, 240).round(0)
orders["table_id"] = None
for (b, d), g in orders[dine].groupby(["branch_id", "date"]):
    free = {t: pd.Timestamp.min for t in tables[tables.branch_id == b].table_id}
    cap = tables.set_index("table_id").capacity
    for idx, row in g.sort_values("order_datetime").iterrows():
        ok = [t for t in free if cap[t] >= row.party_size]
        okfree = [t for t in ok if free[t] <= row.order_datetime]
        pool = okfree if okfree else ok
        t = min(pool, key=lambda x: (cap[x] if okfree else 0, free[x]))
        start = max(row.order_datetime, free[t])
        free[t] = start + pd.Timedelta(minutes=float(row.dining_duration_min))
        orders.at[idx, "table_id"] = t
orders["payment_method"] = rng.choice(["Tunai", "QRIS", "Transfer", "Kartu"], len(orders), p=[.30, .45, .10, .15])
orders.loc[orders.service_type == "Delivery", "payment_method"] = rng.choice(["QRIS", "Transfer"], (orders.service_type == "Delivery").sum(), p=[.8, .2])
ar = areas.groupby("branch_id").area_id.apply(list).to_dict()
allar = areas.area_id.tolist()
orders["customer_area"] = [rng.choice(ar[b]) if rng.random() < .9 else rng.choice(allar) for b in orders.branch_id]
orders["customer_area"] = orders.customer_area.map(areas.set_index("area_id").area_name)

# ---- harga pokok (food_cost): skala rasio agar margin keseluruhan ~28% ----
sold = items.groupby("menu_id").qty.sum()
menu["sold"] = menu.menu_id.map(sold)
f = TARGET_COST_RATIO / ((menu.price * menu.cost_ratio * menu.sold).sum() / (menu.price * menu.sold).sum())
menu["food_cost"] = (np.minimum(menu.cost_ratio * f, .92) * menu.price / 100).round() * 100
menu_cost = menu[["menu_id", "menu_name", "category", "station", "price", "food_cost"]].rename(columns={"price": "harga_jual"})

# ---- feedback ----
POS = ["Rendangnya empuk dan bumbunya meresap, porsinya pas", "Pelayanan ramah dan suasana saung nyaman untuk keluarga",
       "Rasanya otentik seperti masakan rumah, pasti kembali lagi", "Makanan datang cepat dan masih hangat",
       "Tempat bersih, pelayan sopan, harga sesuai", "Ayam bakarnya wangi dan enak, anak-anak suka",
       "Sate Padang kuahnya mantap, rasa khas Minang", "Tempatnya adem dan cocok untuk makan bersama keluarga"]
NEU = ["Rasa lumayan enak tapi tempatnya cukup ramai", "Harga standar, rasa biasa saja", "Porsi cukup, pelayanan biasa saja",
       "Makanan enak tetapi parkir agak sempit"]
NEG = ["Makanan datang terlalu lama, menunggu lebih dari 30 menit", "Pesanan lama sekali padahal tidak terlalu ramai",
       "Lauk sudah dingin saat disajikan, pelayanan lambat", "Menu yang dipesan habis dan pelayanan kurang ramah",
       "Antar pesanan terlambat dan nasi sudah dingin", "Terlalu lama menunggu, rasa biasa saja"]
fb = []
for r in orders.itertuples():
    pr = .18 + (.25 if r.prep_time_min > 30 else 0) + .05
    if rng.random() > pr:
        continue
    rating = int(np.clip(round(4.4 - .07 * (r.prep_time_min - 22) + rng.normal(0, .7)), 1, 5))
    text = rng.choice(POS if rating >= 4 else NEU if rating == 3 else NEG)
    if rng.random() < .12:
        text = None
    fb.append((r.order_id, rating, text))
feedback = pd.DataFrame(fb, columns=["order_id", "rating", "review_text"])

# ---- inventory harian ----
ING = [("Daging Sapi", "kg", 135000, 18), ("Daging Ayam", "kg", 38000, 30), ("Ikan Kakap", "kg", 60000, 12), ("Telur Ayam", "butir", 2500, 60),
       ("Beras", "kg", 14000, 35), ("Santan Kelapa", "liter", 25000, 20), ("Cabai Merah", "kg", 55000, 9), ("Bawang Merah", "kg", 40000, 7),
       ("Bawang Putih", "kg", 38000, 4), ("Tempe", "kg", 22000, 6), ("Sayuran Segar", "kg", 18000, 10), ("Minyak Goreng", "liter", 18000, 15),
       ("Teh", "kg", 90000, 1.2), ("Kopi", "kg", 120000, 1.5), ("Alpukat", "kg", 30000, 5), ("Gula Pasir", "kg", 17000, 6), ("Jeruk", "kg", 28000, 6)]
cnt = orders.groupby(["branch_id", "date"]).size()
inv = []
for b in branches.branch_id:
    for k, (nm, un, uc, rate) in enumerate(ING, 1):
        iid = f"{b[-2:]}-I{k:02d}"
        avg = rate * BASE_ORDERS[b] / 100
        stock, pending = avg * 4, None
        for d in pd.date_range(START, periods=N_DAYS):
            if pending is not None and pending <= d:
                stock, pending = avg * 4.2, None
            used = rate * cnt[(b, d)] / 100 * rng.normal(1, .08)
            waste = used * WASTE_RATE[b] * rng.normal(1, .25)
            stock = max(stock - used - waste, 0)
            minst = avg * 1.5
            if stock < avg * 2.5 and pending is None:      # titik pemesanan ulang 2,5 hari; batas minimum 1,5 hari
                pending = d + pd.Timedelta(days=int(rng.choice([1, 2, 3], p=[.70, .22, .08])))
            inv.append((d, b, iid, nm, un, round(used, 2), round(max(waste, 0), 2), uc, round(stock, 2), round(minst, 2)))
inventory = pd.DataFrame(inv, columns=["log_date", "branch_id", "item_id", "item_name", "unit", "qty_used", "qty_waste", "unit_cost", "stock_end", "min_stock"])

# ====================== INJEKSI MASALAH KUALITAS DATA (data mentah) ======================
r2 = np.random.default_rng(SEED + 1)
o = orders[["order_id", "branch_id", "table_id", "order_datetime", "service_type", "party_size", "payment_method",
            "customer_area", "prep_time_min", "dining_duration_min", "total_amount"]].copy()
o["order_datetime"] = o.order_datetime.dt.strftime("%Y-%m-%d %H:%M:%S")
ii = r2.choice(len(o), 180, replace=False)                      # format tanggal tidak konsisten
o.loc[o.index[ii], "order_datetime"] = pd.to_datetime(o.loc[o.index[ii], "order_datetime"]).dt.strftime("%d/%m/%Y %H:%M")
o["total_amount"] = o.total_amount.astype(object)
ii = r2.choice(len(o), 300, replace=False)                      # tipe data salah (teks "Rp ...")
o.loc[o.index[ii], "total_amount"] = [f"Rp {int(v):,}".replace(",", ".") for v in orders.total_amount.values[ii]]
o.loc[r2.choice(len(o), 120, replace=False), "prep_time_min"] = np.nan   # nilai kosong
o.loc[r2.choice(len(o), 300, replace=False), "customer_area"] = np.nan
o.loc[r2.choice(len(o), 80, replace=False), "payment_method"] = np.nan
ii = r2.choice(len(o), 25, replace=False)                       # outlier prep time
o.loc[o.index[ii], "prep_time_min"] = r2.choice([0, 0.0, 240, 480, 999], 25)
ii = r2.choice(np.where(dine)[0], 15, replace=False)            # outlier party size
o.loc[o.index[ii], "party_size"] = r2.choice([40, 55, 99], 15)
ii = r2.choice(len(o), 10, replace=False)                       # outlier total (negatif / x100)
o.loc[o.index[ii[:5]], "total_amount"] = -orders.total_amount.values[ii[:5]]
o.loc[o.index[ii[5:]], "total_amount"] = orders.total_amount.values[ii[5:]] * 100
ii = r2.choice(len(o), 600, replace=False)                      # format tidak konsisten service_type
VAR = {"Dine-in": ["dine in", "DINE-IN", " Dine-in ", "dine-in"], "Takeaway": ["take away", "TAKEAWAY", "takeaway "],
       "Delivery": ["delivery ", "DELIVERY", "Delivery "]}
o.loc[o.index[ii], "service_type"] = [r2.choice(VAR[v]) for v in o.loc[o.index[ii], "service_type"]]
ii = r2.choice(len(o), 150, replace=False)
o.loc[o.index[ii], "payment_method"] = o.loc[o.index[ii], "payment_method"].map(lambda v: v.lower() if isinstance(v, str) else v)
ii = r2.choice(len(o), 200, replace=False)
o.loc[o.index[ii], "customer_area"] = o.loc[o.index[ii], "customer_area"].map(lambda v: (" " + v.upper()) if isinstance(v, str) else v)
ii = r2.choice(len(o), 90, replace=False)
o.loc[o.index[ii], "branch_id"] = o.loc[o.index[ii], "branch_id"].map(lambda v: v.lower() + " ")
o = pd.concat([o, o.iloc[r2.choice(len(orders), 100, replace=False)]], ignore_index=True)   # duplikat
o = o.sample(frac=1, random_state=SEED).reset_index(drop=True)
dup_ids = o.order_id[o.duplicated(keep=False)].unique()

it = items.copy()
it = pd.concat([it, it[it.order_id.isin(dup_ids)].sample(frac=1, random_state=1).iloc[:0], it.iloc[r2.choice(len(it), 150, replace=False)]], ignore_index=True)
it["qty"] = it.qty.astype(float)

inv_raw = inventory.copy()
inv_raw.loc[r2.choice(len(inv_raw), 12, replace=False), "stock_end"] = np.nan
inv_raw.loc[r2.choice(len(inv_raw), 8, replace=False), "stock_end"] = -r2.integers(1, 20, 8)
inv_raw = pd.concat([inv_raw, inv_raw.iloc[r2.choice(len(inv_raw), 10, replace=False)]], ignore_index=True)

fb_raw = feedback.copy()
fb_raw.loc[r2.choice(len(fb_raw), 12, replace=False), "rating"] = r2.choice([0, 6, 9], 12)
fb_raw = pd.concat([fb_raw, fb_raw.iloc[r2.choice(len(fb_raw), 20, replace=False)]], ignore_index=True)

for name, df in {"orders": o, "order_items": it, "menu_cost": menu_cost, "inventory": inv_raw, "tables": tables,
                 "feedback": fb_raw, "branches": branches, "areas": areas}.items():
    df.to_csv(os.path.join(RAW, f"{name}.csv"), index=False)
    print(f"{name:12s} {len(df):7d} baris")
print(f"param kalibrasi: mpp={mpp:.3f}, sigma_prep={best[1]:.2f}")
