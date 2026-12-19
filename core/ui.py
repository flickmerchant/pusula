"""Sayfaların ortak kullandığı yardımcılar: veri yükleme (önbellekli), kenar çubuğu, grafikler."""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from . import backtest, config, data, models, news

TTL = config.CACHE_TTL_SECONDS


def secret(name: str) -> str | None:
    try:
        v = st.secrets.get(name)
    except Exception:
        v = None
    return v or st.session_state.get(f"key_{name}") or None


@st.cache_data(ttl=TTL, show_spinner="Piyasa verileri çekiliyor...")
def load_panel(evds_key: str | None) -> dict:
    return data.build_panel(evds_key)


def panel() -> dict:
    return load_panel(secret("EVDS_API_KEY"))


@st.cache_data(ttl=TTL, show_spinner="Modeller geçmiş veride test ediliyor (ilk açılışta ~30 sn)...")
def load_backtest(rets: pd.DataFrame, macro: pd.DataFrame, profile: str) -> dict:
    bt = backtest.run_backtest(rets, macro, models.all_models(), profile)
    bt["metrics"] = backtest.metrics_table(bt, rets, macro)
    bt["sig_esit"] = backtest.significance(bt["returns"], "Eşit dağılım (kıyas)")
    bt["sig_tl"] = backtest.significance(bt["returns"], "Hepsi TL (kıyas)")
    bt.pop("features", None)
    return bt


@st.cache_data(ttl=TTL, show_spinner="Güncel öneriler hesaplanıyor...")
def load_recs(rets: pd.DataFrame, macro: pd.DataFrame, profile: str):
    bt = load_backtest(rets, macro, profile)
    return backtest.current_recommendations(rets, macro, models.all_models(), profile, bt)


@st.cache_data(ttl=TTL, show_spinner="Hisse verileri çekiliyor...")
def load_watchlist(symbols: tuple[str, ...]) -> pd.DataFrame:
    try:
        px_ = data.fetch_yahoo(list(symbols), start=str((pd.Timestamp.today() - pd.Timedelta(days=400)).date()))
    except Exception:
        return pd.DataFrame()
    return px_


@st.cache_data(ttl=3600, show_spinner="Haberler çekiliyor...")
def load_rss(feeds: tuple[tuple[str, str], ...]) -> pd.DataFrame:
    return news.fetch_rss(dict(feeds))


@st.cache_data(ttl=3600, show_spinner="Şirket haberleri çekiliyor...")
def load_finnhub(symbols: tuple[str, ...], key: str) -> pd.DataFrame:
    return news.fetch_finnhub(list(symbols), key)


def profile() -> str:
    return st.session_state.get("profile", config.DEFAULT_RISK)


def sidebar():
    with st.sidebar:
        st.markdown(f"### 🧭 {config.APP_NAME}")
        names = list(config.RISK_PROFILES)
        cur = profile()
        sel = st.selectbox(
            "Risk profili", names, index=names.index(cur),
            format_func=lambda n: f"{n} – {config.RISK_PROFILES[n]['label']}",
        )
        st.session_state["profile"] = sel
        p = panel()
        with st.expander("Veri durumu", expanded=p["mode"] == "demo"):
            for k, v in p["status"].items():
                st.caption(f"**{k}:** {v}")
            st.caption(f"Son veri: {p['returns'].index[-1]:%B %Y}")
        if st.button("🔄 Verileri yenile"):
            st.cache_data.clear()
            st.rerun()
        st.caption("Bu uygulama bir karar destek aracıdır, yatırım tavsiyesi değildir.")


def demo_banner(p: dict):
    if p["mode"] == "demo":
        st.warning(
            "**DEMO VERİ** · Gerçek verilere bağlanılamadı (ayrıntı: kenar çubuğu > Veri durumu). "
            "Gösterilen rakamlar yapay veridir, karar için kullanma.", icon="⚠️",
        )


def pct(x: float, digits: int = 1) -> str:
    if pd.isna(x):
        return "–"
    s = f"{abs(x)*100:,.{digits}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"-%{s}" if x < 0 else f"%{s}"


def tl(x: float) -> str:
    return f"{x:,.0f} ₺".replace(",", ".")


def donut(weights: dict, title: str = "") -> go.Figure:
    labels = [config.ASSETS[a] for a in weights]
    fig = go.Figure(go.Pie(
        labels=labels, values=list(weights.values()), hole=0.55, sort=False,
        marker=dict(colors=[config.ASSET_COLORS[a] for a in weights]), textinfo="percent",
    ))
    fig.update_layout(title=title, margin=dict(t=30 if title else 10, b=10, l=10, r=10), height=320,
                      legend=dict(orientation="h", y=-0.1))
    return fig


def line(df: pd.DataFrame, title: str = "", yfmt: str | None = None, height: int = 380) -> go.Figure:
    fig = px.line(df, title=title)
    fig.update_layout(height=height, margin=dict(t=40 if title else 10, b=10, l=10, r=10),
                      legend=dict(orientation="h", y=-0.15, title=None), xaxis_title=None, yaxis_title=None)
    if yfmt:
        fig.update_yaxes(tickformat=yfmt)
    return fig


def change(s: pd.Series, days: int) -> float:
    s = s.dropna()
    if s.empty:
        return float("nan")
    past = s[s.index <= s.index[-1] - pd.Timedelta(days=days)]
    return float(s.iloc[-1] / past.iloc[-1] - 1) if len(past) else float("nan")


def asset_view(asset: str, p: dict):
    """Bölüm sayfalarının altında: bu varlık için modellerin görüşü + enflasyona karşı performans."""
    t, recs = load_recs(p["returns"], p["macro"], profile())
    st.subheader("Modellerin bu varlık için görüşü")
    rows = [{"Model": n, "Tür": r["kind"], "Önerilen pay": r["weights"][asset]} for n, r in recs.items()]
    df = pd.DataFrame(rows)
    fig = px.bar(df, x="Önerilen pay", y="Model", orientation="h", color="Tür",
                 color_discrete_map={"kıyas": "#95a5a6", "kural": "#8e44ad", "ML": "#2e86de"})
    fig.update_layout(height=320, margin=dict(t=10, b=10, l=10, r=10), xaxis_tickformat=".0%", yaxis_title=None)
    st.plotly_chart(fig, width="stretch")

    r = p["returns"][asset]
    infl = p["macro"]["ENFLASYON"]
    real = ((1 + r) / (1 + infl)).rolling(12).apply(lambda x: x.prod() - 1, raw=True)
    st.subheader("Enflasyon karşısında (12 aylık reel getiri)")
    fig2 = px.area(real.rename("Reel getiri").tail(84))
    fig2.add_hline(y=0, line_dash="dot")
    fig2.update_layout(height=280, showlegend=False, margin=dict(t=10, b=10, l=10, r=10), yaxis_tickformat=".0%", xaxis_title=None, yaxis_title=None)
    st.plotly_chart(fig2, width="stretch")
    st.caption("Sıfırın üstü: o 12 ayda varlık enflasyondan fazla kazandırmış. Altı: alım gücü erimiş.")
