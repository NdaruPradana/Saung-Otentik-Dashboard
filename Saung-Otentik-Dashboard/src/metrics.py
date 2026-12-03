"""metrics.py - Metrik turunan dan KPI (dipakai notebook dan dashboard)."""
import os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LATE_LIMIT = 30          # menit; pesanan terlambat jika waktu persiapan > 30 menit
OPEN_MIN = 12 * 60       # jam operasional 10.00-22.00


def load(clean_dir=os.path.join(ROOT, "data", "clean")):
    rd = lambda n, **k: pd.read_csv(os.path.join(clean_dir, f"{n}.csv"), **k)
    return dict(orders=rd("orders", parse_dates=["order_datetime"]), items=rd("order_items"), menu=rd("menu_cost"),
                inv=rd("inventory", parse_dates=["log_date"]), tables=rd("tables"), fb=rd("feedback"),
                branches=rd("branches"), areas=rd("areas"))


def add_order_metrics(o):
    o = o.copy()
    o["date"] = o.order_datetime.dt.normalize()
    o["hour"] = o.order_datetime.dt.hour
    o["is_delayed"] = o.prep_time_min > LATE_LIMIT                      # Pesanan terlambat
    return o


def menu_margin(menu, items):
    m = menu.copy()
    m["margin_pct"] = (m.harga_jual - m.food_cost) / m.harga_jual * 100   # Margin menu
    q = items.groupby("menu_id").qty.sum()
    m["qty_terjual"] = m.menu_id.map(q)
    return m


def occupancy(o, n_tables=30):
    d = o[o.service_type == "Dine-in"].groupby(["branch_id", "date"]).dining_duration_min.sum().rename("table_minutes").reset_index()
    d["occupancy_pct"] = d.table_minutes / (n_tables * OPEN_MIN) * 100  # Okupansi meja
    return d


def food_waste(inv):
    x = inv.assign(cost_used=inv.qty_used * inv.unit_cost, cost_waste=inv.qty_waste * inv.unit_cost)
    return x.cost_waste.sum() / x.cost_used.sum() * 100


def kpis(d, branch=None):
    o = add_order_metrics(d["orders"]); inv = d["inv"]
    if branch:
        o, inv = o[o.branch_id == branch], inv[inv.branch_id == branch]
    mm = menu_margin(d["menu"], d["items"][d["items"].order_id.isin(o.order_id)])
    it = d["items"][d["items"].order_id.isin(o.order_id)].merge(d["menu"][["menu_id", "food_cost"]], on="menu_id")
    cost = (it.qty * it.food_cost).sum()
    days = o.date.nunique()
    nb = o.branch_id.nunique()
    return {"Total Revenue (Rp/hari/cabang)": o.total_amount.sum() / days / nb, "Total Orders (/hari/cabang)": len(o) / days / nb,
            "Avg Prep Time (menit)": o.prep_time_min.mean(), "Delayed Orders (%)": o.is_delayed.mean() * 100,
            "Occupancy Rate (%)": occupancy(o).occupancy_pct.mean(), "Profit Margin (%)": (o.total_amount.sum() - cost) / o.total_amount.sum() * 100,
            "Food Waste (%)": food_waste(inv), "AOV (Rp)": o.total_amount.mean()}


def revenue_decline(o, threshold=.15):
    """Aturan: pendapatan harian turun > 15% dibanding rata-rata 7 hari sebelumnya (per cabang)."""
    daily = o.groupby(["branch_id", "date"]).total_amount.sum().rename("revenue").reset_index().sort_values(["branch_id", "date"])
    daily["avg7_prev"] = daily.groupby("branch_id").revenue.transform(lambda s: s.shift(1).rolling(7).mean())
    daily["change_pct"] = (daily.revenue / daily.avg7_prev - 1) * 100
    daily["alert"] = daily.change_pct < -threshold * 100
    return daily
