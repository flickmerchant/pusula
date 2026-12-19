"""Veri katmanı.

Gerçek veri: Yahoo Finance (kur, altın, endeksler), TCMB EVDS (TÜFE, fonlama faizi), TEFAS (fonlar).
Herhangi bir kaynak çalışmazsa uygulama çökmesin diye 'demo veri' üretilir ve ekranda açıkça belirtilir.
"""
from __future__ import annotations

import datetime as dt
import logging

import numpy as np
import pandas as pd

from . import config

log = logging.getLogger(__name__)
START = "2009-01-01"
GRAM_PER_OZ = 31.1035


# ----------------------------------------------------------------------------
# Yardımcılar
# ----------------------------------------------------------------------------
def _fix_redenomination(s: pd.Series) -> pd.Series:
    """BIST100 2020'de 100'e bölündü; tek günlük dev düşüşleri ölçek farkı olarak düzeltir."""
    s = s.dropna().copy()
    r = s.pct_change()
    for idx in r[r < -0.85].index:
        factor = s.loc[idx] / s.shift(1).loc[idx]
        s.loc[:idx] = s.loc[:idx] * factor
        s.loc[idx] = s.loc[idx] / factor  # kendisi zaten yeni ölçekte
    return s


def month_end(s: pd.Series | pd.DataFrame):
    return s.resample("ME").last()


# ----------------------------------------------------------------------------
# Yahoo Finance
# ----------------------------------------------------------------------------
def fetch_yahoo(symbols: list[str], start: str = START) -> pd.DataFrame:
    import yfinance as yf

    df = yf.download(symbols, start=start, auto_adjust=True, progress=False, threads=True)
    if df is None or df.empty:
        raise RuntimeError("Yahoo Finance boş veri döndürdü")
    close = df["Close"] if isinstance(df.columns, pd.MultiIndex) else df[["Close"]].rename(columns={"Close": symbols[0]})
    close.index = pd.to_datetime(close.index).tz_localize(None)
    return close.sort_index()


# ----------------------------------------------------------------------------
# TCMB EVDS
# ----------------------------------------------------------------------------
def _evds_series(code: str, api_key: str, frequency: str = "monthly") -> pd.Series:
    from evdspy import get_series

    df = get_series(code, start_date="01-01-2009", frequency=frequency, aggregation="avg", api_key=api_key, cache=False)
    if df is None or len(df) == 0:
        raise RuntimeError(f"EVDS {code} boş döndü")
    df = df.copy()
    if not isinstance(df.index, pd.DatetimeIndex):
        date_col = next((c for c in df.columns if "tarih" in c.lower() or "date" in c.lower()), df.columns[0])
        df.index = pd.to_datetime(df[date_col], errors="coerce", dayfirst=True)
    num = df.apply(pd.to_numeric, errors="coerce").dropna(axis=1, how="all")
    s = num.iloc[:, -1].dropna()
    s.index = s.index.to_period("M").to_timestamp("M")
    return s.groupby(level=0).last()


def fetch_evds(api_key: str) -> pd.DataFrame:
    tufe = _evds_series(config.EVDS_SERIES["TUFE"], api_key)
    faiz = _evds_series(config.EVDS_SERIES["FONLAMA"], api_key)
    return pd.DataFrame({"TUFE_ENDEKS": tufe, "FONLAMA_YILLIK": faiz})


# ----------------------------------------------------------------------------
# TEFAS
# ----------------------------------------------------------------------------
def fetch_tefas(codes: list[str], days: int = 400) -> pd.DataFrame:
    from tefas import Crawler

    end = dt.date.today()
    start = end - dt.timedelta(days=days)
    frames = []
    crawler = Crawler()
    for code in codes:
        try:
            d = crawler.fetch(start=str(start), end=str(end), name=code.upper(), columns=["date", "code", "title", "price"])
            frames.append(d)
        except Exception as e:  # tek fon hatası diğerlerini durdurmasın
            log.warning("TEFAS %s alınamadı: %s", code, e)
    if not frames:
        return pd.DataFrame()
    out = pd.concat(frames)
    out["date"] = pd.to_datetime(out["date"])
    return out.pivot_table(index="date", columns="code", values="price").sort_index()


# ----------------------------------------------------------------------------
# Demo veri (internet yokken / anahtarlar girilmemişken)
# ----------------------------------------------------------------------------
def demo_panel(seed: int = 7) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Türkiye benzeri yüksek enflasyonlu bir ekonomiyi taklit eden yapay aylık veri."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2010-01-31", pd.Timestamp.today().normalize() - pd.offsets.MonthEnd(1), freq="ME")
    n = len(idx)
    t = np.arange(n)
    # enflasyon: önce ~%8/yıl, 2018 ve 2021-23'te sıçrama, sonra düşüş
    infl_y = 0.08 + 0.10 * np.exp(-((t - 105) / 8) ** 2) + 0.55 * np.exp(-((t - 160) / 14) ** 2) + 0.25 * (t > 175) * np.exp(-(t - 175) / 30)
    infl_m = (1 + infl_y) ** (1 / 12) - 1 + rng.normal(0, 0.003, n)
    rate_m = np.clip(infl_m + rng.normal(0.001, 0.002, n) - 0.012 * ((t > 140) & (t < 170)), 0.003, None)
    usd = infl_m - 0.002 + rng.standard_t(4, n) * 0.025 + 0.12 * (rng.random(n) < 0.02)
    gold_usd = 0.004 + rng.normal(0, 0.045, n)
    gold = (1 + usd) * (1 + gold_usd) - 1
    us_eq = (1 + usd) * (1 + 0.011 + rng.normal(0, 0.05, n)) - 1
    bist = infl_m + 0.006 + rng.standard_t(4, n) * 0.07
    rets = pd.DataFrame({"TL": rate_m, "ALTIN": gold, "BIST": bist, "ABD": us_eq, "USD": usd}, index=idx)
    macro = pd.DataFrame({"ENFLASYON": infl_m, "FAIZ_YILLIK": (1 + rate_m) ** 12 - 1}, index=idx)
    return rets, macro


# ----------------------------------------------------------------------------
# Ana birleştirici
# ----------------------------------------------------------------------------
def build_panel(evds_key: str | None) -> dict:
    """Aylık getiri paneli + günlük fiyatlar + veri durum raporu döndürür."""
    status: dict[str, str] = {}
    daily = None
    try:
        syms = list(config.YAHOO.values())
        daily = fetch_yahoo(syms)
        status["Yahoo Finance"] = "✅ bağlı"
    except Exception as e:
        status["Yahoo Finance"] = f"❌ {type(e).__name__}"

    macro_real = None
    if evds_key:
        try:
            macro_real = fetch_evds(evds_key)
            status["TCMB EVDS"] = "✅ bağlı"
        except Exception as e:
            status["TCMB EVDS"] = f"❌ {type(e).__name__}: {str(e)[:80]}"
    else:
        status["TCMB EVDS"] = "⚠️ API anahtarı girilmedi"

    if daily is None or macro_real is None:
        rets, macro = demo_panel()
        return {"mode": "demo", "returns": rets, "macro": macro, "daily": _demo_daily(rets), "status": status}

    y = config.YAHOO
    prices = pd.DataFrame(index=daily.index)
    usd = daily[y["USDTRY"]].ffill()
    prices["USD"] = usd
    prices["EUR"] = daily[y["EURTRY"]].ffill()
    prices["ALTIN"] = daily[y["GOLD_USD_OZ"]].ffill() * usd / GRAM_PER_OZ
    prices["GUMUS"] = daily[y["SILVER_USD_OZ"]].ffill() * usd / GRAM_PER_OZ
    prices["BIST"] = _fix_redenomination(daily[y["BIST100"]]).reindex(prices.index).ffill()
    prices["ABD"] = daily[y["NASDAQ100"]].ffill() * usd
    prices["SP500_TL"] = daily[y["SP500"]].ffill() * usd
    prices = prices.dropna(how="all")

    m = month_end(prices[["ALTIN", "BIST", "ABD", "USD"]]).pct_change()
    macro = pd.DataFrame(index=macro_real.index)
    macro["ENFLASYON"] = macro_real["TUFE_ENDEKS"].pct_change()
    macro["FAIZ_YILLIK"] = macro_real["FONLAMA_YILLIK"] / 100.0
    m["TL"] = (1 + macro["FAIZ_YILLIK"].reindex(m.index).ffill()) ** (1 / 12) - 1
    rets = m[list(config.ASSETS)].dropna()
    macro = macro.reindex(rets.index).ffill()
    # Son ay henüz bitmediyse (yarım ay) çıkar
    if rets.index[-1] > pd.Timestamp.today():
        rets, macro = rets.iloc[:-1], macro.iloc[:-1]
    return {"mode": "gercek", "returns": rets, "macro": macro, "daily": prices, "status": status}


def _demo_daily(rets: pd.DataFrame) -> pd.DataFrame:
    """Demo modda grafikler boş kalmasın diye aylık getirilerden fiyat serisi üretir."""
    lv = (1 + rets).cumprod() * 100
    lv["EUR"] = lv["USD"] * 1.08
    lv["GUMUS"] = lv["ALTIN"] * 0.012
    lv["SP500_TL"] = lv["ABD"] * 0.9
    return lv
