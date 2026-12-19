"""Gece çalışan veri hattının (pipeline/) data/ klasörüne yazdığı hisse sinyallerini okur ve yorumlar."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

DATA = Path(__file__).resolve().parents[1] / "data"

# Profil -> sıralama ayarı. lam: oynaklık cezası (negatif = riskliye hafif öncelik), max_vol: oynaklık yüzdelik sınırı
PROFILE_RANK = {
    "Temkinli": {"lam": 0.15, "max_vol": 0.60, "aciklama": "Oynaklığı düşük, düşüşü sınırlı hisseler öne çıkar; en oynak %40 elenir."},
    "Dengeli": {"lam": 0.05, "max_vol": 0.90, "aciklama": "Olasılık ve risk dengelenir; en oynak %10 elenir."},
    "Cesur": {"lam": -0.03, "max_vol": 1.01, "aciklama": "Olasılığı yüksek olan seçilir; yüksek oynaklık hafifçe ödüllendirilir."},
}


@st.cache_data(ttl=1800)
def load(market: str) -> dict:
    def rd(n):
        f = DATA / f"{n}_{market}.parquet"
        return pd.read_parquet(f) if f.exists() else pd.DataFrame()

    status = json.loads((DATA / "status.json").read_text()) if (DATA / "status.json").exists() else {}
    out = {k: rd(k) for k in ["signals", "eval", "calib", "risk", "prices", "headlines", "sent", "tone", "sighist", "names",
                              "tb_signals", "tb_eval", "tb_curve", "tb_trades", "tb_hist"]}
    # eski sürüm verisiyle uyum: 1,3,6,12 (ay) -> "1a","3a",...
    old = {1: "1a", 3: "3a", 6: "6a", 12: "12a"}
    for k in ["signals", "eval", "calib", "sighist"]:
        if not out[k].empty and "ufuk" in out[k] and pd.api.types.is_numeric_dtype(out[k]["ufuk"]):
            out[k]["ufuk"] = out[k]["ufuk"].map(old)
    if not out["risk"].empty:
        out["risk"] = out["risk"].rename(columns={f"kotu{a}": f"kotu{b}" for a, b in old.items()})
    return out | {"status": status}


def label(edge: float) -> str:
    if pd.isna(edge):
        return "–"
    if edge >= 0.10:
        return "🟢 Güçlü Al"
    if edge >= 0.04:
        return "🟢 Al"
    if edge > -0.04:
        return "⚪ Tut / Nötr"
    if edge > -0.10:
        return "🟠 Azalt"
    return "🔴 Uzak dur / Sat"


def risk_level(pct: float) -> str:
    if pd.isna(pct):
        return "–"
    return "Düşük" if pct < 0.34 else ("Orta" if pct < 0.67 else "Yüksek")


def table(d: dict, h: int, variant: str, names: dict, sectors: dict) -> pd.DataFrame:
    s = d["signals"]
    if s.empty:
        return pd.DataFrame()
    s = s[(s.ufuk == h) & (s.varyant == variant)].set_index("ticker")
    r = d["risk"].set_index("ticker") if not d["risk"].empty else pd.DataFrame(index=s.index)
    df = s.join(r, how="left")
    df["sirket"] = [names.get(t, t) for t in df.index]
    df["sektor"] = [sectors.get(t, "") for t in df.index]
    df["sinyal"] = df["avantaj"].map(label)
    df["risk"] = df.get("oynaklik_yuzdelik", pd.Series(np.nan, index=df.index)).map(risk_level)
    df["kotu"] = df.get(f"kotu{h}", np.nan)
    sent = d["sent"]
    if not sent.empty:
        last = sent.sort_values("month").groupby("ticker").tail(1).set_index("ticker")["sent_mean"]
        df["haber_tonu"] = last.reindex(df.index)
    else:
        df["haber_tonu"] = np.nan
    return df


def rank_for_profile(df: pd.DataFrame, profile: str, n: int = 25) -> pd.DataFrame:
    cfg = PROFILE_RANK[profile]
    vp = df.get("oynaklik_yuzdelik", pd.Series(0.5, index=df.index)).fillna(0.5)
    d = df[vp <= cfg["max_vol"]].copy()
    d["skor"] = d["avantaj"] - cfg["lam"] * vp.reindex(d.index)
    return d.sort_values("skor", ascending=False).head(n)


def fmt_pct(x, digits=0):
    if pd.isna(x):
        return "–"
    s = f"{abs(x)*100:.{digits}f}".replace(".", ",")
    return f"-%{s}" if x < 0 else f"%{s}"


RED = -0.03
NYSE = {"BRK-B", "JPM", "V", "MA", "LLY", "UNH", "JNJ", "XOM", "PG", "KO", "HD", "BAC", "DIS", "NKE", "MCD", "CAT", "GE",
        "BA", "AXP", "GS", "MS", "ABBV", "MRK", "PFE", "TMO", "ORCL", "CRM", "IBM", "ANET", "DELL", "UBER", "NET",
        "SNOW", "NOW", "TSM", "VST", "VRT"}


def radar_state(edge: float) -> str:
    if pd.isna(edge):
        return "–"
    return "🟢 Devam" if edge >= 0 else ("🟡 Dikkat" if edge > RED else "🔴 Çık")


def gf_link(ticker: str) -> str:
    t = ticker.upper()
    if t.endswith(".IS"):
        return f"https://www.google.com/finance/quote/{t[:-3]}:IST"
    ex = "NYSE" if t in NYSE else "NASDAQ"
    return f"https://www.google.com/finance/quote/{t.replace('-', '.')}:{ex}"
