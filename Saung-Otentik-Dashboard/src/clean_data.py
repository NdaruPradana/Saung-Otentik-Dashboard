"""
clean_data.py - Membersihkan data mentah (data/raw) -> data/clean, sambil mencatat jumlah masalah sebelum/sesudah.
Jalankan: python src/clean_data.py
"""
import os, json
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW, CLEAN = os.path.join(ROOT, "data", "raw"), os.path.join(ROOT, "data", "clean")
os.makedirs(CLEAN, exist_ok=True)
rd = lambda n: pd.read_csv(os.path.join(RAW, f"{n}.csv"))
orders, items, menu, inv = rd("orders"), rd("order_items"), rd("menu_cost"), rd("inventory")
tables, fb, branches, areas = rd("tables"), rd("feedback"), rd("branches"), rd("areas")
log = {"baris_awal": {"orders": len(orders), "order_items": len(items), "inventory": len(inv), "feedback": len(fb)}}

# ---------- fungsi pendeteksi masalah (dipakai sebelum dan sesudah) ----------
def issues(o, it, iv, f):
    d = {}
    d["kosong_prep_time"] = int(o.prep_time_min.isna().sum())
    d["kosong_customer_area"] = int(o.customer_area.isna().sum())
    d["kosong_payment_method"] = int(o.payment_method.isna().sum())
    d["kosong_stock_end"] = int(iv.stock_end.isna().sum())
    d["duplikat_orders"] = int(o.duplicated().sum())
    d["duplikat_order_items"] = int(it.duplicated().sum())
    d["duplikat_inventory"] = int(iv.duplicated().sum())
    d["duplikat_feedback"] = int(f.duplicated().sum())
    ta = o.total_amount.astype(str)
    d["tipe_total_amount_teks"] = int(ta.str.contains("Rp", na=False).sum())
    dt = o.order_datetime.astype(str)
    d["tipe_tanggal_non_iso"] = int((~dt.str.match(r"^\d{4}-\d{2}-\d{2} ")).sum())
    p = pd.to_numeric(o.prep_time_min, errors="coerce")
    d["outlier_prep_time"] = int(((p < 3) | (p > 120)).sum())
    d["outlier_party_size"] = int((o.party_size > 12).sum())
    t = pd.to_numeric(o.total_amount.astype(str).str.replace(r"[Rp\s\.]", "", regex=True), errors="coerce")
    d["outlier_total_amount"] = int(((t <= 0) | (t > 2_000_000)).sum())
    d["outlier_stock_negatif"] = int((iv.stock_end < 0).sum())
    d["outlier_rating"] = int((~f.rating.between(1, 5)).sum())
    st = o.service_type.astype(str)
    d["format_service_type"] = int((~st.isin(["Dine-in", "Takeaway", "Delivery"])).sum())
    pm = o.payment_method.dropna().astype(str)
    d["format_payment_method"] = int((~pm.isin(["Tunai", "QRIS", "Transfer", "Kartu", "Tidak Tercatat"])).sum())
    ca = o.customer_area.dropna().astype(str)
    d["format_customer_area"] = int((~ca.isin(list(areas.area_name) + ["Tidak Diketahui"])).sum())
    d["format_branch_id"] = int((~o.branch_id.astype(str).isin(["BR01", "BR02", "BR03"])).sum())
    return d

log["sebelum"] = issues(orders, items, inv, fb)

# ---------- 1. duplikat ----------
orders = orders.drop_duplicates().copy()
items = items.drop_duplicates().copy()
inv = inv.drop_duplicates().copy()
fb = fb.drop_duplicates().copy()

# ---------- 2. format tidak konsisten ----------
orders["branch_id"] = orders.branch_id.str.strip().str.upper()
orders["service_type"] = (orders.service_type.str.strip().str.lower().str.replace(r"[\s\-]+", "", regex=True)
                          .map({"dinein": "Dine-in", "takeaway": "Takeaway", "delivery": "Delivery"}))
orders["payment_method"] = orders.payment_method.str.strip().replace({"qris": "QRIS", "tunai": "Tunai", "transfer": "Transfer", "kartu": "Kartu"})
orders["payment_method"] = orders.payment_method.str.title().replace({"Qris": "QRIS"})
orders["customer_area"] = orders.customer_area.str.strip().str.title()
orders["customer_area"] = orders.customer_area.replace({"Koto Xi Tarusan": "Koto XI Tarusan"})

# ---------- 3. tipe data ----------
orders["total_amount"] = pd.to_numeric(orders.total_amount.astype(str).str.replace(r"Rp|\s|\.", "", regex=True), errors="coerce")
def parse_dt(s):
    a = pd.to_datetime(s, format="%Y-%m-%d %H:%M:%S", errors="coerce")
    b = pd.to_datetime(s, format="%d/%m/%Y %H:%M", errors="coerce")
    return a.fillna(b)
orders["order_datetime"] = parse_dt(orders.order_datetime)
items["qty"] = items.qty.astype(int)
inv["log_date"] = pd.to_datetime(inv.log_date)

# ---------- 4. outlier tidak wajar (aturan bisnis) ----------
orders.loc[~orders.prep_time_min.between(3, 120), "prep_time_min"] = np.nan          # input salah (0, 240, 480, 999 menit)
orders.loc[orders.party_size > 12, "party_size"] = np.nan                              # kapasitas meja maksimum 8
# total_amount dihitung ulang dari order_items (sumber kebenaran) -> memperbaiki nilai negatif/x100
recalc = items.groupby("order_id").subtotal.sum()
orders["total_amount"] = orders.order_id.map(recalc)
inv.loc[inv.stock_end < 0, "stock_end"] = np.nan
fb = fb[fb.rating.between(1, 5)].copy()

# ---------- 5. nilai kosong ----------
med_prep = orders.groupby(["branch_id", "service_type"]).prep_time_min.transform("median")
orders["prep_time_min"] = orders.prep_time_min.fillna(med_prep).round(1)
dine = orders.service_type.eq("Dine-in")
orders.loc[dine, "party_size"] = orders.loc[dine, "party_size"].fillna(orders.loc[dine, "party_size"].median())
orders.loc[~dine, "party_size"] = orders.loc[~dine, "party_size"].fillna(1)
orders["party_size"] = orders.party_size.astype(int)
orders["customer_area"] = orders.customer_area.fillna("Tidak Diketahui")
orders["payment_method"] = orders.payment_method.fillna("Tidak Tercatat")
inv = inv.sort_values(["branch_id", "item_id", "log_date"])
inv["stock_end"] = inv.groupby(["branch_id", "item_id"]).stock_end.transform(lambda s: s.ffill().bfill())

orders = orders.sort_values("order_datetime").reset_index(drop=True)
log["sesudah"] = issues(
    orders.assign(order_datetime=orders.order_datetime.dt.strftime("%Y-%m-%d %H:%M:%S")), items, inv, fb)
log["baris_akhir"] = {"orders": len(orders), "order_items": len(items), "inventory": len(inv), "feedback": len(fb)}

# integritas referensial
log["integritas"] = {
    "items_tanpa_order": int((~items.order_id.isin(orders.order_id)).sum()),
    "items_tanpa_menu": int((~items.menu_id.isin(menu.menu_id)).sum()),
    "feedback_tanpa_order": int((~fb.order_id.isin(orders.order_id)).sum()),
    "orders_tanpa_cabang": int((~orders.branch_id.isin(branches.branch_id)).sum()),
    "meja_tidak_dikenal": int((orders.table_id.notna() & ~orders.table_id.isin(tables.table_id)).sum())}

for n, df in {"orders": orders, "order_items": items, "menu_cost": menu, "inventory": inv, "tables": tables,
              "feedback": fb, "branches": branches, "areas": areas}.items():
    df.to_csv(os.path.join(CLEAN, f"{n}.csv"), index=False)
json.dump(log, open(os.path.join(ROOT, "data", "cleaning_log.json"), "w"), indent=1, default=int)
print(json.dumps(log, indent=1, default=int))
