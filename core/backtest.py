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


SMART = "Akıllı Ensemble (performans ağırlıklı)"


def smart_weights(member_w: dict[str, dict], member_ret: pd.DataFrame, tl: pd.Series, profile: str) -> tuple[dict, dict]:
    """Üye modelleri son 36 aydaki risk başına getirilerine göre ağırlıklandırır.
    Modeller birbirinden çok ayrışırsa riskli payın bir kısmını TL'ye kaydırır."""
    names = list(member_w)
    hist = member_ret[names].tail(36) if len(member_ret) else pd.DataFrame()
    if len(hist) >= 12:
        ex = hist.sub(tl.reindex(hist.index).fillna(0), axis=0)
        sh = (ex.mean() / ex.std().replace(0, np.nan)).fillna(0) * np.sqrt(12)
        z = np.exp(2.0 * (sh - sh.max()))
        mw = (z / z.sum()).to_dict()
    else:
        mw = {n: 1 / len(names) for n in names}
    w = {a: float(sum(mw[n] * member_w[n][a] for n in names)) for a in ASSETS}
    risky = [a for a in ASSETS if a != "TL"]
    disagree = float(np.mean([np.std([member_w[n][a] for n in names]) for a in risky]))
    shift = float(np.clip((disagree - 0.12) * 2, 0, 0.5))
    if shift > 0:
        moved = sum(w[a] for a in risky) * shift
        for a in risky:
            w[a] *= (1 - shift)
        w["TL"] += moved
    return w, {"model_agirliklari": mw, "ayrisma": disagree, "tl_kaydirma": shift}


def _port_returns(W: pd.DataFrame, rets: pd.DataFrame) -> pd.Series:
    Wm = W.reindex(rets.index).ffill().shift(1)
    r = (Wm * rets).sum(axis=1, min_count=1)
    turnover = W.diff().abs().sum(axis=1).fillna(W.abs().sum(axis=1))
    tc = (turnover * COST).reindex(rets.index).shift(1).fillna(0)
    return (r - tc).loc[Wm.dropna().index]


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
        # karar t ayının sonunda alınır, t+1'den itibaren uygulanır
        port[name] = _port_returns(pd.DataFrame(wd).T.reindex(columns=ASSETS), rets)

    # Akıllı ensemble: üyelerin o güne kadarki gerçekleşmiş performansına göre
    ens = next((m for m in models if isinstance(m, Ensemble)), None)
    if ens is not None:
        mem = [m.name for m in ens.members]
        mret = pd.DataFrame({n: port[n] for n in mem})
        weights[SMART] = {}
        for t in dates:
            w, _ = smart_weights({n: weights[n][t] for n in mem}, mret.loc[mret.index <= t], rets["TL"], profile)
            weights[SMART][t] = w
        port[SMART] = _port_returns(pd.DataFrame(weights[SMART]).T.reindex(columns=ASSETS), rets)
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


def significance(port: pd.DataFrame, base: str, n_boot: int = 2000, block: int = 6, seed: int = 0) -> pd.DataFrame:
    """Blok bootstrap: her modelin aylık getiri farkını (model - kıyas) yeniden örnekleyerek
    'bu üstünlük şans eseri mi?' sorusunu yanıtlar."""
    rng = np.random.default_rng(seed)
    out = {}
    for c in port.columns:
        if c == base:
            continue
        d = (port[c] - port[base]).dropna().values
        n = len(d)
        if n < 24:
            continue
        starts = rng.integers(0, n - block, size=(n_boot, n // block + 1))
        idx = (starts[:, :, None] + np.arange(block)).reshape(n_boot, -1)[:, :n]
        means = d[idx].mean(axis=1)
        out[c] = {"yillik_fark": float(d.mean() * 12), "olasilik_daha_iyi": float((means > 0).mean()),
                  "alt": float(np.quantile(means, 0.05) * 12), "ust": float(np.quantile(means, 0.95) * 12)}
    return pd.DataFrame(out).T


def current_recommendations(rets, macro, models, profile, bt: dict | None = None):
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
            if bt is not None:
                mem = [x.name for x in m.members]
                mret = bt["returns"][mem]
                w, info = smart_weights({n: out[n]["weights"] for n in mem}, mret, rets["TL"], profile)
                out[SMART] = {"weights": w, "info": info, "kind": "ML",
                              "desc": "Modelleri son 3 yıldaki başarılarına göre ağırlıklandırır; modeller ayrıştığında TL payını artırır."}
    return t, out
