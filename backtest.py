"""Geçmiş testi (walk-forward backtest) ve performans ölçüleri."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config
from .models import ASSETS, Ensemble, make_features

COST = 0.002  # her yeniden dengelemede el değiştiren tutarın %0.2'si kadar işlem maliyeti


def decision_dates(rets: pd.DataFrame) -> list[pd.Timestamp]:
    idx = rets.index
    start = config.MIN_TRAIN_MONTHS
    return list(idx[start::config.REBALANCE_MONTHS])


def run_backtest(rets: pd.DataFrame, macro: pd.DataFrame, models, profile: str) -> dict:
    feats = make_features(rets, macro)
    dates = decision_dates(rets)
    weights = {m.name: {} for m in models}
    base = [m for m in models if not isinstance(m, Ensemble)]
    for t in dates:
        cache = {}
        for m in base:
            w, _ = m.weights(t, rets, feats, profile)
            cache[type(m).__name__] = w
            weights[m.name][t] = w
        for m in models:
            if isinstance(m, Ensemble):
                ws = [cache[type(x).__name__] for x in m.members]
                weights[m.name][t] = {a: float(np.mean([w[a] for w in ws])) for a in ASSETS}

    port = {}
    for name, wd in weights.items():
        W = pd.DataFrame(wd).T.reindex(columns=ASSETS)
        # karar t ayının sonunda alınır, t+1'den itibaren uygulanır
        Wm = W.reindex(rets.index).ffill().shift(1)
        r = (Wm * rets).sum(axis=1, min_count=1)
        turnover = W.diff().abs().sum(axis=1).fillna(W.abs().sum(axis=1))
        tc = (turnover * COST).reindex(rets.index).shift(1).fillna(0)
        port[name] = (r - tc).loc[Wm.dropna().index]
    port = pd.DataFrame(port).dropna()
    return {"returns": port, "weights": weights, "dates": dates, "features": feats}


def metrics(r: pd.Series, tl: pd.Series, infl: pd.Series) -> dict:
    r = r.dropna()
    tl, infl = tl.reindex(r.index), infl.reindex(r.index).fillna(0)
    n = len(r)
    if n == 0:
        return {}
    growth = (1 + r).prod()
    cagr = growth ** (12 / n) - 1
    real = ((1 + r) / (1 + infl)).prod() ** (12 / n) - 1
    eq = (1 + r).cumprod()
    mdd = (eq / eq.cummax() - 1).min()
    ex = r - tl
    sharpe = ex.mean() / ex.std() * np.sqrt(12) if ex.std() > 0 else np.nan
    q = (1 + r).groupby(np.arange(n) // 3).prod() - (1 + tl).groupby(np.arange(n) // 3).prod()
    return {
        "Yıllık getiri": cagr,
        "Reel yıllık getiri (enflasyon sonrası)": real,
        "En büyük düşüş": mdd,
        "Oynaklık (yıllık)": r.std() * np.sqrt(12),
        "Risk başına getiri (TL'ye göre)": sharpe,
        "TL'yi yendiği çeyrek oranı": float((q > 0).mean()),
        "Enflasyonu yendiği çeyrek oranı": float(((1 + r).groupby(np.arange(n) // 3).prod() > (1 + infl).groupby(np.arange(n) // 3).prod()).mean()),
    }


def metrics_table(bt: dict, rets: pd.DataFrame, macro: pd.DataFrame) -> pd.DataFrame:
    port = bt["returns"]
    rows = {c: metrics(port[c], rets["TL"], macro["ENFLASYON"]) for c in port}
    return pd.DataFrame(rows).T


def current_recommendations(rets, macro, models, profile):
    """Son ay sonu itibarıyla her modelin önerisi ve açıklaması."""
    feats = make_features(rets, macro)
    t = rets.index[-1]
    out = {}
    cache = {}
    for m in models:
        if isinstance(m, Ensemble):
            continue
        w, info = m.weights(t, rets, feats, profile)
        out[m.name] = {"weights": w, "info": info, "kind": m.kind, "desc": m.desc}
        cache[type(m).__name__] = w
    for m in models:
        if isinstance(m, Ensemble):
            ws = [cache[type(x).__name__] for x in m.members]
            out[m.name] = {"weights": {a: float(np.mean([w[a] for w in ws])) for a in ASSETS}, "info": {}, "kind": m.kind, "desc": m.desc}
    return t, out
