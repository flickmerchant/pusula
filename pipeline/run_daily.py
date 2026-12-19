"""Her gece GitHub Actions'ta çalışan ana iş.

1) Fiyatları indirir  2) GDELT haber tonunu (haftada bir) günceller  3) Son haber başlıklarını çekip
FinBERT / Türkçe BERT ile puanlar  4) Hisse modellerini eğitip test eder  5) Sonuçları data/ klasörüne yazar.

Yerelde çalıştırma:  python -m pipeline.run_daily  (EVDS_API_KEY, FINNHUB_API_KEY ortam değişkenleriyle)
"""
from __future__ import annotations

import datetime as dt
import json
import logging
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pipeline import gdelt, sentiment, stock_model, trade_model  # noqa: E402
from pipeline.universe import HORIZONS, MARKETS, SHORT, names  # noqa: E402

DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("daily")
TONE_START = "2017-01-01"
PRICE_START = "2012-01-01"
STATUS: dict = {"baslangic": dt.datetime.utcnow().isoformat(), "adimlar": {}}


def step(name):
    def deco(fn):
        def wrap(*a, **k):
            t0 = time.time()
            try:
                out = fn(*a, **k)
                STATUS["adimlar"][name] = f"ok ({time.time()-t0:.0f} sn)"
                return out
            except Exception as e:
                log.exception("%s başarısız", name)
                STATUS["adimlar"][name] = f"HATA: {type(e).__name__}: {str(e)[:200]}"
                return None
        return wrap
    return deco


def read(name: str) -> pd.DataFrame:
    f = DATA / f"{name}.parquet"
    return pd.read_parquet(f) if f.exists() else pd.DataFrame()


def write(df: pd.DataFrame, name: str):
    df.to_parquet(DATA / f"{name}.parquet", index=False)


# ----------------------------------------------------------------------------
@step("fiyatlar")
def download_prices(market: str):
    import yfinance as yf

    m = MARKETS[market]
    syms = [t for t, _, _ in m["stocks"]] + [m["index"]] + ([m["fx"]] if m["fx"] else [])
    df = yf.download(syms, start=PRICE_START, auto_adjust=True, progress=False, threads=True, group_by="column")
    close, vol = df["Close"].copy(), df["Volume"].copy()
    close.index = pd.to_datetime(close.index).tz_localize(None)
    vol.index = close.index
    keep = close[m["index"]].notna()  # endeksin henüz oluşmamış son satırını (ör. hafta sonu) at
    last = keep[keep].index.max()
    close, vol = close.loc[:last], vol.loc[:last]
    if market == "TR":  # BIST100'ün 2020'deki 100'e bölünmesini düzelt
        from core.data import _fix_redenomination
        close[m["index"]] = _fix_redenomination(close[m["index"]]).reindex(close.index)
    return close, vol


@step("tl_faizi")
def tl_rate() -> pd.Series | None:
    key = os.environ.get("EVDS_API_KEY")
    if not key:
        log.warning("EVDS_API_KEY yok: TL faizi engeli kullanılmayacak")
        return None
    from core import config
    from core.data import _evds_series
    s = _evds_series(config.EVDS_SERIES["FONLAMA"], key) / 100.0
    return s


@step("gdelt_ton")
def update_tone(market: str, force: bool = False, budget_min: float = 20):
    """Şirket başına aylık ton/haber hacmi. Eksik şirketler için 2017'den, diğerleri için son 4 ay."""
    hist = read(f"tone_{market}")
    meta_f = DATA / "tone_meta.json"
    meta = json.loads(meta_f.read_text()) if meta_f.exists() else {}
    last = meta.get(market)
    if last and not force and (dt.date.today() - dt.date.fromisoformat(last)).days < 6:
        log.info("Ton verisi güncel (%s), atlanıyor", last)
        return hist
    end = pd.Timestamp.today().normalize()
    have = set(hist["ticker"]) if not hist.empty else set()
    frames = []
    items = [("__MARKET__", None)] + [(t, n) for t, n, _ in MARKETS[market]["stocks"]]
    deadline = time.time() + budget_min * 60
    complete = True
    for t, n in items:
        if time.time() > deadline:  # süre bitti: kalanlar sonraki gece tamamlanır
            complete = False
            log.warning("Ton güncellemesi süre sınırında durdu; kalanlar sonraki çalıştırmada")
            break
        q = MARKETS[market]["market_query"] if t == "__MARKET__" else gdelt.company_query(n, market)
        start = pd.Timestamp(TONE_START) if t not in have else end - pd.DateOffset(months=4)
        d = gdelt.tone_and_volume(q, start, end)
        log.info("Ton %s %s: %d ay", market, t, len(d))
        if d.empty:
            continue
        d = d.reset_index().rename(columns={"index": "month"})
        d["ticker"] = t
        frames.append(d)
        if len(frames) % 20 == 0:  # ara kayıt
            _save_tone(hist, frames, market)
    if frames:
        new = pd.concat(frames)
        hist = pd.concat([hist, new]).drop_duplicates(["ticker", "month"], keep="last") if not hist.empty else new
        write(hist, f"tone_{market}")
    if complete:
        meta[market] = dt.date.today().isoformat()
        meta_f.write_text(json.dumps(meta))
    return hist


def _save_tone(hist, frames, market):
    new = pd.concat(frames)
    out = pd.concat([hist, new]).drop_duplicates(["ticker", "month"], keep="last") if not hist.empty else new
    write(out, f"tone_{market}")


@step("son_basliklar")
def recent_headlines(market: str, budget_min: float = 15) -> pd.DataFrame:
    deadline = time.time() + budget_min * 60
    end = pd.Timestamp.today().normalize() + pd.Timedelta(days=1)
    start = end - pd.Timedelta(days=31)
    rows = []
    fkey = os.environ.get("FINNHUB_API_KEY")
    for t, n, _ in MARKETS[market]["stocks"]:
        if time.time() > deadline:
            log.warning("Başlık toplama süre sınırında durdu")
            break
        if market == "US" and fkey:
            try:
                r = requests.get("https://finnhub.io/api/v1/company-news", timeout=20, params={
                    "symbol": t.replace("-", "."), "from": str(start.date()), "to": str(end.date()), "token": fkey})
                r.raise_for_status()
                for it in r.json()[:40]:
                    rows.append({"ticker": t, "date": pd.to_datetime(it["datetime"], unit="s"), "title": it.get("headline", ""),
                                 "url": it.get("url", ""), "domain": it.get("source", ""), "language": "english"})
                time.sleep(1.1)  # dakikada 60 istek sınırı
                continue
            except Exception as e:
                log.warning("Finnhub %s: %s", t, e)
        rows.extend(_google_news(t, n, market, start))
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df = df.drop_duplicates(["ticker", "title"])
    df["sent"] = sentiment.score_titles(df)
    return df


def _google_news(ticker: str, name: str, market: str, start) -> list[dict]:
    """Google Haberler RSS: şirket adına göre son haber başlıkları (hızlı, anahtar gerektirmez)."""
    import feedparser
    from urllib.parse import quote

    lang = "hl=tr&gl=TR&ceid=TR:tr" if market == "TR" else "hl=en-US&gl=US&ceid=US:en"
    q = quote(f'"{name}"' + (" hisse" if market == "TR" else " stock"))
    try:
        d = feedparser.parse(f"https://news.google.com/rss/search?q={q}&{lang}", agent="Mozilla/5.0 Pusula")
    except Exception as e:
        log.warning("Google Haberler %s: %s", ticker, e)
        return []
    out = []
    for e in d.entries[:30]:
        ts = e.get("published_parsed")
        dt_ = pd.Timestamp(*ts[:6]) if ts else pd.NaT
        if pd.notna(dt_) and dt_ < start:
            continue
        out.append({"ticker": ticker, "date": dt_, "title": e.get("title", ""), "url": e.get("link", ""),
                    "domain": (e.get("source") or {}).get("title", ""), "language": "turkish" if market == "TR" else "english"})
    time.sleep(0.5)
    return out


def merge_sentiment(market: str, heads: pd.DataFrame | None):
    """Bu ayın başlık duygusunu aylık geçmişe ekler (geçmiş, backfill işinden de dolar)."""
    hist = read(f"sent_{market}")
    if heads is None or heads.empty or heads["sent"].isna().all():
        return hist
    m = sentiment.monthly(heads)
    hist = pd.concat([hist, m]).drop_duplicates(["ticker", "month"], keep="last") if not hist.empty else m
    write(hist, f"sent_{market}")
    return hist


# ----------------------------------------------------------------------------
@step("modeller")
def train_market(market: str, close: pd.DataFrame, vol: pd.DataFrame, tl: pd.Series | None,
                 tone: pd.DataFrame | None, sent: pd.DataFrame | None):
    m = MARKETS[market]
    idx = close[m["index"]]
    fx = close[m["fx"]] if m["fx"] else None
    stocks = [c for c in close.columns if c in names(market)]
    news = None
    mkt_tone = None
    if tone is not None and not tone.empty:
        tone = tone.copy()
        tone["month"] = pd.to_datetime(tone["month"])
        mkt = tone[tone.ticker == "__MARKET__"].set_index("month")["tone"]
        mkt_tone = mkt if len(mkt) else None
        news = tone[tone.ticker != "__MARKET__"][["ticker", "month", "tone", "articles"]]
    if sent is not None and not sent.empty:
        s = sent.copy()
        s["month"] = pd.to_datetime(s["month"])
        news = s if news is None else news.merge(s, on=["ticker", "month"], how="outer")

    stock_names = names(market)
    long_h = {k: v for k, v in HORIZONS.items() if k not in SHORT}
    short_h = {k: v for k, v in HORIZONS.items() if k in SHORT}
    args = (close[stocks], vol.reindex(columns=stocks), idx, fx, tl, news, mkt_tone)
    panels = {"ME": (stock_model.build_panel(*args, long_h, "ME"), long_h),
              "W-FRI": (stock_model.build_panel(*args, short_h, "W-FRI"), short_h)}
    today = close.index[-1]
    variants = {"fiyat": stock_model.PRICE_FEATS, "fiyat+haber": stock_model.PRICE_FEATS + stock_model.NEWS_FEATS}
    sig_rows, ev_rows, cal_rows = [], [], []
    for panel, hz in panels.values():
        now = panel[panel.date == panel.date.max()].set_index("ticker")
        for h, days in hz.items():
            for vname, feats in variants.items():
                oos = stock_model.walk_forward(panel, h, feats, days)
                metrics, cal_model, calib = stock_model.evaluate(oos)
                if not metrics:
                    continue
                ev_rows.append({"piyasa": market, "ufuk": h, "varyant": vname, **metrics})
                if not calib.empty:
                    cal_rows.append(calib.assign(piyasa=market, ufuk=h, varyant=vname))
                model, fs = stock_model.fit_final(panel, h, feats)
                p_raw = model.predict_proba(now[fs])[:, 1]
                p = cal_model.predict(p_raw) if cal_model is not None else p_raw
                base = metrics["temel_oran"]
                exp = stock_model.expected_excess(calib, p)
                for t, pi, ei in zip(now.index, p, exp):
                    sig_rows.append({"piyasa": market, "ticker": t, "ufuk": h, "varyant": vname,
                                     "olasilik": float(pi), "temel_oran": base, "avantaj": float(pi - base),
                                     "beklenen_fazla_getiri": float(ei)})
    sig = pd.DataFrame(sig_rows)
    write(sig, f"signals_{market}")
    write(pd.DataFrame(ev_rows), f"eval_{market}")
    write(pd.concat(cal_rows) if cal_rows else pd.DataFrame(), f"calib_{market}")
    # sinyal arşivi: alım günündeki sinyalle bugünkünü karşılaştırabilmek için
    hist = read(f"sighist_{market}")
    snap = sig.assign(tarih=pd.Timestamp(today).normalize())[["tarih", "ticker", "ufuk", "varyant", "olasilik", "avantaj"]]
    hist = pd.concat([hist, snap]).drop_duplicates(["tarih", "ticker", "ufuk", "varyant"], keep="last") if not hist.empty else snap
    hist = hist[pd.to_datetime(hist["tarih"]) >= pd.Timestamp(today) - pd.Timedelta(days=730)]
    write(hist, f"sighist_{market}")
    risk = stock_model.risk_table(close[stocks], fx, HORIZONS).reset_index(names="ticker")
    write(risk, f"risk_{market}")
    recent = close[stocks + [m["index"]]].tail(260).reset_index(names="date")
    write(recent, f"prices_{market}")
    write(pd.DataFrame({"ticker": list(stock_names), "isim": list(stock_names.values())}), f"names_{market}")
    STATUS[f"son_veri_{market}"] = str(today.date())
    run_trade_model(market, close[stocks], vol.reindex(columns=stocks), idx, fx, tl, news, mkt_tone)
    return True


@step("islem_dongusu")
def run_trade_model(market, close, vol, idx, fx, tl, news, mkt_tone):
    """Üçlü bariyer: fırsat listesi, çıkış radarı ve strateji testi."""
    base = stock_model.build_panel(close, vol, idx, fx, tl, news, mkt_tone, {}, "W-FRI")
    dates = pd.DatetimeIndex(sorted(base["date"].unique()))
    labels = trade_model.barrier_labels(close, idx, dates)
    panel = base.merge(labels, on=["date", "ticker"], how="left")
    fxs = fx.reindex(close.index).ffill() if fx is not None else pd.Series(1.0, index=close.index)
    P = close.mul(fxs, axis=0).ffill()
    I = (idx.reindex(close.index).ffill() * fxs)
    tl_daily = None
    if tl is not None and len(tl.dropna()):
        r = tl.reindex(close.index, method="ffill").bfill()
        tl_daily = (1 + r) ** (1 / 252) - 1
    feats = stock_model.PRICE_FEATS + stock_model.NEWS_FEATS
    today = panel["date"].max()
    now = panel[panel.date == today].set_index("ticker")
    sig, ev, curves, trades = [], [], [], []
    for h, n in trade_model.TB_HORIZONS.items():
        oos = trade_model.walk_forward(panel, h, feats, n)
        if oos.empty:
            continue
        m, cu, cd, _ = trade_model.evaluate(oos)
        if not m:
            continue
        curve, tr, sm = trade_model.simulate(oos, cu, cd, P, I, tl_daily, n, m["temel_yukselis"], m["temel_dusus"])
        ev.append({"piyasa": market, "ufuk": h, **m, **sm})
        if len(curve):
            cw = curve.resample("W-FRI").last().reset_index(names="date").melt(id_vars="date", var_name="seri", value_name="deger")
            curves.append(cw.assign(ufuk=h))
        if len(tr):
            trades.append(tr.assign(ufuk=h))
        pu, pdn, fs = trade_model.fit_final(panel, h, feats)
        p_up = cu.predict(pu.predict_proba(now[fs])[:, 1])
        p_dn = cd.predict(pdn.predict_proba(now[fs])[:, 1])
        last_px = close.ffill().iloc[-1]
        for t, a, b_, bw in zip(now.index, p_up, p_dn, now[f"b_{h}"]):
            px = float(last_px.get(t, np.nan))
            sig.append({"piyasa": market, "ticker": t, "ufuk": h, "p_yukselis": float(a), "p_dusus": float(b_),
                        "avantaj": float(trade_model.adj_edge(a, b_, m["temel_yukselis"], m["temel_dusus"])), "temel_yukselis": m["temel_yukselis"], "temel_dusus": m["temel_dusus"],
                        "bariyer": float(bw), "fiyat": px, "hedef": px * float(np.exp(bw)), "stop": px * float(np.exp(-bw))})
    sig = pd.DataFrame(sig)
    write(sig, f"tb_signals_{market}")
    write(pd.DataFrame(ev), f"tb_eval_{market}")
    write(pd.concat(curves) if curves else pd.DataFrame(), f"tb_curve_{market}")
    if trades:
        t_ = pd.concat(trades)
        write(t_[t_["d1"] >= t_["d1"].max() - pd.Timedelta(days=730)], f"tb_trades_{market}")
    hist = read(f"tb_hist_{market}")
    snap = sig.assign(tarih=pd.Timestamp(close.index[-1]).normalize())[["tarih", "ticker", "ufuk", "p_yukselis", "p_dusus", "avantaj"]]
    hist = pd.concat([hist, snap]).drop_duplicates(["tarih", "ticker", "ufuk"], keep="last") if not hist.empty else snap
    write(hist, f"tb_hist_{market}")
    return True


def add_journal_tickers():
    """Kullanıcının işlem günlüğündeki, evrende olmayan hisseleri bu çalıştırma için evrene ekler."""
    f = DATA / "_gunluk.csv"  # iş akışı bu dosyayı 'gunluk' dalından getirir
    if not f.exists():
        return
    try:
        j = pd.read_csv(f)
    except Exception:
        return
    for tur, market, suffix in [("BIST hisse", "TR", ".IS"), ("ABD hisse", "US", "")]:
        have = {t for t, _, _ in MARKETS[market]["stocks"]}
        for sym in j.loc[j["tur"] == tur, "sembol"].dropna().unique():
            t = str(sym).upper().strip()
            if suffix and not t.endswith(suffix):
                t += suffix
            if t not in have:
                MARKETS[market]["stocks"].append((t, t.replace(".IS", ""), "Günlükten"))
                log.info("Günlükten eklendi: %s", t)


def main():
    only = sys.argv[1:] or list(MARKETS)
    add_journal_tickers()
    tl = tl_rate()
    for market in only:
        log.info("==== %s ====", market)
        res = download_prices(market)
        if res is None:
            continue
        close, vol = res
        tone = update_tone(market)
        heads = recent_headlines(market)
        if heads is not None and not heads.empty:
            write(heads, f"headlines_{market}")
        sent = merge_sentiment(market, heads)
        train_market(market, close, vol, tl, tone, sent)
    STATUS["bitis"] = dt.datetime.utcnow().isoformat()
    (DATA / "status.json").write_text(json.dumps(STATUS, ensure_ascii=False, indent=1))
    log.info("Durum: %s", STATUS)


if __name__ == "__main__":
    main()
