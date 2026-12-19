"""İşlem döngüsü modeli (üçlü bariyer).

Her hafta sonu, her hisse için olası bir alım düşünülür. Hissenin ENDEKSE GÖRE getirisi izlenir:
  - üst bariyer: +b  → "yükseliş önce"  (fırsat gerçekleşti)
  - alt bariyer: -b  → "düşüş önce"     (zarar durdur gerçekleşti)
  - süre sınırı (1/3/6 ay) dolarsa → "süre doldu"
b = ufuk süresindeki 1 standart sapmalık göreli hareket (sabit kural, sonuçlara bakılarak AYARLANMAZ).

Model iki olasılık tahmin eder: P(yükseliş önce), P(düşüş önce). Fark = "avantaj".
Strateji testi: her ay en güçlü 4 hisse alınır; her hafta radar kontrol edilir (P(düşüş) > P(yükseliş) → çık),
her gün göreli stop kontrol edilir; süre dolunca çıkılır; her alım ve satışta %0,2 maliyet.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .stock_model import Calibrator, _model, usable

TB_HORIZONS = {"1a": 21, "3a": 63, "6a": 126}
TEST_START_YEAR = 2019
COST = 0.002
SLOTS = 4
RED = -0.03  # radar kırmızı eşiği: göreli avantaj bunun altına inerse çık (sabit, optimize edilmez)


def adj_edge(pu, pdn, base_up, base_dn):
    """Genel oranlara göre düzeltilmiş avantaj: (P(yükseliş)-temel) - (P(düşüş)-temel)."""
    return (pu - base_up) - (pdn - base_dn)


# ----------------------------------------------------------------------------
# Etiketler
# ----------------------------------------------------------------------------
def barrier_labels(close: pd.DataFrame, index: pd.Series, dates: pd.DatetimeIndex, horizons=TB_HORIZONS) -> pd.DataFrame:
    """(tarih, hisse) için her ufukta: etiket (1 yükseliş, -1 düşüş, 0 süre), bariyer genişliği, çıkış günü, göreli getiri."""
    close = close.ffill(limit=5)  # tatil / eksik son satır nedeniyle bugünün bariyeri boş kalmasın
    idx = index.reindex(close.index).ffill()
    pos = close.index.get_indexer(dates, method="ffill")
    rows = []
    for t in close.columns:
        rel = np.log(close[t]) - np.log(idx)
        sd = rel.diff().rolling(63, min_periods=40).std().to_numpy()
        r = rel.to_numpy()
        N = len(r)
        for d, i in zip(dates, pos):
            if i < 0 or np.isnan(r[i]) or np.isnan(sd[i]):
                continue
            rec = {"date": d, "ticker": t}
            for h, n in horizons.items():
                b = sd[i] * np.sqrt(n)
                rec[f"b_{h}"] = b
                if i + n >= N:  # sonuç henüz belli değil
                    rec[f"lab_{h}"] = np.nan
                    continue
                path = r[i + 1:i + n + 1] - r[i]
                up = np.flatnonzero(path >= b)
                dn = np.flatnonzero(path <= -b)
                fu = up[0] if len(up) else n + 1
                fd = dn[0] if len(dn) else n + 1
                if fu <= n and fu < fd:
                    lab, k = 1, fu
                elif fd <= n and fd < fu:
                    lab, k = -1, fd
                else:
                    lab, k = 0, n - 1
                rec[f"lab_{h}"] = lab
                rec[f"days_{h}"] = k + 1
                rec[f"relret_{h}"] = path[k] if not np.isnan(path[k]) else np.nan
            rows.append(rec)
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------
# Eğitim ve değerlendirme
# ----------------------------------------------------------------------------
def walk_forward(panel: pd.DataFrame, h: str, feats: list[str], days: int) -> pd.DataFrame:
    lab = panel.dropna(subset=[f"lab_{h}"])
    out = []
    for Y in range(TEST_START_YEAR, lab["date"].dt.year.max() + 1):
        cut = pd.Timestamp(f"{Y}-01-01")
        tr = lab[lab["date"] + pd.Timedelta(days=int(days * 1.5) + 3) < cut]
        te = panel[panel["date"].dt.year == Y]  # sonucu belli olmayanlar dahil: strateji testi için
        if len(tr) < 1000 or te.empty:
            continue
        fs = usable(tr, feats)
        pu = _model().fit(tr[fs], (tr[f"lab_{h}"] == 1).astype(int))
        pdn = _model().fit(tr[fs], (tr[f"lab_{h}"] == -1).astype(int))
        out.append(te[["date", "ticker", f"lab_{h}", f"relret_{h}", f"b_{h}"]].assign(
            pu_raw=pu.predict_proba(te[fs])[:, 1], pd_raw=pdn.predict_proba(te[fs])[:, 1]))
    if not out:
        return pd.DataFrame()
    return pd.concat(out).rename(columns={f"lab_{h}": "lab", f"relret_{h}": "relret", f"b_{h}": "b"})


def evaluate(oos: pd.DataFrame):
    from sklearn.metrics import roc_auc_score

    lab = oos.dropna(subset=["lab"])
    if lab.empty or lab["lab"].nunique() < 3:
        return {}, None, None, lab
    cu = Calibrator().fit(lab["pu_raw"], (lab["lab"] == 1).astype(int))
    cd = Calibrator().fit(lab["pd_raw"], (lab["lab"] == -1).astype(int))
    lab = lab.assign(pu=cu.predict(lab["pu_raw"]), pdn=cd.predict(lab["pd_raw"]))
    lab["edge"] = adj_edge(lab["pu"], lab["pdn"], (lab["lab"] == 1).mean(), (lab["lab"] == -1).mean())

    def kesit(col, cls):
        def f(g):
            y = (g["lab"] == cls).astype(int)
            return roc_auc_score(y, g[col]) if y.nunique() == 2 and len(g) >= 10 else np.nan
        v = lab.groupby("date").apply(f).dropna()
        return float(v.mean()) if len(v) else np.nan

    lab["q"] = lab.groupby("date")["edge"].transform(
        lambda s: pd.qcut(s.rank(method="first"), 5, labels=False) if len(s) >= 5 else np.nan)
    top, bot = lab[lab.q == 4], lab[lab.q == 0]
    m = {
        "n": int(len(lab)),
        "temel_yukselis": float((lab["lab"] == 1).mean()), "temel_dusus": float((lab["lab"] == -1).mean()),
        "kesit_auc_yukselis": kesit("pu", 1), "kesit_auc_dusus": kesit("pdn", -1),
        "ust20_yukselis": float((top["lab"] == 1).mean()), "ust20_dusus": float((top["lab"] == -1).mean()),
        "alt20_yukselis": float((bot["lab"] == 1).mean()), "alt20_dusus": float((bot["lab"] == -1).mean()),
        "ust20_goreli_getiri": float(top["relret"].mean()), "alt20_goreli_getiri": float(bot["relret"].mean()),
    }
    return m, cu, cd, lab


def fit_final(panel: pd.DataFrame, h: str, feats: list[str]):
    lab = panel.dropna(subset=[f"lab_{h}"])
    fs = usable(lab, feats)
    pu = _model().fit(lab[fs], (lab[f"lab_{h}"] == 1).astype(int))
    pdn = _model().fit(lab[fs], (lab[f"lab_{h}"] == -1).astype(int))
    return pu, pdn, fs


# ----------------------------------------------------------------------------
# Strateji testi
# ----------------------------------------------------------------------------
def simulate(oos: pd.DataFrame, cu, cd, P: pd.DataFrame, I: pd.Series, tl_daily: pd.Series | None,
             n_days: int, base_up: float, base_dn: float, slots: int = SLOTS, cost: float = COST, allowed: set | None = None):
    """P: hisselerin günlük TL fiyatları, I: endeksin TL fiyatı. Örneklem dışı tahminlerle gerçekçi alım-satım."""
    o = oos.copy()
    o["pu"], o["pdn"] = cu.predict(o["pu_raw"]), cd.predict(o["pd_raw"])
    o["edge"] = adj_edge(o["pu"], o["pdn"], base_up, base_dn)
    if allowed is not None:
        o = o[o["ticker"].isin(allowed)]
    pred = {d: g.set_index("ticker") for d, g in o.groupby("date")}
    wdates = sorted(pred)
    if not wdates:
        return pd.Series(dtype=float), pd.DataFrame(), {}
    rebal = set(wdates[::4])
    days = P.index[(P.index >= wdates[0]) & (P.index <= P.index[-1])]
    tl = (tl_daily.reindex(days).ffill().fillna(0) if tl_daily is not None else pd.Series(0.0, index=days))
    relI = np.log(I.reindex(P.index).ffill())
    val = np.full(slots, 1.0 / slots)
    pos = [None] * slots
    eq, trades = [], []
    wpos = {d: P.index.get_indexer([d], method="ffill")[0] for d in wdates}
    wd_by_day = {P.index[i]: d for d, i in wpos.items()}
    prev = None
    for day in days:
        for k in range(slots):
            p = pos[k]
            if p is None:
                val[k] *= (1 + tl.loc[day]) if prev is not None else 1
                continue
            px = P.at[day, p["t"]]
            if np.isnan(px):
                continue
            val[k] *= px / p["last"]
            p["last"] = px
            p["max"] = max(p["max"], px)
            p["held"] += 1
            rel = np.log(px) - relI.loc[day] - p["rel0"]
            reason = "stop" if rel <= -p["b"] else ("süre" if p["held"] >= n_days else None)
            if reason:
                val[k] *= (1 - cost)
                trades.append({**{x: p[x] for x in ("t", "d0", "px0", "max")}, "d1": day, "px1": px, "neden": reason})
                pos[k] = None
        wd = wd_by_day.get(day)
        if wd is not None:
            g = pred[wd]
            for k in range(slots):  # radar: düşüş olasılığı yükselişi geçtiyse çık
                p = pos[k]
                if p is not None and p["t"] in g.index and g.at[p["t"], "edge"] < RED:
                    px = P.at[day, p["t"]]
                    val[k] *= (1 - cost)
                    trades.append({**{x: p[x] for x in ("t", "d0", "px0", "max")}, "d1": day, "px1": px, "neden": "radar"})
                    pos[k] = None
            if wd in rebal:
                held = {p["t"] for p in pos if p is not None}
                cand = g[(g["edge"] > 0) & (~g.index.isin(held))].sort_values("edge", ascending=False)
                ci = iter(cand.index)
                for k in range(slots):
                    if pos[k] is None:
                        t = next(ci, None)
                        if t is None:
                            break
                        px = P.at[day, t]
                        if np.isnan(px):
                            continue
                        val[k] *= (1 - cost)
                        pos[k] = {"t": t, "d0": day, "px0": px, "last": px, "max": px, "held": 0,
                                  "rel0": np.log(px) - relI.loc[day], "b": float(g.at[t, "b"])}
        eq.append((day, val.sum()))
        prev = day
    equity = pd.Series(dict(eq))
    tr = pd.DataFrame(trades)
    if not tr.empty:
        tr["getiri"] = tr["px1"] / tr["px0"] * (1 - cost) ** 2 - 1
        tr["zirveye_yakinlik"] = tr["px1"] / tr["max"]
    yrs = (equity.index[-1] - equity.index[0]).days / 365.25
    ix = I.reindex(equity.index).ffill()
    tlv = (1 + tl).cumprod()
    dd = (equity / equity.cummax() - 1).min()
    m = {
        "yillik_strateji": float(equity.iloc[-1] ** (1 / yrs) - 1) if yrs > 0 else np.nan,
        "yillik_endeks": float((ix.iloc[-1] / ix.iloc[0]) ** (1 / yrs) - 1) if yrs > 0 else np.nan,
        "yillik_tl": float(tlv.iloc[-1] ** (1 / yrs) - 1) if yrs > 0 else np.nan,
        "en_buyuk_dusus": float(dd),
        "islem_sayisi": int(len(tr)),
        "kazanan_orani": float((tr["getiri"] > 0).mean()) if len(tr) else np.nan,
        "ort_islem_getirisi": float(tr["getiri"].mean()) if len(tr) else np.nan,
        "ort_zirveye_yakinlik": float(tr["zirveye_yakinlik"].mean()) if len(tr) else np.nan,
        "ort_tutma_gun": float((tr["d1"] - tr["d0"]).dt.days.mean()) if len(tr) else np.nan,
    }
    curve = pd.DataFrame({"Strateji": equity, "Endeks": ix / ix.iloc[0], "TL faiz": tlv})
    return curve, tr, m
