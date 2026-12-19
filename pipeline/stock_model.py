"""Hisse sinyal modeli.

Soru: "Bu hisse önümüzdeki h ayda, kolay alternatiflerin EN İYİSİNDEN (endeks veya TL faizi)
daha fazla kazandırır mı?"  -> olasılık (0-1)

- Her ay sonu, her hisse için fiyat (ve isteğe bağlı haber) göstergeleri hesaplanır.
- Hedef: h ay sonraki TL getirisi > max(endeksin TL getirisi, TL faiz getirisi)
- Walk-forward test: her test yılı için model sadece o yıldan ÖNCE sonucu belli olan verilerle eğitilir.
- Kalibrasyon: test tahminlerinden öğrenilen izotonik eşleme, olasılıkları dürüst hale getirir.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score

PRICE_FEATS = ["r1w", "r1", "r3", "r6", "r12", "rel3", "rel6", "rel12", "vol3", "vol_ratio", "rsi14", "ma50", "ma200",
               "dd1y", "volu_ratio", "beta", "mkt_r3", "mkt_vol3", "fx_r3"]
NEWS_FEATS = ["tone1", "tone_chg", "attn", "sent_mean", "sent_neg", "mkt_tone1"]
TEST_START_YEAR = 2019


# ----------------------------------------------------------------------------
# Göstergeler
# ----------------------------------------------------------------------------
def _rsi(px: pd.Series, n: int = 14) -> pd.Series:
    d = px.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn.replace(0, np.nan))


def build_panel(close: pd.DataFrame, volume: pd.DataFrame, index: pd.Series, fx: pd.Series | None,
                tl_rate_annual: pd.Series | None, news: pd.DataFrame | None, market_tone: pd.Series | None,
                horizons: dict[str, int], freq: str = "ME") -> pd.DataFrame:
    """Uzun formatta (tarih, hisse) paneli: göstergeler + her ufuk için hedef ve fazla getiri.
    horizons: {"1a": 21, ...} işlem günü cinsinden. freq: "ME" (ay sonu) ya da "W-FRI" (hafta sonu) örnekleme."""
    close = close.sort_index().ffill(limit=5)
    index = index.reindex(close.index).ffill()
    fxs = fx.reindex(close.index).ffill() if fx is not None else pd.Series(1.0, index=close.index)
    me = close.resample(freq).last().index
    me = me[me < close.index[-1]].append(pd.DatetimeIndex([close.index[-1]]))  # son satır = bugün
    ret = close.pct_change(fill_method=None)
    iret = index.pct_change(fill_method=None)

    # TL faiz getirisi (günlük birikim)
    if tl_rate_annual is not None and len(tl_rate_annual.dropna()):
        r_ann = tl_rate_annual.reindex(close.index, method="ffill").bfill()
        tl_lvl = (1 + r_ann) ** (1 / 252)
        tl_lvl = tl_lvl.cumprod()
    else:
        tl_lvl = None

    mkt_r3 = index.pct_change(63, fill_method=None)
    mkt_vol3 = iret.rolling(63).std() * np.sqrt(252)
    fx_r3 = fxs.pct_change(63, fill_method=None)
    idx_tl = index * fxs

    rows = []
    for t in close.columns:
        p = close[t]
        if p.dropna().shape[0] < 300:
            continue
        r = ret[t]
        f = pd.DataFrame(index=close.index)
        for k, n in [("r1w", 5), ("r1", 21), ("r3", 63), ("r6", 126), ("r12", 252)]:
            f[k] = p.pct_change(n, fill_method=None)
        for k, n in [("rel3", 63), ("rel6", 126), ("rel12", 252)]:
            f[k] = p.pct_change(n, fill_method=None) - index.pct_change(n, fill_method=None)
        f["vol3"] = r.rolling(63).std() * np.sqrt(252)
        f["vol_ratio"] = r.rolling(21).std() / r.rolling(126).std()
        f["rsi14"] = _rsi(p)
        f["ma50"] = p / p.rolling(50).mean() - 1
        f["ma200"] = p / p.rolling(200).mean() - 1
        f["dd1y"] = p / p.rolling(252, min_periods=120).max() - 1
        if t in volume:
            v = volume[t].replace(0, np.nan)
            f["volu_ratio"] = v.rolling(20).mean() / v.rolling(120).mean()
        else:
            f["volu_ratio"] = np.nan
        cov = r.rolling(252, min_periods=120).cov(iret)
        f["beta"] = cov / iret.rolling(252, min_periods=120).var()
        f["mkt_r3"], f["mkt_vol3"], f["fx_r3"] = mkt_r3, mkt_vol3, fx_r3
        # hedefler: TL bazında gelecek getiriler (günlük seride hesaplanıp örnekleme tarihlerine taşınır)
        p_tl = p * fxs
        for h, n in horizons.items():
            fut = p_tl.shift(-n) / p_tl - 1
            ifut = idx_tl.shift(-n) / idx_tl - 1
            hurdle = ifut if tl_lvl is None else np.maximum(ifut, tl_lvl.shift(-n) / tl_lvl - 1)
            f[f"ex{h}"] = fut - hurdle
            f[f"y{h}"] = np.where(fut.isna() | hurdle.isna(), np.nan, (fut > hurdle).astype(float))
        f = f.reindex(me, method="ffill")
        f.loc[f.index[-1], [c for c in f.columns if c.startswith(("ex", "y"))]] = np.nan  # bugünün sonucu bilinmiyor
        f["ticker"] = t
        rows.append(f)
    panel = pd.concat(rows)
    panel.index.name = "date"
    panel = panel.reset_index()

    # haber göstergeleri (yoksa boş kalır; model boş değerlerle çalışabilir)
    company = ["tone1", "tone_chg", "attn", "sent_mean", "sent_neg"]
    if news is not None and not news.empty:
        n = news.copy().sort_values(["ticker", "month"])
        for c in ["tone", "articles", "sent_mean", "sent_neg"]:
            if c not in n:
                n[c] = np.nan
        prev = lambda s: s.rolling(6, min_periods=3).mean().shift(1)  # noqa: E731
        n["tone1"] = n["tone"]
        n["tone_chg"] = n["tone"] - n.groupby("ticker")["tone"].transform(prev)
        n["attn"] = n["articles"] / n.groupby("ticker")["articles"].transform(prev)
        n["per"] = pd.to_datetime(n["month"]).dt.to_period("M")
        lag = 0 if freq == "ME" else 1  # haftalık örneklemede ayın tamamını görmemek için önceki ayın haberi
        panel["per"] = panel["date"].dt.to_period("M") - lag
        panel = panel.merge(n[["ticker", "per"] + company], on=["ticker", "per"], how="left").drop(columns="per")
    else:
        for c in company:
            panel[c] = np.nan
    if market_tone is not None and len(market_tone):
        mt = market_tone.rename("mkt_tone1").to_frame()
        mt["per"] = pd.to_datetime(mt.index).to_period("M")
        mt = mt.groupby("per")["mkt_tone1"].mean().reset_index()
        panel["per"] = panel["date"].dt.to_period("M") - (0 if freq == "ME" else 1)
        panel = panel.merge(mt, on="per", how="left").drop(columns="per")
    else:
        panel["mkt_tone1"] = np.nan
    return panel


# ----------------------------------------------------------------------------
# Eğitim, test, kalibrasyon
# ----------------------------------------------------------------------------
def _model():
    return HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, max_iter=200, min_samples_leaf=60,
                                          l2_regularization=1.0, random_state=0)


def usable(df: pd.DataFrame, feats: list[str]) -> list[str]:
    """Eğitim verisinde neredeyse hiç dolu olmayan ya da sabit kalan göstergeleri çıkar."""
    return [c for c in feats if df[c].notna().mean() >= 0.05 and df[c].nunique(dropna=True) > 2]


def walk_forward(panel: pd.DataFrame, h: str, feats: list[str], days: int) -> pd.DataFrame:
    """Test yılları boyunca örneklem dışı tahminler (her satırda gerçek sonuç ve fazla getiri)."""
    y, ex = f"y{h}", f"ex{h}"
    lab = panel.dropna(subset=[y])
    out = []
    last_year = lab["date"].dt.year.max()
    for Y in range(TEST_START_YEAR, last_year + 1):
        cut = pd.Timestamp(f"{Y}-01-01")
        # gömme (embargo): hedef penceresi test yılına taşan eğitim satırlarını at
        tr = lab[lab["date"] + pd.Timedelta(days=int(days * 1.5) + 3) < cut]
        te = lab[lab["date"].dt.year == Y]
        if len(tr) < 500 or te.empty or tr[y].nunique() < 2:
            continue
        fs = usable(tr, feats)
        m = _model().fit(tr[fs], tr[y])
        out.append(te[["date", "ticker", y, ex]].assign(p_raw=m.predict_proba(te[fs])[:, 1]))
    if not out:
        return pd.DataFrame(columns=["date", "ticker", "y", "ex", "p_raw"])
    return pd.concat(out).rename(columns={y: "y", ex: "ex"})


class Calibrator:
    """Platt ölçekleme: ham olasılığın logit'ine lojistik eğri uydurur. Basamaksız, düzgün olasılıklar verir."""

    def fit(self, p, y):
        self.m = LogisticRegression(C=1.0).fit(self._x(p), y)
        return self

    @staticmethod
    def _x(p):
        p = np.clip(np.asarray(p, dtype=float), 1e-4, 1 - 1e-4)
        return np.log(p / (1 - p)).reshape(-1, 1)

    def predict(self, p):
        return self.m.predict_proba(self._x(p))[:, 1]


def evaluate(oos: pd.DataFrame) -> tuple[dict, Calibrator | None, pd.DataFrame]:
    if oos.empty or oos["y"].nunique() < 2:
        return {}, None, pd.DataFrame()
    iso = Calibrator().fit(oos["p_raw"], oos["y"])
    oos = oos.assign(p=iso.predict(oos["p_raw"]))
    # aylık kesitte en yüksek %20 ve en düşük %20
    oos["q"] = oos.groupby("date")["p_raw"].transform(lambda s: pd.qcut(s.rank(method="first"), 5, labels=False) if len(s) >= 5 else np.nan)
    top, bot = oos[oos.q == 4], oos[oos.q == 0]
    # kesitsel ölçüler: aynı tarihte hisseleri birbirinden ayırabiliyor mu? (piyasa zamanlamasından bağımsız)
    def _auc(g):
        return roc_auc_score(g["y"], g["p_raw"]) if g["y"].nunique() == 2 and len(g) >= 10 else np.nan
    per_date_auc = oos.groupby("date").apply(_auc).dropna()
    ic = oos.groupby("date").apply(lambda g: g["p_raw"].corr(g["ex"], method="spearman") if len(g) >= 10 else np.nan).dropna()
    metrics = {
        "auc_kesit": float(per_date_auc.mean()) if len(per_date_auc) else np.nan,
        "ic": float(ic.mean()) if len(ic) else np.nan,
        "ic_pozitif_oran": float((ic > 0).mean()) if len(ic) else np.nan,
        "n": int(len(oos)),
        "temel_oran": float(oos["y"].mean()),
        "auc": float(roc_auc_score(oos["y"], oos["p_raw"])),
        "brier": float(brier_score_loss(oos["y"], oos["p"])),
        "brier_temel": float(brier_score_loss(oos["y"], np.full(len(oos), oos["y"].mean()))),
        "ust20_basari": float(top["y"].mean()) if len(top) else np.nan,
        "alt20_basari": float(bot["y"].mean()) if len(bot) else np.nan,
        "ust20_fazla_getiri": float(top["ex"].median()) if len(top) else np.nan,
        "alt20_fazla_getiri": float(bot["ex"].median()) if len(bot) else np.nan,
    }
    # kalibrasyon tablosu: model şu olasılığı verdiğinde gerçekte ne oldu?
    bins = pd.cut(oos["p"], [0, .2, .3, .4, .5, .6, .7, 1.0])
    calib = oos.groupby(bins, observed=True).agg(tahmin=("p", "mean"), gerceklesen=("y", "mean"),
                                                 ort_fazla_getiri=("ex", "median"), adet=("y", "size")).reset_index(drop=True)
    return metrics, iso, calib


def fit_final(panel: pd.DataFrame, h: str, feats: list[str]):
    lab = panel.dropna(subset=[f"y{h}"])
    fs = usable(lab, feats)
    return _model().fit(lab[fs], lab[f"y{h}"]), fs


def expected_excess(calib: pd.DataFrame, p: np.ndarray) -> np.ndarray:
    if calib.empty:
        return np.full(len(p), np.nan)
    c = calib.sort_values("tahmin")
    return np.interp(p, c["tahmin"], c["ort_fazla_getiri"])


def risk_table(close: pd.DataFrame, fx: pd.Series | None, horizons: dict[str, int]) -> pd.DataFrame:
    """Güncel risk ölçüleri: oynaklık, ufka göre kötü senaryo (%5), 1 yıllık en büyük düşüş."""
    fxs = fx.reindex(close.index).ffill() if fx is not None else pd.Series(1.0, index=close.index)
    tl = close.mul(fxs, axis=0)
    rows = {}
    for t in close.columns:
        p, ptl = close[t].dropna(), tl[t].dropna()
        if len(p) < 260:
            continue
        r = p.pct_change().tail(252)
        d = {"oynaklik": float(r.std() * np.sqrt(252)), "gunluk_oyn": float(r.std()),
             "dusus_1y": float((p.tail(252) / p.tail(252).cummax() - 1).min()),
             "fiyat": float(p.iloc[-1])}
        hist = ptl.tail(252 * 6)
        for h, n in horizons.items():
            rr = hist.pct_change(n).dropna()
            d[f"kotu{h}"] = float(rr.quantile(0.05)) if len(rr) > 30 else np.nan
        rows[t] = d
    df = pd.DataFrame(rows).T
    df["oynaklik_yuzdelik"] = df["oynaklik"].rank(pct=True)
    return df
