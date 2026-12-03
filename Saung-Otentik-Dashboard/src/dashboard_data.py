"""dashboard_data.py - Lapisan data dashboard: filter, agregasi, KPI, dan insight otomatis.

Dipisahkan dari app/main.py agar setiap angka di dashboard bisa diuji ulang tanpa Streamlit
(lihat Bab 7.2 Validasi Akurasi Data dan Metrik). Semua fungsi hanya memakai pandas/numpy.
"""
import numpy as np
import pandas as pd

from metrics import LATE_LIMIT, OPEN_MIN, add_order_metrics, revenue_decline

ALL = "Semua"
OPEN_HOUR, CLOSE_HOUR = 10, 22
PEAK_HOURS = [12, 13, 18, 19]
# Urutan prioritas station: station dengan waktu dasar terlama menentukan waktu persiapan pesanan
STATION_RANK = {"Bakar": 6, "Masak": 5, "Goreng": 4, "Dessert": 3, "Minuman": 2, "Pelengkap": 1}
DAY_NAMES = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]

# Target KPI sesuai Bab 1.6 laporan (nilai per hari per cabang untuk Revenue dan Orders)
TARGETS = {
    "revenue_day": 13_750_000, "orders_day": 200, "prep": 18.0, "delayed": 10.0,
    "occupancy": 75.0, "margin": 30.0, "waste": 5.0, "aov": 68_750,
}
BASELINE = {
    "revenue_day": 12_500_000, "orders_day": 180, "prep": 22.0, "delayed": 18.0,
    "occupancy": 62.0, "margin": 28.0, "waste": 8.0, "aov": 69_444,
}
RULES = {"low_margin": 25.0, "delayed": 10.0, "waste": 5.0, "revenue_drop": 0.15}


# --------------------------------------------------------------------------------------------
# Persiapan data (dijalankan sekali, hasilnya di-cache oleh Streamlit)
# --------------------------------------------------------------------------------------------
def prepare(d):
    """Tambahkan kolom turunan yang dipakai banyak halaman."""
    menu = d["menu"].copy()
    menu["margin_pct"] = (menu.harga_jual - menu.food_cost) / menu.harga_jual * 100

    items = d["items"].merge(menu[["menu_id", "menu_name", "category", "station", "food_cost"]], on="menu_id", how="left")
    items["cost"] = items.qty * items.food_cost

    o = add_order_metrics(d["orders"])
    o["dow"] = o.order_datetime.dt.dayofweek
    o["day_name"] = o.dow.map(dict(enumerate(DAY_NAMES)))
    o["is_weekend"] = o.dow >= 5
    o["is_peak"] = o.hour.isin(PEAK_HOURS)
    # Station utama = station paling lama di dalam pesanan (penentu waktu persiapan)
    st_rank = items.assign(r=items.station.map(STATION_RANK)).groupby("order_id").r.max()
    inv_rank = {v: k for k, v in STATION_RANK.items()}
    o["main_station"] = o.order_id.map(st_rank).map(inv_rank)
    names = d["branches"].set_index("branch_id").branch_name
    o["branch_name"] = o.branch_id.map(names)

    inv = d["inv"].copy()
    inv["branch_name"] = inv.branch_id.map(names)
    inv["cost_used"] = inv.qty_used * inv.unit_cost
    inv["cost_waste"] = inv.qty_waste * inv.unit_cost

    fb = d["fb"].assign(review_text=d["fb"].review_text.fillna("").astype(str).str.strip())
    fb = fb.merge(o[["order_id", "branch_id", "branch_name", "date", "service_type", "is_delayed",
                          "dow", "is_weekend"]], on="order_id", how="left")
    return dict(orders=o, items=items, menu=menu, inv=inv, fb=fb, tables=d["tables"],
                branches=d["branches"], areas=d["areas"])


# --------------------------------------------------------------------------------------------
# Filter global: tanggal, jenis hari, cabang, kategori menu, layanan
# --------------------------------------------------------------------------------------------
def apply_filters(p, start, end, branches, category=ALL, service=ALL, daytype=ALL):
    start, end = pd.Timestamp(start), pd.Timestamp(end)
    o_all = p["orders"]

    def day_mask(dates, dow):
        m = (dates >= start) & (dates <= end)
        if daytype == "Hari kerja":
            m &= dow < 5
        elif daytype == "Akhir pekan":
            m &= dow >= 5
        return m

    base = o_all[o_all.branch_id.isin(branches)]          # sebelum filter tanggal (untuk aturan 7 hari)
    if service != ALL:
        base = base[base.service_type == service]

    items = p["items"][p["items"].order_id.isin(base.order_id)]
    if category != ALL:
        items = items[items.category == category]
        base = base[base.order_id.isin(items.order_id)]
    # Pendapatan per pesanan mengikuti kategori terpilih (= total_amount bila kategori "Semua")
    base = base.assign(revenue=base.order_id.map(items.groupby("order_id").subtotal.sum()).fillna(0))
    base = base.assign(cost=base.order_id.map(items.groupby("order_id").cost.sum()).fillna(0))

    o = base[day_mask(base.date, base.dow)]
    items = items[items.order_id.isin(o.order_id)]

    # Okupansi meja tidak bergantung kategori/layanan: selalu dari seluruh pesanan dine-in
    occ_src = o_all[o_all.branch_id.isin(branches)]
    occ_src = occ_src[day_mask(occ_src.date, occ_src.dow)]

    inv = p["inv"][p["inv"].branch_id.isin(branches)]
    inv = inv[day_mask(inv.log_date, inv.log_date.dt.dayofweek)]

    fb = p["fb"][p["fb"].order_id.isin(o.order_id)]
    return dict(o=o, o_hist=base, items=items, inv=inv, fb=fb, occ_src=occ_src, branches=list(branches),
                start=start, end=end, category=category, service=service, daytype=daytype)


# --------------------------------------------------------------------------------------------
# KPI (Bab 1.6)
# --------------------------------------------------------------------------------------------
def occupancy_daily(occ_src, n_tables=30):
    di = occ_src[occ_src.service_type == "Dine-in"]
    d = di.groupby(["branch_id", "date"]).dining_duration_min.sum().rename("table_minutes").reset_index()
    d["occupancy_pct"] = d.table_minutes / (n_tables * OPEN_MIN) * 100
    return d


def compute_kpis(f):
    o, items, inv = f["o"], f["items"], f["inv"]
    n_days = max(o.date.nunique(), 1)
    n_br = max(o.branch_id.nunique(), 1)
    rev = o.revenue.sum()
    cost = items.cost.sum()
    occ = occupancy_daily(f["occ_src"])
    used = inv.cost_used.sum()
    return {
        "revenue": rev,
        "revenue_day": rev / n_days / n_br,
        "orders": len(o),
        "orders_day": len(o) / n_days / n_br,
        "aov": rev / len(o) if len(o) else 0,
        "prep": o.prep_time_min.mean() if len(o) else 0,
        "prep_median": o.prep_time_min.median() if len(o) else 0,
        "prep_p90": o.prep_time_min.quantile(.9) if len(o) else 0,
        "delayed": o.is_delayed.mean() * 100 if len(o) else 0,
        "occupancy": occ.occupancy_pct.mean() if len(occ) else 0,
        "food_cost": cost,
        "profit": rev - cost,
        "margin": (rev - cost) / rev * 100 if rev else 0,
        "waste": inv.cost_waste.sum() / used * 100 if used else 0,
        "n_days": n_days, "n_branches": n_br,
        "portions": int(items.qty.sum()),
        "party": o.party_size.mean() if len(o) else 0,
    }


def kpi_status(key, value):
    """True bila KPI memenuhi target. Untuk prep, delayed, waste: semakin kecil semakin baik."""
    lower_better = key in ("prep", "delayed", "waste")
    return value <= TARGETS[key] if lower_better else value >= TARGETS[key]


# --------------------------------------------------------------------------------------------
# Agregasi per halaman
# --------------------------------------------------------------------------------------------
def daily_revenue(f):
    return f["o"].groupby(["date", "branch_name"]).revenue.sum().rename("revenue").reset_index()


def revenue_alerts(f):
    """Aturan 5: pendapatan harian per cabang turun > 15% dibanding rata-rata 7 hari sebelumnya."""
    hist = f["o_hist"].copy()
    hist["total_amount"] = hist.revenue
    rd = revenue_decline(hist, RULES["revenue_drop"])
    rd = rd[(rd.date >= f["start"]) & (rd.date <= f["end"])]
    if f["daytype"] == "Hari kerja":
        rd = rd[rd.date.dt.dayofweek < 5]
    elif f["daytype"] == "Akhir pekan":
        rd = rd[rd.date.dt.dayofweek >= 5]
    return rd


def branch_summary(f):
    o, items = f["o"], f["items"]
    g = o.groupby(["branch_id", "branch_name"]).agg(
        revenue=("revenue", "sum"), orders=("order_id", "count"), prep=("prep_time_min", "mean"),
        delayed=("is_delayed", "mean"), cost=("cost", "sum")).reset_index()
    g["aov"] = g.revenue / g.orders
    g["delayed"] *= 100
    g["margin"] = (g.revenue - g.cost) / g.revenue * 100
    g["share"] = g.revenue / g.revenue.sum() * 100
    inv = f["inv"].groupby("branch_id")[["cost_used", "cost_waste"]].sum()
    g["waste"] = g.branch_id.map(inv.cost_waste / inv.cost_used * 100)
    occ = occupancy_daily(f["occ_src"]).groupby("branch_id").occupancy_pct.mean()
    g["occupancy"] = g.branch_id.map(occ)
    return g.sort_values("revenue", ascending=False)


def menu_table(f, menu):
    it = f["items"]
    q = it.groupby("menu_id").agg(qty=("qty", "sum"), revenue=("subtotal", "sum"), cost=("cost", "sum"))
    m = menu.merge(q, left_on="menu_id", right_index=True, how="left").fillna({"qty": 0, "revenue": 0, "cost": 0})
    if f["category"] != ALL:
        m = m[m.category == f["category"]]
    m["profit"] = m.revenue - m.cost
    m["food_cost_pct"] = m.food_cost / m.harga_jual * 100
    return m


def hourly_occupancy(occ_src, n_tables=30):
    """Persentase menit-meja terpakai per cabang per jam (10.00-21.59)."""
    di = occ_src[occ_src.service_type == "Dine-in"]
    if di.empty:
        return pd.DataFrame(columns=["branch_name", "hour", "occupancy_pct"])
    start = (di.order_datetime.dt.hour * 60 + di.order_datetime.dt.minute).to_numpy()
    end = np.minimum(start + di.dining_duration_min.to_numpy(), CLOSE_HOUR * 60)
    hours = np.arange(OPEN_HOUR, CLOSE_HOUR)
    overlap = np.clip(np.minimum(end[:, None], (hours + 1) * 60) - np.maximum(start[:, None], hours * 60), 0, None)
    df = pd.DataFrame(overlap, columns=hours)
    df["branch_name"] = di.branch_name.to_numpy()
    days = di.groupby("branch_name").date.nunique()
    g = df.groupby("branch_name").sum()
    g = g.div(days * n_tables * 60, axis=0) * 100
    return g.reset_index().melt(id_vars="branch_name", var_name="hour", value_name="occupancy_pct")


def table_utilization(occ_src, tables, branch_id):
    di = occ_src[(occ_src.service_type == "Dine-in") & (occ_src.branch_id == branch_id)]
    n_days = max(occ_src.date.nunique(), 1)
    g = di.groupby("table_id").agg(orders=("order_id", "count"), minutes=("dining_duration_min", "sum"),
                                   party=("party_size", "mean"))
    t = tables[tables.branch_id == branch_id].merge(g, left_on="table_id", right_index=True, how="left").fillna(0)
    t["util_pct"] = t.minutes / (n_days * OPEN_MIN) * 100
    t["turnover"] = t.orders / n_days
    return t


def latest_stock(inv):
    if inv.empty:
        return inv
    last = inv[inv.log_date == inv.log_date.max()].copy()
    last["ratio"] = last.stock_end / last.min_stock
    last["status"] = np.select([last.ratio < .65, last.ratio < 1], ["Kritis", "Menipis"], "Aman")
    last["stock_value"] = last.stock_end * last.unit_cost
    return last


# --------------------------------------------------------------------------------------------
# Insight otomatis: 5 aturan bisnis Bab 1.7
# --------------------------------------------------------------------------------------------
def fmt_rp(x):
    return "Rp" + f"{x:,.0f}".replace(",", ".")


def fmt_num(x, n=0):
    return f"{x:,.{n}f}".replace(",", "#").replace(".", ",").replace("#", ".")


def fmt_pct(x, n=1):
    return f"{x:.{n}f}".replace(".", ",") + "%"


def automated_insights(f, menu, k):
    out = []

    # 1. Low Margin Alert
    mt = menu_table(f, menu)
    low = mt[mt.margin_pct < RULES["low_margin"]].sort_values("margin_pct")
    if len(low):
        share = low.revenue.sum() / max(mt.revenue.sum(), 1) * 100
        worst = ", ".join(f"{r.menu_name} ({fmt_pct(r.margin_pct)})" for r in low.head(3).itertuples())
        out.append(dict(rule="Low Margin Alert", level="critical", ok=False,
                        text=f"{len(low)} dari {len(mt)} menu bermargin di bawah 25%, menyumbang {fmt_pct(share)} pendapatan. "
                             f"Terendah: {worst}.",
                        action="Evaluasi harga jual dan biaya bahan baku menu tersebut."))
    else:
        out.append(dict(rule="Low Margin Alert", level="ok", ok=True,
                        text="Semua menu pada filter ini bermargin minimal 25%.", action=""))

    # 2. Delayed Orders Alert
    o = f["o"]
    if len(o) and k["delayed"] > RULES["delayed"]:
        by_b = o.groupby("branch_name").is_delayed.mean().mul(100).sort_values(ascending=False)
        by_s = o.groupby("main_station").is_delayed.mean().mul(100).sort_values(ascending=False)
        peak = o[o.is_peak].is_delayed.mean() * 100
        out.append(dict(rule="Delayed Orders Alert", level="critical", ok=False,
                        text=f"{fmt_pct(k['delayed'])} pesanan disiapkan lebih dari {LATE_LIMIT} menit (batas 10%). "
                             f"Tertinggi di {by_b.index[0]} ({fmt_pct(by_b.iloc[0])}) dan station {by_s.index[0]} "
                             f"({fmt_pct(by_s.iloc[0])}); pada jam puncak mencapai {fmt_pct(peak)}.",
                        action="Evaluasi kapasitas dan pembagian pekerjaan dapur, terutama station dan jam tersebut."))
    else:
        out.append(dict(rule="Delayed Orders Alert", level="ok", ok=True,
                        text=f"Pesanan terlambat {fmt_pct(k['delayed'])}, masih di bawah batas 10%.", action=""))

    # 3. Critical Stock Alert
    ls = latest_stock(f["inv"])
    below = ls[ls.stock_end < ls.min_stock].sort_values("ratio") if len(ls) else ls
    if len(below):
        names = ", ".join(f"{r.item_name} {r.branch_name} ({fmt_num(r.stock_end, 1)}/{fmt_num(r.min_stock)} {r.unit})"
                          for r in below.head(3).itertuples())
        tgl = ls.log_date.max().strftime("%d %b %Y")
        out.append(dict(rule="Critical Stock Alert", level="warning", ok=False,
                        text=f"Per {tgl}, {len(below)} bahan berada di bawah batas minimum: {names}.",
                        action="Segera lakukan pengadaan bahan baku."))
    else:
        out.append(dict(rule="Critical Stock Alert", level="ok", ok=True,
                        text="Tidak ada bahan di bawah batas minimum pada tanggal terakhir periode.", action=""))

    # 4. High Food Waste Alert
    if k["waste"] > RULES["waste"]:
        inv = f["inv"]
        wb = (inv.groupby("branch_name").cost_waste.sum() / inv.groupby("branch_name").cost_used.sum() * 100).sort_values(ascending=False)
        wi = inv.groupby("item_name").cost_waste.sum().sort_values(ascending=False)
        out.append(dict(rule="High Food Waste Alert", level="warning", ok=False,
                        text=f"Biaya bahan terbuang {fmt_pct(k['waste'])} dari biaya bahan terpakai (batas 5%), "
                             f"senilai {fmt_rp(inv.cost_waste.sum())}. Tertinggi di {wb.index[0]} ({fmt_pct(wb.iloc[0])}); "
                             f"bahan dengan nilai limbah terbesar: {wi.index[0]}.",
                        action="Evaluasi penggunaan dan penyimpanan bahan baku (FIFO, porsi, perkiraan kebutuhan)."))
    else:
        out.append(dict(rule="High Food Waste Alert", level="ok", ok=True,
                        text=f"Food waste {fmt_pct(k['waste'])}, sesuai target maksimal 5%.", action=""))

    # 5. Revenue Decline Alert
    ra = revenue_alerts(f)
    hits = ra[ra.alert].merge(f["o"][["branch_id", "branch_name"]].drop_duplicates(), on="branch_id")
    if len(hits):
        worst = hits.sort_values("change_pct").head(3)
        lst = "; ".join(f"{r.branch_name} {r.date.strftime('%d %b')} ({fmt_pct(r.change_pct)})" for r in worst.itertuples())
        out.append(dict(rule="Revenue Decline Alert", level="critical", ok=False,
                        text=f"{len(hits)} hari-cabang dengan pendapatan turun lebih dari 15% dibanding rata-rata 7 hari "
                             f"sebelumnya. Penurunan terbesar: {lst}.",
                        action="Evaluasi menu, promosi, dan pola penjualan pada tanggal tersebut."))
    else:
        out.append(dict(rule="Revenue Decline Alert", level="ok", ok=True,
                        text="Tidak ada penurunan pendapatan harian lebih dari 15% pada periode ini.", action=""))
    return out
