"""
Saung Otentik - Dashboard Manajemen Restoran (Streamlit)

Menjalankan (Bab 6.7):
    pip install -r requirements.txt
    streamlit run app/main.py

Seluruh angka dihitung langsung dari data/clean/*.csv melalui src/metrics.py dan src/dashboard_data.py.
"""
import sys
from io import BytesIO
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import seaborn as sns
import streamlit as st
from matplotlib.patches import Patch
from matplotlib.ticker import FuncFormatter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import dashboard_data as D  # noqa: E402
import metrics as M  # noqa: E402

try:
    from wordcloud import WordCloud
    HAS_WORDCLOUD = True
except ImportError:  # dashboard tetap jalan; V-07 memakai bar frekuensi kata
    HAS_WORDCLOUD = False

# =============================================================================================
# KONFIGURASI & DESIGN TOKENS (Bab 5.3)
# =============================================================================================
st.set_page_config(page_title="Saung Otentik — Dashboard Manajemen Restoran", page_icon="🍛",
                   layout="wide", initial_sidebar_state="expanded")

C = dict(primary="#24483B", secondary="#3E6956", success="#3F7251", warning="#A66A32", danger="#A94D40",
         neutral="#7B837C", bg="#F7F2E8", surface="#FFFDF8", accent="#C8794F", gold="#D9AD62",
         grid="#EFE8DA", line="#E6DEC8", text="#1D2D27", muted="#5F6A65")
# Warna cabang mengikuti entitas (bukan peringkat); lolos uji buta warna (validator dataviz)
BRANCH_ORDER = ["Padang", "Bukittinggi", "Pesisir Selatan"]
BRANCH_COLOR = {"Padang": "#0F8A5F", "Bukittinggi": "#5566D6", "Pesisir Selatan": "#D9822B"}
SEQ_SCALE = [[0, "#F5F0E6"], [0.5, "#8FB89E"], [1, "#24483B"]]
BULAN = ["", "Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]

_VER = tuple(int(x) for x in st.__version__.split(".")[:2])
STRETCH = {"width": "stretch"} if _VER >= (1, 50) else {"use_container_width": True}

css = (ROOT / "assets" / "style.css").read_text(encoding="utf-8")
st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


# =============================================================================================
# HELPER
# =============================================================================================
def html(s):
    """Render HTML tanpa indentasi (indentasi 4 spasi akan dianggap blok kode oleh Markdown)."""
    st.markdown("\n".join(line.strip() for line in s.splitlines() if line.strip()), unsafe_allow_html=True)


def rp(x):
    return "Rp" + f"{x:,.0f}".replace(",", ".")


def num(x, n=0):
    return f"{x:,.{n}f}".replace(",", "#").replace(".", ",").replace("#", ".")


def pct(x, n=1):
    return num(x, n) + "%"


def jt(x, n=1):
    return "Rp" + num(x / 1e6, n) + " jt"


def big_rp(x):
    return "Rp" + num(x / 1e9, 2) + " M" if abs(x) >= 1e9 else jt(x)


def card_head(title, sub="", code=None):
    badge = f'<span class="vcode">{code}</span>' if code else ""
    html(f'<div class="card-title">{badge}{title}</div>' + (f'<div class="card-sub">{sub}</div>' if sub else ""))


def style_fig(fig, h=320, legend=True):
    fig.update_layout(
        height=h, margin=dict(l=6, r=10, t=34 if legend else 10, b=6),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, Segoe UI, sans-serif", size=12, color="#4A5852"),
        separators=",.", showlegend=legend, barcornerradius=4,
        hoverlabel=dict(bgcolor=C["primary"], font_color=C["surface"], font_family="Inter", bordercolor=C["primary"]),
        legend=dict(orientation="h", yanchor="bottom", y=1.01, x=0, title=dict(text=""), font=dict(size=12)),
    )
    ax = dict(gridcolor=C["grid"], zerolinecolor=C["line"], linecolor=C["line"], tickfont=dict(color="#5F6A65", size=11),
              title_font=dict(size=12, color="#4A5852"))
    fig.update_xaxes(**ax)
    fig.update_yaxes(**ax)
    return fig


def plot(fig, key=None):
    st.plotly_chart(fig, theme=None, config={"displaylogo": False, "modeBarButtonsToRemove": ["lasso2d", "select2d"]},
                    key=key, **STRETCH)


def table(df, height=None):
    kw = {"height": height} if height else {}
    st.dataframe(df, hide_index=True, **STRETCH, **kw)


def mpl_style(ax):
    ax.set_facecolor(C["surface"])
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(C["line"])
    ax.tick_params(colors="#5F6A65", labelsize=9, length=0)
    ax.yaxis.grid(True, color=C["grid"], linewidth=0.8)
    ax.set_axisbelow(True)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: num(v)))


def show_mpl(fig):
    fig.patch.set_facecolor(C["surface"])
    fig.tight_layout()
    st.pyplot(fig)
    plt.close(fig)


def kpi_cards(cards):
    body = "".join(
        f'<div class="kpi-card"><div class="kpi-icon">{c.get("icon", "◆")}</div><div class="kpi-label">{c["label"]}</div>'
        f'<div class="kpi-value">{c["value"]}</div><div class="kpi-sub">{c["sub"]}</div></div>' for c in cards)
    html(f'<div class="kpi-grid">{body}</div>')


def status_pill(ok, target_txt):
    return f'<span class="pill {"ok" if ok else "bad"}">{"✓ " if ok else "✕ "}{target_txt}</span>'


def download(df, name, label="Unduh CSV"):
    st.download_button(label, df.to_csv(index=False).encode("utf-8-sig"), file_name=name, mime="text/csv")


def ordered_branches(names):
    return [b for b in BRANCH_ORDER if b in set(names)]


# =============================================================================================
# DATA (di-cache agar perpindahan halaman cepat)
# =============================================================================================
@st.cache_data(show_spinner="Memuat data bersih…")
def load_data():
    return D.prepare(M.load(str(ROOT / "data" / "clean")))


P = load_data()
BR_NAMES = P["branches"].set_index("branch_id").branch_name.to_dict()
DATE_MIN = P["orders"].date.min().date()
DATE_MAX = P["orders"].date.max().date()
CATEGORIES = [D.ALL] + sorted(P["menu"].category.unique())
SERVICES = [D.ALL] + ["Dine-in", "Takeaway", "Delivery"]
DAYTYPES = [D.ALL, "Hari kerja", "Akhir pekan"]
DEFAULTS = {"f_date": (DATE_MIN, DATE_MAX), "f_day": D.ALL, "f_branch": list(BR_NAMES), "f_cat": D.ALL, "f_srv": D.ALL}
for _k, _v in DEFAULTS.items():
    st.session_state.setdefault(_k, _v)


def reset_filters():
    for k, v in DEFAULTS.items():
        st.session_state[k] = v


# =============================================================================================
# SIDEBAR NAVIGASI
# =============================================================================================
PAGES = {
    "Overview": ("DASHBOARD / OVERVIEW", "Ringkasan 8 KPI, perbandingan tiga cabang Sumatera Barat, peta sebaran, dan insight otomatis"),
    "Orders": ("DASHBOARD / ORDERS", "Volume pesanan, jam puncak, jenis layanan, dan ulasan pelanggan"),
    "Tables": ("DASHBOARD / TABLES", "Okupansi 90 meja (30 per cabang) per jam, per hari, dan per meja"),
    "Kitchen": ("DASHBOARD / KITCHEN", "Alur pesanan dapur, distribusi waktu persiapan, dan pesanan terlambat"),
    "Inventory": ("DASHBOARD / INVENTORY", "Stok 17 bahan baku per cabang terhadap batas minimum dan food waste"),
    "Sales / Reports": ("DASHBOARD / SALES / REPORTS", "Pendapatan harian, menu terlaris, AOV per layanan, dan ekspor laporan"),
    "Food Cost & Profit": ("DASHBOARD / FOOD COST & PROFIT", "Biaya bahan baku (HPP) dan margin 21 menu terhadap batas 25%"),
}
ICONS = {"Overview": "⌂", "Orders": "▤", "Tables": "▦", "Kitchen": "♨", "Inventory": "▣", "Sales / Reports": "▥",
         "Food Cost & Profit": "◎"}

with st.sidebar:
    html("""
    <div class="sb-brand">
    <svg width="38" height="38" viewBox="0 0 48 48" fill="none" aria-label="Logo Saung Otentik">
    <path d="M6 25L24 10L42 25" stroke="#FFFDF8" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/>
    <path d="M19 6L24 10L29 6" stroke="#D9AD62" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>
    <path d="M14 23V37M34 23V37" stroke="#C8794F" stroke-width="3.2" stroke-linecap="round"/>
    <path d="M10 26H18M30 26H38" stroke="#C8794F" stroke-width="2.5" stroke-linecap="round"/>
    <path d="M19 21C19 18.5 29 18.5 29 21H19Z" fill="#D9AD62"/>
    <circle cx="24" cy="23.5" r="2" fill="#C8794F"/>
    <path d="M9 38C18 34.5 30 34.5 39 38" stroke="#8FB89E" stroke-width="2.5" stroke-linecap="round"/>
    </svg>
    <h1>SAUNG OTENTIK</h1>
    <p>CITA RASA NUSANTARA</p>
    </div>
    <div class="sb-section">Menu Utama</div>
    """)
    page = st.radio("Navigasi modul", list(PAGES), format_func=lambda p: f"{ICONS[p]}  {p}",
                    label_visibility="collapsed", key="page")
    n_orders_all = len(P["orders"])
    html(f"""
    <div class="sb-foot">Cita Rasa Nusantara,<br>Kehangatan Keluarga<br>
    <span class="dot"></span>Dataset bersih • {num(n_orders_all)} pesanan<br>
    <span style="font-size:10.5px;color:#8FA89C">{DATE_MIN.day}–{DATE_MAX.day} {BULAN[DATE_MAX.month]} {DATE_MAX.year} • 3 cabang</span>
    </div>
    """)

# =============================================================================================
# HEADER + FILTER GLOBAL (Bab 5.6)
# =============================================================================================
crumb, subtitle = PAGES[page]
_d = st.session_state["f_date"]
_s, _e = (_d[0], _d[-1]) if isinstance(_d, (tuple, list)) and len(_d) else (DATE_MIN, DATE_MAX)
html(f"""
<div class="page-head">
<div><div class="crumb">{crumb}</div><div class="page-title">{page}</div><p class="page-sub">{subtitle}</p></div>
<div class="head-right">
<div class="period-pill"><span>Periode:</span> {_s.day} {BULAN[_s.month]} – {_e.day} {BULAN[_e.month]} {_e.year}
<span>({(_e - _s).days + 1} hari)</span></div>
<div class="avatar" title="Saung Otentik Management">SO</div>
</div></div>
""")

fc = st.columns([1.35, 1, 1.7, 1.1, 1.1, 0.75], vertical_alignment="bottom")
fc[0].date_input("Rentang tanggal", min_value=DATE_MIN, max_value=DATE_MAX, key="f_date", format="DD/MM/YYYY")
fc[1].selectbox("Jenis hari", DAYTYPES, key="f_day")
fc[2].multiselect("Cabang", list(BR_NAMES), format_func=BR_NAMES.get, key="f_branch", placeholder="Pilih cabang")
fc[3].selectbox("Kategori menu", CATEGORIES, key="f_cat")
fc[4].selectbox("Jenis layanan", SERVICES, key="f_srv")
fc[5].button("↺ Reset", on_click=reset_filters, help="Kembalikan semua filter ke tampilan awal", **STRETCH)

sel_date = st.session_state["f_date"]
if not isinstance(sel_date, (tuple, list)) or len(sel_date) < 2:
    st.info("Pilih tanggal akhir pada filter rentang tanggal untuk memperbarui dashboard.")
    st.stop()
if not st.session_state["f_branch"]:
    st.warning("Pilih minimal satu cabang.")
    st.stop()

F = D.apply_filters(P, sel_date[0], sel_date[1], st.session_state["f_branch"], st.session_state["f_cat"],
                    st.session_state["f_srv"], st.session_state["f_day"])
if F["o"].empty:
    st.warning("Tidak ada pesanan untuk kombinasi filter ini. Coba perluas rentang tanggal atau ubah filter.")
    st.stop()
K = D.compute_kpis(F)
O = F["o"]
SEL_BRANCHES = ordered_branches(O.branch_name.unique())

notes = []
if F["category"] != D.ALL:
    notes.append(f"Kategori <b>{F['category']}</b>: pendapatan & HPP hanya dari item kategori ini; pesanan = pesanan yang memuat kategori ini.")
if F["service"] != D.ALL or F["category"] != D.ALL:
    notes.append("Okupansi meja dan inventaris tidak dipengaruhi filter kategori/layanan.")
if notes:
    html(f'<div class="card-sub" style="margin-top:-2px">ⓘ {" ".join(notes)}</div>')


# =============================================================================================
# KOMPONEN BERSAMA
# =============================================================================================
def insight_panel(items, title="Insight Otomatis (5 Aturan Bisnis)"):
    n_alert = sum(not i["ok"] for i in items)
    cls = {"critical": "bad", "warning": "warn", "ok": "ok"}
    rows = "".join(
        f'<div class="insight-row"><div class="txt"><span class="mark">✦</span>{i["text"]}'
        + (f'<span class="act">Tindakan: {i["action"]}</span>' if i["action"] else "")
        + f'</div><span class="pill {cls[i["level"]]}">{"⚠ " if not i["ok"] else "✓ "}{i["rule"]}</span></div>'
        for i in items)
    html(f"""<div class="insight-panel"><div class="insight-head"><h3>✦ {title}</h3>
    <span class="pill {'bad' if n_alert else 'ok'}">{n_alert} peringatan aktif dari {len(items)} aturan</span></div>{rows}</div>""")


def revenue_trend_chart(mode, h=320, key=None):
    """V-01 Line chart pendapatan per cabang + penanda Revenue Decline Alert."""
    dr = D.daily_revenue(F)
    fig = go.Figure()
    if mode == "Harian":
        alerts = D.revenue_alerts(F)
        alerts = alerts[alerts.alert].assign(branch_name=lambda x: x.branch_id.map(BR_NAMES))
        for b in SEL_BRANCHES:
            s = dr[dr.branch_name == b].sort_values("date")
            fig.add_trace(go.Scatter(x=s.date, y=s.revenue / 1e6, name=b, mode="lines+markers",
                                     line=dict(color=BRANCH_COLOR[b], width=2), marker=dict(size=6),
                                     hovertemplate=f"<b>{b}</b><br>%{{x|%d %b %Y}}<br>Rp%{{y:,.2f}} jt<extra></extra>"))
        if len(alerts):
            fig.add_trace(go.Scatter(x=alerts.date, y=alerts.revenue / 1e6, mode="markers", name="Turun >15% (alert)",
                                     marker=dict(symbol="x-thin-open", size=14, line=dict(width=2.5, color=C["danger"])),
                                     customdata=np.c_[alerts.branch_name, alerts.change_pct],
                                     hovertemplate="<b>Revenue Decline Alert</b><br>%{customdata[0]} • %{x|%d %b}<br>"
                                                   "Rp%{y:,.2f} jt (%{customdata[1]:,.1f}% vs rata-rata 7 hari)<extra></extra>"))
        fig.update_xaxes(tickformat="%d %b", showgrid=False)
    else:
        dr["dow"] = dr.date.dt.dayofweek
        g = dr.groupby(["branch_name", "dow"]).revenue.mean().reset_index()
        for b in SEL_BRANCHES:
            s = g[g.branch_name == b].sort_values("dow")
            fig.add_trace(go.Scatter(x=[D.DAY_NAMES[i] for i in s.dow], y=s.revenue / 1e6, name=b, mode="lines+markers",
                                     line=dict(color=BRANCH_COLOR[b], width=2), marker=dict(size=8),
                                     hovertemplate=f"<b>{b}</b><br>%{{x}}<br>Rata-rata Rp%{{y:,.2f}} jt/hari<extra></extra>"))
        fig.update_xaxes(showgrid=False)
    fig.update_yaxes(title_text="Pendapatan (juta Rp)", rangemode="tozero")
    plot(style_fig(fig, h), key=key)


def geo_map(h=430):
    """V-09 Peta titik: lokasi cabang (ukuran = jumlah transaksi) dan asal pelanggan per wilayah."""
    br = P["branches"].copy()
    cnt = O.groupby("branch_id").agg(orders=("order_id", "count"), revenue=("revenue", "sum"))
    br = br.merge(cnt, left_on="branch_id", right_index=True, how="inner")
    ar = O.groupby("customer_area").size().rename("orders").reset_index()
    ar = ar.merge(P["areas"], left_on="customer_area", right_on="area_name", how="inner")
    ar["branch_name"] = ar.branch_id.map(BR_NAMES)

    use_new = hasattr(go, "Scattermap")
    Trace = go.Scattermap if use_new else go.Scattermapbox
    fig = go.Figure()
    for b in SEL_BRANCHES:
        s = ar[ar.branch_name == b]
        fig.add_trace(Trace(lat=s.latitude, lon=s.longitude, mode="markers", name=f"Asal pelanggan • {b}",
                            marker=dict(size=7 + 14 * np.sqrt(s.orders / max(ar.orders.max(), 1)), color=BRANCH_COLOR[b], opacity=0.75),
                            customdata=np.c_[s.customer_area, s.orders],
                            hovertemplate="<b>%{customdata[0]}</b><br>%{customdata[1]:,.0f} pesanan<extra></extra>"))
    share = br.orders / br.orders.sum() * 100
    fig.add_trace(Trace(lat=br.latitude, lon=br.longitude, mode="markers+text", name="Lokasi cabang",
                        marker=dict(size=16 + 18 * np.sqrt(br.orders / br.orders.max()), color=C["primary"], opacity=0.92),
                        text=br.branch_name, textposition="middle right",
                        textfont=dict(size=13, color=C["primary"]),
                        customdata=np.c_[br.branch_name, br.orders, share, br.revenue / 1e6],
                        hovertemplate="<b>Cabang %{customdata[0]}</b><br>%{customdata[1]:,.0f} transaksi (%{customdata[2]:,.1f}%)"
                                      "<br>Rp%{customdata[3]:,.1f} jt<extra></extra>"))
    lat_c, lon_c = br.latitude.mean(), br.longitude.mean()
    zoom = 7.6 if len(br) > 1 else 9.6
    mp = dict(style="carto-positron", center=dict(lat=lat_c, lon=lon_c), zoom=zoom)
    fig.update_layout(**({"map": mp} if use_new else {"mapbox": mp}))
    style_fig(fig, h)
    fig.update_layout(margin=dict(l=0, r=0, t=34, b=0))
    plot(fig, key="geo_map")


# =============================================================================================
# HALAMAN 1: OVERVIEW
# =============================================================================================
def page_overview():
    k = K
    kpi_cards([
        dict(label="Total Pendapatan", icon="↗", value=big_rp(k["revenue"]),
             sub=f'{jt(k["revenue_day"], 2)}/hari/cabang &nbsp;{status_pill(D.kpi_status("revenue_day", k["revenue_day"]), "Target Rp13,75 jt")}'),
        dict(label="Total Pesanan", icon="▤", value=num(k["orders"]),
             sub=f'{num(k["orders_day"], 1)}/hari/cabang &nbsp;{status_pill(D.kpi_status("orders_day", k["orders_day"]), "Target 200")}'),
        dict(label="Rata-rata Pesanan (AOV)", icon="◉", value=rp(k["aov"]),
             sub=f'{status_pill(D.kpi_status("aov", k["aov"]), "Target ≥ Rp68.750")}'),
        dict(label="Laba Kotor (setelah HPP)", icon="✦", value=big_rp(k["profit"]),
             sub=f'Margin {pct(k["margin"])} &nbsp;{status_pill(D.kpi_status("margin", k["margin"]), "Target ≥30%")}'),
    ])
    minis = [("Avg. Preparation Time", f'{num(k["prep"], 1)} menit', "prep", "≤18 mnt"),
             ("Delayed Orders (>30 mnt)", pct(k["delayed"]), "delayed", "<10%"),
             ("Occupancy Rate (dine-in)", pct(k["occupancy"]), "occupancy", "≥75%"),
             ("Food Waste Cost", pct(k["waste"]), "waste", "≤5%")]
    html('<div class="kpi-mini">' + "".join(
        f'<div class="mini"><div><div class="l">{lbl}</div><div class="v">{val}</div></div>'
        f'{status_pill(D.kpi_status(key, k[key]), "Target " + tgt)}</div>' for lbl, val, key, tgt in minis) + "</div>")

    c1, c2 = st.columns([7, 5])
    with c1, st.container(border=True):
        card_head("Tren Pendapatan", "Pendapatan harian per cabang; tanda ✕ = hari dengan penurunan >15% dibanding rata-rata 7 hari sebelumnya", "V-01")
        mode = st.radio("Mode tren", ["Harian", "Pola hari"], horizontal=True, key="ov_trend", label_visibility="collapsed")
        revenue_trend_chart(mode, 300, key="ov_trend_chart")
    with c2, st.container(border=True):
        card_head("Perbandingan Kinerja Cabang", "Total pendapatan bersih dan porsi kontribusi tiap cabang", "PB-13")
        bs = D.branch_summary(F).sort_values("revenue")
        fig = go.Figure(go.Bar(
            x=bs.revenue / 1e6, y=bs.branch_name, orientation="h", marker_color=[BRANCH_COLOR[b] for b in bs.branch_name],
            text=[f"{jt(r)} • {pct(s)}" for r, s in zip(bs.revenue, bs.share)], textposition="outside", cliponaxis=False,
            customdata=np.c_[bs.orders, bs.aov],
            hovertemplate="<b>%{y}</b><br>Rp%{x:,.1f} jt<br>%{customdata[0]:,.0f} transaksi • AOV Rp%{customdata[1]:,.0f}<extra></extra>"))
        fig.update_xaxes(title_text="Pendapatan (juta Rp)", range=[0, bs.revenue.max() / 1e6 * 1.45])
        plot(style_fig(fig, 300 + 24, legend=False), key="ov_branch")

    with st.container(border=True):
        card_head("Peta Lokasi Cabang & Sebaran Asal Pelanggan (Sumatera Barat)",
                  "Ukuran titik cabang = jumlah transaksi; titik berwarna = 18 wilayah asal pelanggan sesuai cabangnya. "
                  "Pesanan tanpa wilayah tercatat tidak dipetakan.", "V-09")
        m1, m2 = st.columns([7, 5])
        with m1:
            geo_map()
        with m2:
            bs = D.branch_summary(F)
            cards = ""
            for r in bs.itertuples():
                lat, lon = P["branches"].set_index("branch_id").loc[r.branch_id, ["latitude", "longitude"]]
                cards += f"""<div class="branch-card"><div class="top">
                <span class="name"><span class="sw" style="background:{BRANCH_COLOR[r.branch_name]}"></span>Saung Otentik {r.branch_name} ({r.branch_id})</span>
                <span class="pill info">{pct(r.share)} pendapatan</span></div>
                <div class="meta">{num(r.orders)} transaksi • {jt(r.revenue)} • AOV {rp(r.aov)}<br>
                Prep {num(r.prep, 1)} mnt • Terlambat {pct(r.delayed)} • Okupansi {pct(r.occupancy)} • Waste {pct(r.waste)}<br>
                <span style="color:#7B837C">Koordinat {num(lat, 3)}, {num(lon, 3)} • 30 meja</span></div></div>"""
            html(cards)

    insight_panel(D.automated_insights(F, P["menu"], K))


# =============================================================================================
# HALAMAN 2: ORDERS
# =============================================================================================
WC_STOP = set("""dan yang untuk sudah tapi tetapi saat padahal tidak terlalu lebih dari agak cukup seperti pasti lagi
masih sekali saja di ke ini itu nya dengan juga sangat untuk bersama the""".split())


@st.cache_data(show_spinner=False)
def wordcloud_png(text, color):
    wc = WordCloud(width=900, height=360, background_color=C["surface"], stopwords=WC_STOP, collocations=True,
                   prefer_horizontal=0.95, max_words=40, color_func=lambda *a, **k: color, random_state=7,
                   font_step=2, margin=6).generate(text)
    buf = BytesIO()
    wc.to_image().save(buf, format="PNG")
    return buf.getvalue()


def word_freq_bar(texts, color, key):
    words = pd.Series(" ".join(texts).lower().replace(",", " ").split())
    freq = words[~words.isin(WC_STOP)].value_counts().head(12).sort_values()
    fig = go.Figure(go.Bar(x=freq.values, y=freq.index, orientation="h", marker_color=color,
                           hovertemplate="<b>%{y}</b>: %{x:,.0f} kali<extra></extra>"))
    plot(style_fig(fig, 300, legend=False), key=key)


def page_orders():
    fb = F["fb"]
    di = O[O.service_type == "Dine-in"]
    kpi_cards([
        dict(label="Total Pesanan", icon="▤", value=num(len(O)), sub=f'{num(K["orders_day"], 1)} pesanan/hari/cabang'),
        dict(label="Rata-rata Pesanan (AOV)", icon="◉", value=rp(K["aov"]), sub=f'Median {rp(O.revenue.median())}'),
        dict(label="Ukuran Rombongan Dine-in", icon="☺", value=f'{num(di.party_size.mean(), 2) if len(di) else "–"} org',
             sub=f'{num(len(di))} pesanan dine-in ({pct(len(di) / len(O) * 100)})'),
        dict(label="Rating Pelanggan", icon="★", value=f'{num(fb.rating.mean(), 2)} / 5' if len(fb) else "–",
             sub=f'{num(len(fb))} ulasan • {pct((fb.rating >= 4).mean() * 100) if len(fb) else "–"} bintang 4–5'),
    ])

    c1, c2 = st.columns([7, 5])
    with c1, st.container(border=True):
        card_head("Distribusi Jam Puncak Pesanan (10.00–21.59 WIB)", "Jumlah pesanan per jam; empat jam tersibuk disorot", "V-04")
        cnt = O.groupby("hour").size().reindex(range(D.OPEN_HOUR, D.CLOSE_HOUR), fill_value=0)
        top4 = set(cnt.nlargest(4).index)
        fig, ax = plt.subplots(figsize=(8, 3.6), dpi=150)
        bars = ax.bar([f"{h:02d}.00" for h in cnt.index], cnt.values,
                      color=[C["accent"] if h in top4 else C["secondary"] for h in cnt.index], width=0.68)
        for b, h in zip(bars, cnt.index):
            if h in top4:
                ax.text(b.get_x() + b.get_width() / 2, b.get_height(), num(b.get_height()), ha="center", va="bottom",
                        fontsize=8.5, color=C["text"], fontweight="bold")
        mpl_style(ax)
        ax.set_ylabel("Jumlah pesanan", fontsize=9, color="#4A5852")
        ax.legend(handles=[Patch(color=C["accent"], label="4 jam tersibuk"), Patch(color=C["secondary"], label="Jam lainnya")],
                  frameon=False, fontsize=8.5, loc="upper left")
        show_mpl(fig)
    with c2, st.container(border=True):
        card_head("Pesanan Berdasarkan Jenis Layanan", "Jumlah dan proporsi pesanan per model layanan")
        sv = O.service_type.value_counts().reindex(["Dine-in", "Delivery", "Takeaway"]).dropna()
        fig = go.Figure(go.Bar(x=sv.index, y=sv.values, marker_color=C["primary"],
                               text=[f"{num(v)}<br>({pct(v / sv.sum() * 100)})" for v in sv.values], textposition="outside",
                               cliponaxis=False, hovertemplate="<b>%{x}</b>: %{y:,.0f} pesanan<extra></extra>"))
        fig.update_yaxes(title_text="Jumlah pesanan", range=[0, sv.max() * 1.25])
        plot(style_fig(fig, 330, legend=False), key="ord_service")

    with st.container(border=True):
        card_head("Rata-rata Pesanan per Hari dalam Seminggu", "Pola mingguan per cabang (rata-rata jumlah pesanan pada hari tersebut)", "PB-03")
        g = O.groupby(["branch_name", "date"]).size().rename("n").reset_index()
        g["dow"] = g.date.dt.dayofweek
        g = g.groupby(["branch_name", "dow"]).n.mean().reset_index()
        fig = go.Figure()
        for b in SEL_BRANCHES:
            s = g[g.branch_name == b].sort_values("dow")
            fig.add_trace(go.Bar(x=[D.DAY_NAMES[i] for i in s.dow], y=s.n, name=b, marker_color=BRANCH_COLOR[b],
                                 marker_line=dict(color=C["surface"], width=2),
                                 hovertemplate=f"<b>{b}</b><br>%{{x}}: %{{y:,.1f}} pesanan/hari<extra></extra>"))
        fig.update_layout(barmode="group", bargap=0.25)
        fig.update_yaxes(title_text="Pesanan per hari")
        plot(style_fig(fig, 300), key="ord_dow")

    with st.container(border=True):
        card_head(f"Word Cloud & Sentimen Ulasan Pelanggan ({num(len(fb))} ulasan)",
                  "Kata yang paling sering muncul pada ulasan positif (bintang 4–5) dan negatif (bintang 1–2)", "V-07")
        if fb.empty:
            st.info("Tidak ada ulasan pada filter ini.")
        else:
            w1, w2 = st.columns(2)
            txt = fb[fb.review_text != ""]
            pos = txt[txt.rating >= 4].review_text
            neg = txt[txt.rating <= 2].review_text
            for col, texts, color, label in ((w1, pos, C["primary"], "Ulasan positif"), (w2, neg, C["danger"], "Ulasan negatif")):
                with col:
                    html(f'<div class="card-sub"><b>{label}</b> • {num(len(texts))} ulasan</div>')
                    if len(texts) == 0:
                        st.caption("Tidak ada ulasan pada kelompok ini.")
                    elif HAS_WORDCLOUD:
                        st.image(wordcloud_png(" ".join(texts).lower(), color), **STRETCH)
                    else:
                        word_freq_bar(texts, color, key=f"wf_{label}")
            r1, r2 = st.columns(2)
            with r1:
                rc = fb.rating.value_counts().reindex([1, 2, 3, 4, 5], fill_value=0)
                fig = go.Figure(go.Bar(x=[f"★ {i}" for i in rc.index], y=rc.values, marker_color=C["primary"],
                                       text=[pct(v / rc.sum() * 100) for v in rc.values], textposition="outside", cliponaxis=False,
                                       hovertemplate="%{x}: %{y:,.0f} ulasan<extra></extra>"))
                fig.update_yaxes(title_text="Jumlah ulasan", range=[0, rc.max() * 1.2])
                html('<div class="card-sub"><b>Distribusi rating</b></div>')
                plot(style_fig(fig, 250, legend=False), key="ord_rating")
            with r2:
                rt = fb.groupby("is_delayed").rating.agg(["mean", "count"]).reindex([False, True])
                lbl = ["Tepat waktu (≤30 mnt)", "Terlambat (>30 mnt)"]
                fig = go.Figure(go.Bar(x=rt["mean"], y=lbl, orientation="h", marker_color=[C["success"], C["danger"]],
                                       text=[f"★ {num(v, 2)} ({num(n)} ulasan)" for v, n in zip(rt["mean"].fillna(0), rt["count"].fillna(0))],
                                       textposition="outside", cliponaxis=False,
                                       hovertemplate="%{y}: ★ %{x:,.2f}<extra></extra>"))
                fig.update_xaxes(range=[0, 5.9], title_text="Rata-rata rating")
                html('<div class="card-sub"><b>Rating menurut ketepatan waktu pesanan</b></div>')
                plot(style_fig(fig, 250, legend=False), key="ord_rating_delay")

    with st.container(border=True):
        h1, h2 = st.columns([3, 1], vertical_alignment="bottom")
        with h1:
            card_head("Daftar Pesanan", "Pesanan terbaru pada periode dan filter terpilih (maks. 300 baris ditampilkan)")
        with h2:
            stt = st.selectbox("Status waktu persiapan", ["Semua", "Tepat waktu", "Terlambat"], key="ord_status")
        t = O.sort_values("order_datetime", ascending=False)
        if stt == "Tepat waktu":
            t = t[~t.is_delayed]
        elif stt == "Terlambat":
            t = t[t.is_delayed]
        out = pd.DataFrame({
            "ID Pesanan": t.order_id, "Waktu": t.order_datetime.dt.strftime("%d/%m/%Y %H:%M"), "Cabang": t.branch_name,
            "Layanan": t.service_type, "Orang": t.party_size, "Station utama": t.main_station,
            "Prep (mnt)": t.prep_time_min.round(1), "Status": np.where(t.is_delayed, "Terlambat", "Tepat waktu"),
            "Pembayaran": t.payment_method, "Total (Rp)": t.revenue.astype(int)})
        table(out.head(300), height=380)
        download(out, "daftar_pesanan_saung_otentik.csv", f"Unduh {num(len(out))} pesanan (CSV)")


# =============================================================================================
# HALAMAN 3: TABLES
# =============================================================================================
def page_tables():
    src = F["occ_src"]
    di = src[src.service_type == "Dine-in"]
    n_days = max(src.date.nunique(), 1)
    n_tables = 30 * len(SEL_BRANCHES)
    kpi_cards([
        dict(label="Total Meja", icon="▦", value=num(n_tables), sub=f"30 meja per cabang • {len(SEL_BRANCHES)} cabang"),
        dict(label="Occupancy Rate", icon="◔", value=pct(K["occupancy"]),
             sub=status_pill(D.kpi_status("occupancy", K["occupancy"]), "Target ≥75%")),
        dict(label="Durasi Makan Dine-in", icon="⏱", value=f'{num(di.dining_duration_min.mean(), 1)} mnt',
             sub=f'Median {num(di.dining_duration_min.median(), 0)} mnt'),
        dict(label="Perputaran Meja", icon="↻", value=f'{num(len(di) / n_tables / n_days, 2)}×',
             sub="Pesanan dine-in per meja per hari"),
    ])

    with st.container(border=True):
        card_head("Okupansi Meja per Jam Operasional", "Persentase menit-meja terpakai pada tiap jam (dine-in), rata-rata periode terpilih", "PB-16")
        ho = D.hourly_occupancy(src)
        ho = ho[ho.branch_name.isin(SEL_BRANCHES)]
        pv = ho.pivot(index="branch_name", columns="hour", values="occupancy_pct").reindex(SEL_BRANCHES)
        fig = go.Figure(go.Heatmap(z=pv.values, x=[f"{h:02d}.00" for h in pv.columns], y=pv.index, colorscale=SEQ_SCALE,
                                   zmin=0, zmax=100, xgap=2, ygap=2, text=np.vectorize(lambda v: num(v, 0))(pv.values),
                                   texttemplate="%{text}%", textfont=dict(size=11),
                                   colorbar=dict(title="%", thickness=10, ticksuffix="%"),
                                   hovertemplate="<b>%{y}</b> • %{x}<br>Okupansi %{z:,.1f}%<extra></extra>"))
        plot(style_fig(fig, 90 + 58 * len(SEL_BRANCHES), legend=False), key="tbl_heat")

    with st.container(border=True):
        h1, h2 = st.columns([3, 1], vertical_alignment="bottom")
        with h1:
            card_head("Denah Pemakaian Meja", "Persentase waktu operasional (12 jam/hari) setiap meja terpakai pelanggan dine-in")
        with h2:
            bid = st.selectbox("Cabang", [b for b in BR_NAMES if BR_NAMES[b] in SEL_BRANCHES], format_func=BR_NAMES.get, key="tbl_branch")
        tu = D.table_utilization(src, P["tables"], bid)
        html("""<div class="legend-row"><span><span class="sq" style="background:#24483B"></span>≥ 75% (sesuai target)</span>
        <span><span class="sq" style="background:#CFE1D5"></span>60–74%</span><span><span class="sq" style="background:#F5F0E6"></span>&lt; 60%</span></div>""")
        cells = ""
        for r in tu.itertuples():
            cls = "t-high" if r.util_pct >= 75 else ("t-mid" if r.util_pct >= 60 else "t-low")
            cells += (f'<div class="tcard {cls}" title="{r.table_id}: {num(r.orders)} pesanan, rata-rata {num(r.party, 1)} orang">'
                      f'<div class="n">Meja {int(r.table_id[-2:])}</div><div class="u">{pct(r.util_pct, 0)}</div>'
                      f'<div class="m">{r.zone} • {r.capacity} org • {num(r.turnover, 1)}×/hari</div></div>')
        html(f'<div class="table-grid">{cells}</div>')

    c1, c2 = st.columns(2)
    dd = di.copy()
    with c1, st.container(border=True):
        card_head("Okupansi per Hari dalam Seminggu", "Rata-rata okupansi harian per cabang")
        oc = D.occupancy_daily(src)
        oc["dow"] = oc.date.dt.dayofweek
        oc["branch_name"] = oc.branch_id.map(BR_NAMES)
        g = oc.groupby(["branch_name", "dow"]).occupancy_pct.mean().reset_index()
        fig = go.Figure()
        for b in SEL_BRANCHES:
            s = g[g.branch_name == b].sort_values("dow")
            fig.add_trace(go.Bar(x=[D.DAY_NAMES[i][:3] for i in s.dow], y=s.occupancy_pct, name=b, marker_color=BRANCH_COLOR[b],
                                 marker_line=dict(color=C["surface"], width=2),
                                 hovertemplate=f"<b>{b}</b><br>%{{x}}: %{{y:,.1f}}%<extra></extra>"))
        fig.add_hline(y=75, line=dict(color=C["warning"], dash="dash", width=1.5), annotation_text="Target 75%",
                      annotation_position="top left", annotation_font=dict(size=11, color=C["warning"]))
        fig.update_layout(barmode="group", bargap=0.22)
        fig.update_yaxes(title_text="Okupansi (%)", range=[0, 100], ticksuffix="%")
        plot(style_fig(fig, 300), key="tbl_dow")
    with c2, st.container(border=True):
        card_head("Durasi Penggunaan Meja per Hari", "Rata-rata durasi makan dine-in (menit)")
        g = dd.groupby(["branch_name", "dow"]).dining_duration_min.mean().reset_index()
        fig = go.Figure()
        for b in SEL_BRANCHES:
            s = g[g.branch_name == b].sort_values("dow")
            fig.add_trace(go.Scatter(x=[D.DAY_NAMES[i][:3] for i in s.dow], y=s.dining_duration_min, name=b, mode="lines+markers",
                                     line=dict(color=BRANCH_COLOR[b], width=2), marker=dict(size=8),
                                     hovertemplate=f"<b>{b}</b><br>%{{x}}: %{{y:,.1f}} menit<extra></extra>"))
        fig.update_yaxes(title_text="Durasi (menit)")
        plot(style_fig(fig, 300), key="tbl_dur")


# =============================================================================================
# HALAMAN 4: KITCHEN
# =============================================================================================
def page_kitchen():
    kpi_cards([
        dict(label="Rata-rata Waktu Persiapan", icon="⏱", value=f'{num(K["prep"], 1)} mnt',
             sub=status_pill(D.kpi_status("prep", K["prep"]), "Target ≤18 mnt")),
        dict(label="Median Waktu Persiapan", icon="◐", value=f'{num(K["prep_median"], 1)} mnt',
             sub="Rata-rata > median: distribusi miring ke kanan"),
        dict(label="Persentil 90", icon="▲", value=f'{num(K["prep_p90"], 1)} mnt', sub="10% pesanan paling lambat di atas nilai ini"),
        dict(label="Pesanan Terlambat (>30 mnt)", icon="⚠", value=pct(K["delayed"]),
             sub=f'{num(O.is_delayed.sum())} pesanan &nbsp;{status_pill(D.kpi_status("delayed", K["delayed"]), "Batas <10%")}'),
    ])

    with st.container(border=True):
        card_head("Alur Pesanan Dapur", "Pesanan mengalir dari jenis layanan → station utama (station paling lama dalam pesanan) → "
                                        "status waktu persiapan. Lebar aliran = jumlah pesanan.", "V-08")
        services = [s for s in ["Dine-in", "Takeaway", "Delivery"] if s in set(O.service_type)]
        stations = [s for s in ["Bakar", "Masak", "Goreng", "Dessert", "Minuman", "Pelengkap"] if s in set(O.main_station)]
        status = ["Tepat waktu (≤30 mnt)", "Terlambat (>30 mnt)"]
        labels = services + [f"Station {s}" for s in stations] + status
        idx = {l: i for i, l in enumerate(labels)}
        o = O.assign(st_lbl="Station " + O.main_station, status=np.where(O.is_delayed, status[1], status[0]))
        l1 = o.groupby(["service_type", "st_lbl"]).size().reset_index(name="n")
        l2 = o.groupby(["st_lbl", "status"]).size().reset_index(name="n")
        src = [idx[a] for a in l1.service_type] + [idx[a] for a in l2.st_lbl]
        tgt = [idx[a] for a in l1.st_lbl] + [idx[a] for a in l2.status]
        val = list(l1.n) + list(l2.n)
        lcol = ["rgba(62,105,86,0.22)"] * len(l1) + ["rgba(169,77,64,0.45)" if s == status[1] else "rgba(63,114,81,0.30)" for s in l2.status]
        ncol = [C["secondary"]] * len(services) + [C["primary"]] * len(stations) + [C["success"], C["danger"]]
        fig = go.Figure(go.Sankey(
            arrangement="snap", valueformat=",.0f", valuesuffix=" pesanan",
            node=dict(label=labels, color=ncol, pad=18, thickness=16, line=dict(color=C["surface"], width=1)),
            link=dict(source=src, target=tgt, value=val, color=lcol)))
        plot(style_fig(fig, 360, legend=False), key="kit_sankey")
        stg = o.groupby("main_station").agg(n=("order_id", "count"), prep=("prep_time_min", "mean"),
                                            p90=("prep_time_min", lambda s: s.quantile(.9)), late=("is_delayed", "mean"))
        stg = stg.reindex(stations)
        table(pd.DataFrame({"Station utama": stg.index, "Pesanan": stg.n.map(num), "Rata-rata prep": stg.prep.map(lambda v: f"{num(v, 1)} mnt"),
                            "Persentil 90": stg.p90.map(lambda v: f"{num(v, 1)} mnt"), "% terlambat": (stg.late * 100).map(pct)}))

    c1, c2 = st.columns(2)
    with c1, st.container(border=True):
        card_head("Distribusi Waktu Persiapan", "Histogram + KDE; garis hijau = target 18 menit, garis merah = batas terlambat 30 menit", "V-03")
        fig, ax = plt.subplots(figsize=(7, 4), dpi=150)
        sns.histplot(O.prep_time_min, bins=45, kde=True, color=C["secondary"], edgecolor=C["surface"], linewidth=0.6,
                     ax=ax, line_kws=dict(linewidth=2, color=C["primary"]))
        if ax.lines:
            ax.lines[0].set_color(C["primary"])
        ax.axvline(D.TARGETS["prep"], color=C["success"], linestyle="--", linewidth=1.6)
        ax.axvline(M.LATE_LIMIT, color=C["danger"], linestyle="--", linewidth=1.6)
        ymax = ax.get_ylim()[1]
        ax.text(D.TARGETS["prep"] - 0.6, ymax * 0.95, "Target 18", ha="right", fontsize=8.5, color=C["success"], fontweight="bold")
        ax.text(M.LATE_LIMIT + 0.6, ymax * 0.95, f"Batas 30 • {pct(K['delayed'])} terlambat", ha="left", fontsize=8.5,
                color=C["danger"], fontweight="bold")
        mpl_style(ax)
        ax.set_xlabel("Waktu persiapan (menit)", fontsize=9, color="#4A5852")
        ax.set_ylabel("Jumlah pesanan", fontsize=9, color="#4A5852")
        show_mpl(fig)
    with c2, st.container(border=True):
        card_head("Sebaran Waktu Persiapan per Cabang", "Box plot: garis tengah = median, kotak = 50% pesanan di tengah")
        fig = go.Figure()
        for b in SEL_BRANCHES:
            s = O[O.branch_name == b].prep_time_min
            fig.add_trace(go.Box(y=s, name=b, marker_color=BRANCH_COLOR[b], boxpoints=False, line=dict(width=1.6),
                                 hovertemplate=f"<b>{b}</b><br>%{{y:,.1f}} menit<extra></extra>"))
        fig.add_hline(y=M.LATE_LIMIT, line=dict(color=C["danger"], dash="dash", width=1.4), annotation_text="Batas 30 mnt",
                      annotation_position="top right", annotation_font=dict(size=11, color=C["danger"]))
        fig.update_yaxes(title_text="Waktu persiapan (menit)")
        plot(style_fig(fig, 360, legend=False), key="kit_box")

    with st.container(border=True):
        card_head("Persentase Pesanan Terlambat per Jam", "Keterlambatan naik pada jam makan siang dan malam", "PB-05")
        g = O.groupby(["branch_name", "hour"]).is_delayed.mean().mul(100).reset_index()
        fig = go.Figure()
        for b in SEL_BRANCHES:
            s = g[g.branch_name == b]
            fig.add_trace(go.Scatter(x=[f"{h:02d}.00" for h in s.hour], y=s.is_delayed, name=b, mode="lines+markers",
                                     line=dict(color=BRANCH_COLOR[b], width=2), marker=dict(size=7),
                                     hovertemplate=f"<b>{b}</b><br>%{{x}}: %{{y:,.1f}}% terlambat<extra></extra>"))
        fig.add_hline(y=D.RULES["delayed"], line=dict(color=C["warning"], dash="dash", width=1.4), annotation_text="Batas 10%",
                      annotation_position="top left", annotation_font=dict(size=11, color=C["warning"]))
        fig.update_yaxes(title_text="% pesanan terlambat", ticksuffix="%", rangemode="tozero")
        plot(style_fig(fig, 300), key="kit_hour")


# =============================================================================================
# HALAMAN 5: INVENTORY
# =============================================================================================
STOCK_PILL = {"Aman": "ok", "Menipis": "warn", "Kritis": "bad"}
STOCK_COLOR = {"Aman": C["success"], "Menipis": C["warning"], "Kritis": C["danger"]}


def page_inventory():
    inv = F["inv"]
    ls = D.latest_stock(inv)
    if ls.empty:
        st.warning("Tidak ada catatan stok pada filter ini.")
        return
    tgl = ls.log_date.max()
    below = (ls.stock_end < ls.min_stock).sum()
    kpi_cards([
        dict(label="Bahan Baku Dipantau", icon="▣", value=f'{ls.item_name.nunique()} jenis',
             sub=f'{num(len(ls))} item-cabang • posisi {tgl.day} {BULAN[tgl.month]} {tgl.year}'),
        dict(label="Di Bawah Batas Minimum", icon="⚠", value=num(below),
             sub=f'<span class="pill {"bad" if below else "ok"}">{"⚠ Critical Stock Alert" if below else "✓ Semua aman"}</span>'),
        dict(label="Food Waste Rate", icon="🗑", value=pct(K["waste"]),
             sub=f'{rp(inv.cost_waste.sum())} terbuang &nbsp;{status_pill(D.kpi_status("waste", K["waste"]), "Target ≤5%")}'),
        dict(label="Nilai Stok Akhir", icon="◈", value=big_rp(ls.stock_value.sum()), sub="Σ stok akhir × harga satuan"),
    ])

    c1, c2 = st.columns([6, 5])
    with c1, st.container(border=True):
        card_head("Bahan dengan Stok Terendah", f"Stok akhir sebagai % dari batas minimum (posisi {tgl.day} {BULAN[tgl.month]}); garis = 100% batas minimum", "V-05")
        low = ls.sort_values("ratio").head(10).iloc[::-1]
        lbl = low.item_name + " • " + low.branch_name
        fig = go.Figure(go.Bar(
            x=low.ratio * 100, y=lbl, orientation="h", marker_color=[STOCK_COLOR[s] for s in low.status],
            text=[f"{num(a, 1)}/{num(b)} {u} • {s}" for a, b, u, s in zip(low.stock_end, low.min_stock, low.unit, low.status)],
            textposition="outside", cliponaxis=False,
            hovertemplate="<b>%{y}</b><br>%{x:,.0f}% dari batas minimum<extra></extra>"))
        fig.add_vline(x=100, line=dict(color=C["primary"], dash="dash", width=1.4))
        fig.update_xaxes(title_text="% terhadap batas minimum", ticksuffix="%", range=[0, max(low.ratio.max() * 100, 100) * 1.6])
        plot(style_fig(fig, 380, legend=False), key="inv_low")
    with c2, st.container(border=True):
        card_head("Food Waste per Cabang", "Biaya bahan terbuang ÷ biaya bahan terpakai", "PB-08")
        wb = inv.groupby("branch_name")[["cost_waste", "cost_used"]].sum()
        wb["pct"] = wb.cost_waste / wb.cost_used * 100
        wb = wb.reindex(ordered_branches(wb.index))
        fig = go.Figure(go.Bar(x=wb.index, y=wb.pct, marker_color=[BRANCH_COLOR[b] for b in wb.index],
                               text=[f"{pct(p)}<br>{jt(c)}" for p, c in zip(wb.pct, wb.cost_waste)], textposition="outside",
                               cliponaxis=False, hovertemplate="<b>%{x}</b>: %{y:,.2f}%<extra></extra>"))
        fig.add_hline(y=D.RULES["waste"], line=dict(color=C["warning"], dash="dash", width=1.5), annotation_text="Target maks 5%",
                      annotation_position="top left", annotation_font=dict(size=11, color=C["warning"]))
        fig.update_yaxes(title_text="Food waste (%)", ticksuffix="%", range=[0, wb.pct.max() * 1.35])
        plot(style_fig(fig, 380, legend=False), key="inv_waste")

    c1, c2 = st.columns(2)
    with c1, st.container(border=True):
        card_head("Pemakaian Bahan Baku Antarcabang", "Nilai bahan terpakai (juta Rp), 8 bahan dengan nilai terbesar", "PB-15")
        u = inv.groupby(["item_name", "branch_name"]).cost_used.sum().reset_index()
        top = u.groupby("item_name").cost_used.sum().nlargest(8).index
        u = u[u.item_name.isin(top)]
        fig = go.Figure()
        for b in SEL_BRANCHES:
            s = u[u.branch_name == b].set_index("item_name").reindex(top[::-1])
            fig.add_trace(go.Bar(y=s.index, x=s.cost_used / 1e6, name=b, orientation="h", marker_color=BRANCH_COLOR[b],
                                 marker_line=dict(color=C["surface"], width=1.5),
                                 hovertemplate=f"<b>{b}</b><br>%{{y}}: Rp%{{x:,.1f}} jt<extra></extra>"))
        fig.update_layout(barmode="group", bargap=0.2)
        fig.update_xaxes(title_text="Nilai pemakaian (juta Rp)")
        plot(style_fig(fig, 400), key="inv_usage")
    with c2, st.container(border=True):
        card_head("Jumlah Bahan di Bawah Minimum per Hari", "Berapa item yang memicu Critical Stock Alert setiap hari")
        g = inv.assign(below=inv.stock_end < inv.min_stock).groupby(["log_date", "branch_name"]).below.sum().reset_index()
        fig = go.Figure()
        for b in SEL_BRANCHES:
            s = g[g.branch_name == b]
            fig.add_trace(go.Scatter(x=s.log_date, y=s.below, name=b, mode="lines+markers", line=dict(color=BRANCH_COLOR[b], width=2),
                                     marker=dict(size=6), hovertemplate=f"<b>{b}</b><br>%{{x|%d %b}}: %{{y}} item<extra></extra>"))
        fig.update_xaxes(tickformat="%d %b", showgrid=False)
        fig.update_yaxes(title_text="Item di bawah minimum", rangemode="tozero", dtick=1)
        plot(style_fig(fig, 400), key="inv_trend")

    with st.container(border=True):
        h1, h2 = st.columns([3, 1], vertical_alignment="bottom")
        with h1:
            card_head("Daftar Persediaan Bahan Baku", f"Posisi stok {tgl.day} {BULAN[tgl.month]} {tgl.year}. Kritis: < 65% batas minimum; Menipis: 65–99%.")
        with h2:
            sf = st.selectbox("Status stok", ["Semua", "Kritis", "Menipis", "Aman"], key="inv_status")
        t = ls if sf == "Semua" else ls[ls.status == sf]
        t = t.sort_values("ratio")
        out = pd.DataFrame({"Nama bahan": t.item_name, "Cabang": t.branch_name, "Stok akhir": t.stock_end.round(1),
                            "Satuan": t.unit, "Batas minimum": t.min_stock, "% dari minimum": (t.ratio * 100).round(0),
                            "Harga satuan (Rp)": t.unit_cost, "Status": t.status})
        table(out, height=360)
        download(out, "persediaan_saung_otentik.csv")


# =============================================================================================
# HALAMAN 6: SALES / REPORTS
# =============================================================================================
def page_sales():
    dt = O.groupby("date").revenue.sum()
    best_d = dt.idxmax()
    kpi_cards([
        dict(label="Total Penjualan", icon="↗", value=rp(K["revenue"]), sub=f'{K["n_days"]} hari • {len(SEL_BRANCHES)} cabang'),
        dict(label="Jumlah Transaksi", icon="▤", value=num(K["orders"]), sub=f'{num(F["items"].qty.sum())} porsi terjual'),
        dict(label="Rata-rata Transaksi (AOV)", icon="◉", value=rp(K["aov"]), sub=f'Median {rp(O.revenue.median())}'),
        dict(label="Penjualan Harian Tertinggi", icon="★", value=rp(dt.max()),
             sub=f'{D.DAY_NAMES[best_d.dayofweek]}, {best_d.day} {BULAN[best_d.month]} {best_d.year} ({num((O.date == best_d).sum())} pesanan)'),
    ])

    with st.container(border=True):
        card_head("Tren Penjualan Harian per Cabang", "Pendapatan per hari; ✕ = Revenue Decline Alert (turun >15% vs rata-rata 7 hari sebelumnya)", "V-01")
        mode = st.radio("Mode tren", ["Harian", "Pola hari"], horizontal=True, key="sal_trend", label_visibility="collapsed")
        revenue_trend_chart(mode, 330, key="sal_trend_chart")

    c1, c2 = st.columns([7, 5])
    with c1, st.container(border=True):
        card_head("Pola Pendapatan Hari × Jam", "Rata-rata pendapatan per jam (juta Rp) pada tiap hari dalam seminggu", "PB-03")
        g = O.groupby(["dow", "hour", "date"]).revenue.sum().reset_index().groupby(["dow", "hour"]).revenue.mean().reset_index()
        pv = g.pivot(index="dow", columns="hour", values="revenue").reindex(range(7)) / 1e6
        fig = go.Figure(go.Heatmap(z=pv.values, x=[f"{h:02d}" for h in pv.columns], y=[D.DAY_NAMES[i] for i in pv.index],
                                   colorscale=SEQ_SCALE, xgap=2, ygap=2, colorbar=dict(title="jt", thickness=10),
                                   hovertemplate="<b>%{y}</b> jam %{x}.00<br>Rp%{z:,.2f} jt<extra></extra>"))
        fig.update_yaxes(autorange="reversed")
        fig.update_xaxes(title_text="Jam")
        plot(style_fig(fig, 330, legend=False), key="sal_heat")
    with c2, st.container(border=True):
        card_head("Metode Pembayaran", "Jumlah transaksi per metode pembayaran")
        pm = O.payment_method.value_counts().sort_values()
        fig = go.Figure(go.Bar(x=pm.values, y=pm.index, orientation="h", marker_color=C["primary"],
                               text=[f"{num(v)} ({pct(v / pm.sum() * 100)})" for v in pm.values], textposition="outside",
                               cliponaxis=False, hovertemplate="<b>%{y}</b>: %{x:,.0f} transaksi<extra></extra>"))
        fig.update_xaxes(title_text="Jumlah transaksi", range=[0, pm.max() * 1.35])
        plot(style_fig(fig, 330, legend=False), key="sal_pay")

    c1, c2 = st.columns(2)
    with c1, st.container(border=True):
        card_head("10 Menu Terlaris", "Jumlah porsi terjual pada periode dan filter terpilih", "V-02")
        mt = D.menu_table(F, P["menu"]).nlargest(10, "qty").iloc[::-1]
        fig = go.Figure(go.Bar(x=mt.qty, y=mt.menu_name, orientation="h", marker_color=C["primary"],
                               text=[num(v) for v in mt.qty], textposition="outside", cliponaxis=False,
                               customdata=mt.revenue / 1e6,
                               hovertemplate="<b>%{y}</b><br>%{x:,.0f} porsi • Rp%{customdata:,.1f} jt<extra></extra>"))
        fig.update_xaxes(title_text="Porsi terjual", range=[0, mt.qty.max() * 1.18])
        plot(style_fig(fig, 380, legend=False), key="sal_top")
    with c2, st.container(border=True):
        card_head("AOV per Cabang dan Jenis Layanan", "Rata-rata nilai pesanan (Rp) untuk dine-in, takeaway, dan delivery", "PB-17")
        g = O.groupby(["branch_name", "service_type"]).revenue.mean().reset_index()
        svc = [s for s in ["Dine-in", "Takeaway", "Delivery"] if s in set(g.service_type)]
        fig = go.Figure()
        for b in SEL_BRANCHES:
            s = g[g.branch_name == b].set_index("service_type").reindex(svc)
            fig.add_trace(go.Bar(x=svc, y=s.revenue, name=b, marker_color=BRANCH_COLOR[b], marker_line=dict(color=C["surface"], width=2),
                                 hovertemplate=f"<b>{b}</b><br>%{{x}}: Rp%{{y:,.0f}}<extra></extra>"))
        fig.update_layout(barmode="group", bargap=0.25)
        fig.update_yaxes(title_text="AOV (Rp)")
        plot(style_fig(fig, 380), key="sal_aov")

    with st.container(border=True):
        card_head("Menu Terlaris di Setiap Cabang", "Peringkat 5 besar porsi terjual per cabang", "PB-14")
        it = F["items"].merge(O[["order_id", "branch_name"]], on="order_id")
        g = it.groupby(["branch_name", "menu_name"]).qty.sum().reset_index()
        cols = {"Peringkat": list(range(1, 6))}
        for b in SEL_BRANCHES:
            s = g[g.branch_name == b].nlargest(5, "qty")
            cols[b] = [f"{m} ({num(q)})" for m, q in zip(s.menu_name, s.qty)] + [""] * (5 - len(s))
        table(pd.DataFrame(cols))

    with st.container(border=True):
        card_head("Ringkasan Penjualan per Cabang", "Rekap performa tiap cabang pada periode terpilih")
        bs = D.branch_summary(F)
        city = P["branches"].set_index("branch_id").city
        out = pd.DataFrame({"Cabang": "Saung Otentik " + bs.branch_name, "Kota/Kabupaten": bs.branch_id.map(city),
                            "Total penjualan (Rp)": bs.revenue.astype(int), "Transaksi": bs.orders,
                            "AOV (Rp)": bs.aov.round(0).astype(int), "Kontribusi (%)": bs.share.round(1),
                            "Margin (%)": bs.margin.round(1)})
        table(out)
        download(out, "laporan_penjualan_saung_otentik.csv", "Ekspor laporan (CSV)")


# =============================================================================================
# HALAMAN 7: FOOD COST & PROFIT
# =============================================================================================
def page_foodcost():
    mt = D.menu_table(F, P["menu"])
    low = mt[mt.margin_pct < D.RULES["low_margin"]]
    kpi_cards([
        dict(label="Total Pendapatan", icon="↗", value=rp(K["revenue"]), sub="Pendapatan kotor menu terjual"),
        dict(label="Total Food Cost (HPP)", icon="◈", value=rp(K["food_cost"]),
             sub=f'Rasio {pct(K["food_cost"] / K["revenue"] * 100 if K["revenue"] else 0)} dari pendapatan'),
        dict(label="Profit Margin", icon="%", value=pct(K["margin"]),
             sub=f'{len(low)} dari {len(mt)} menu < 25% &nbsp;{status_pill(D.kpi_status("margin", K["margin"]), "Target ≥30%")}'),
        dict(label="Laba Kotor", icon="✦", value=rp(K["profit"]), sub="Pendapatan − HPP"),
    ])

    c1, c2 = st.columns([5, 7])
    with c1, st.container(border=True):
        card_head("Pendapatan = HPP + Laba Kotor per Cabang", "Panjang batang = pendapatan; label = margin", "PB-10")
        bs = D.branch_summary(F)
        bs = bs.set_index("branch_name").reindex(SEL_BRANCHES[::-1])
        fig = go.Figure()
        fig.add_trace(go.Bar(y=bs.index, x=bs.cost / 1e6, name="Food cost (HPP)", orientation="h", marker_color=C["accent"],
                             marker_line=dict(color=C["surface"], width=2), hovertemplate="<b>%{y}</b><br>HPP Rp%{x:,.1f} jt<extra></extra>"))
        fig.add_trace(go.Bar(y=bs.index, x=(bs.revenue - bs.cost) / 1e6, name="Laba kotor", orientation="h", marker_color=C["primary"],
                             marker_line=dict(color=C["surface"], width=2),
                             text=[f"margin {pct(m)}" for m in bs.margin], textposition="outside", cliponaxis=False,
                             hovertemplate="<b>%{y}</b><br>Laba Rp%{x:,.1f} jt<extra></extra>"))
        fig.update_layout(barmode="stack")
        fig.update_xaxes(title_text="Juta Rp", range=[0, bs.revenue.max() / 1e6 * 1.3])
        plot(style_fig(fig, 400), key="fc_branch")
    with c2, st.container(border=True):
        card_head("Margin Keuntungan per Menu", "Merah = di bawah batas 25% (Low Margin Alert); garis putus = batas 25%", "V-06")
        s = mt.sort_values("margin_pct")
        fig = go.Figure(go.Bar(
            x=s.margin_pct, y=s.menu_name, orientation="h",
            marker_color=[C["danger"] if v < 25 else C["success"] for v in s.margin_pct],
            text=[pct(v) for v in s.margin_pct], textposition="outside", cliponaxis=False,
            customdata=np.c_[s.harga_jual, s.food_cost, s.qty],
            hovertemplate="<b>%{y}</b><br>Margin %{x:,.1f}%<br>Harga Rp%{customdata[0]:,.0f} • HPP Rp%{customdata[1]:,.0f}"
                          "<br>%{customdata[2]:,.0f} porsi<extra></extra>"))
        fig.add_vline(x=D.RULES["low_margin"], line=dict(color=C["warning"], dash="dash", width=1.6))
        fig.add_annotation(x=D.RULES["low_margin"], y=1.02, yref="paper", text="Batas 25%", showarrow=False,
                           font=dict(size=11, color=C["warning"]), xanchor="left")
        fig.update_xaxes(title_text="Margin (%)", ticksuffix="%", range=[0, 60])
        plot(style_fig(fig, max(260, 22 * len(s) + 60), legend=False), key="fc_margin")

    with st.container(border=True):
        card_head("Volume vs Margin Menu", "Kanan-bawah = menu laris bermargin tipis (prioritas repricing); ukuran titik = laba kotor", "PB-09")
        s = mt[mt.qty > 0]
        fig = go.Figure()
        for ok, name, col, sym in ((False, "Margin < 25%", C["danger"], "diamond"), (True, "Margin ≥ 25%", C["success"], "circle")):
            q = s[(s.margin_pct >= 25) == ok]
            fig.add_trace(go.Scatter(
                x=q.qty, y=q.margin_pct, mode="markers+text", name=name, text=q.menu_name, textposition="top center",
                textfont=dict(size=10, color="#4A5852"),
                marker=dict(size=10 + 30 * np.sqrt(q.profit.clip(lower=0) / max(s.profit.max(), 1)), color=col, symbol=sym,
                            opacity=0.8, line=dict(color=C["surface"], width=2)),
                customdata=q.profit / 1e6,
                hovertemplate="<b>%{text}</b><br>%{x:,.0f} porsi • margin %{y:,.1f}%<br>Laba Rp%{customdata:,.1f} jt<extra></extra>"))
        fig.add_hline(y=25, line=dict(color=C["warning"], dash="dash", width=1.4))
        fig.update_xaxes(title_text="Porsi terjual")
        fig.update_yaxes(title_text="Margin (%)", ticksuffix="%")
        plot(style_fig(fig, 420), key="fc_scatter")

    with st.container(border=True):
        card_head(f"Analisis Food Cost & Profit per Menu ({len(mt)} menu)", "Harga jual, HPP, food cost %, margin, porsi terjual, dan estimasi laba kotor")
        t = mt.sort_values("margin_pct")
        out = pd.DataFrame({"Kode": t.menu_id, "Nama menu": t.menu_name, "Kategori": t.category, "Station": t.station,
                            "Harga jual (Rp)": t.harga_jual, "HPP (Rp)": t.food_cost.astype(int),
                            "Food cost (%)": t.food_cost_pct.round(1), "Margin (%)": t.margin_pct.round(1),
                            "Status": np.where(t.margin_pct < 25, "Low Margin", "Aman"),
                            "Porsi terjual": t.qty.astype(int), "Laba kotor (Rp)": t.profit.astype(int)})
        table(out, height=420)
        download(out, "analisis_food_cost_saung_otentik.csv", "Unduh tabel menu (CSV)")

    # Insight biaya dan keuntungan (dihitung dari data, bukan teks tetap)
    items = []
    if len(mt):
        hi_fc = mt.nlargest(2, "food_cost_pct")
        items.append(dict(rule="Food cost tertinggi", level="critical" if hi_fc.margin_pct.min() < 25 else "ok",
                          ok=hi_fc.margin_pct.min() >= 25,
                          text="Menu dengan food cost tertinggi: " + "; ".join(
                              f"{r.menu_name} (food cost {pct(r.food_cost_pct)}, margin {pct(r.margin_pct)})" for r in hi_fc.itertuples()) + ".",
                          action="Sesuaikan porsi protein atau naikkan harga jual."))
        top_p = mt.nlargest(2, "profit")
        items.append(dict(rule="Penyumbang laba", level="ok", ok=True,
                          text="Penyumbang laba kotor terbesar: " + "; ".join(
                              f"{r.menu_name} ({jt(r.profit)}, {num(r.qty)} porsi, margin {pct(r.margin_pct)})" for r in top_p.itertuples()) + ".",
                          action=""))
        risky = low.nlargest(1, "qty")
        if len(risky):
            r = risky.iloc[0]
            gap = D.RULES["low_margin"] / 100 * r.harga_jual - (r.harga_jual - r.food_cost)
            items.append(dict(rule="Laris tapi tipis", level="warning", ok=False,
                              text=f"{r.menu_name} terjual {num(r.qty)} porsi dengan margin {pct(r.margin_pct)}. "
                                   f"Untuk mencapai margin 25% dengan HPP tetap, harga perlu naik sekitar "
                                   f"{rp(r.food_cost / 0.75 - r.harga_jual)} (atau HPP turun {rp(gap)}).",
                              action="Pertimbangkan bundling dengan minuman bermargin tinggi."))
    bs = D.branch_summary(F)
    if len(bs) and bs.waste.notna().any():
        w = bs.loc[bs.waste.idxmax()]
        items.append(dict(rule="Evaluasi cabang", level="warning" if w.waste > 5 else "ok", ok=w.waste <= 5,
                          text=f"Cabang {w.branch_name} memiliki food waste tertinggi ({pct(w.waste)} vs target ≤5%) "
                               f"dan margin {pct(w.margin)}.", action="Evaluasi penyimpanan dan perkiraan kebutuhan bahan."))
    insight_panel(items, "Insight Biaya dan Keuntungan")


# =============================================================================================
# ROUTER
# =============================================================================================
{"Overview": page_overview, "Orders": page_orders, "Tables": page_tables, "Kitchen": page_kitchen,
 "Inventory": page_inventory, "Sales / Reports": page_sales, "Food Cost & Profit": page_foodcost}[page]()

html(f"""<div class="foot"><span>Saung Otentik Analytics Dashboard • Sistem Informasi Manajemen Restoran</span>
<span>Data: {DATE_MIN.day}–{DATE_MAX.day} {BULAN[DATE_MAX.month]} {DATE_MAX.year} • Padang, Bukittinggi, Pesisir Selatan • data/clean/</span></div>""")
