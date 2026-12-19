"""Dağılım modelleri.

Her model aynı soruyu yanıtlar: "Bugünün verisine bakarak, önümüzdeki 3 ay için paranın
yüzde kaçı hangi varlıkta durmalı?"  Modeller yalnızca karar tarihine kadarki veriyi görür
(geleceği görmemesi = 'look-ahead bias' olmaması, geçmiş testinin dürüst olması için şart).
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.mixture import GaussianMixture
from sklearn.preprocessing import StandardScaler

from . import config

ASSETS = list(config.ASSETS)
RISKY = [a for a in ASSETS if a != "TL"]
H = config.REBALANCE_MONTHS


# ----------------------------------------------------------------------------
# Özellikler (features)
# ----------------------------------------------------------------------------
def make_features(rets: pd.DataFrame, macro: pd.DataFrame) -> pd.DataFrame:
    """Uzun formatta (tarih, varlık) satırları: geçmiş verilerden üretilmiş sinyaller + hedef."""
    lr = np.log1p(rets)
    tl = lr["TL"]
    infl = macro["ENFLASYON"].reindex(rets.index).ffill()
    rows = []
    for a in RISKY:
        ex = lr[a] - tl
        f = pd.DataFrame(index=rets.index)
        f["mom3"] = ex.rolling(3).sum()
        f["mom6"] = ex.rolling(6).sum()
        f["mom12"] = ex.rolling(12).sum()
        f["vol6"] = lr[a].rolling(6).std() * np.sqrt(12)
        lvl = lr[a].cumsum()
        f["dd12"] = lvl - lvl.rolling(12).max()
        f["infl3"] = infl.rolling(3).mean() * 12
        f["real_rate"] = (np.expm1(tl) * 12) - f["infl3"]
        f["usd_mom3"] = lr["USD"].rolling(3).sum()
        f["bist_vol6"] = lr["BIST"].rolling(6).std() * np.sqrt(12)
        f["target"] = ex.rolling(H).sum().shift(-H)  # sonraki 3 ayın TL'ye göre fazla getirisi
        f["asset"] = a
        rows.append(f)
    out = pd.concat(rows)
    out.index.name = "date"
    return out.reset_index()


FEATS = ["mom3", "mom6", "mom12", "vol6", "dd12", "infl3", "real_rate", "usd_mom3", "bist_vol6"]


# ----------------------------------------------------------------------------
# Ağırlık kısıtları (risk profili)
# ----------------------------------------------------------------------------
def constrain(scores: dict[str, float], profile: str) -> dict[str, float]:
    """Pozitif skorları ağırlığa çevirir; risk profiline göre sınırlar, kalan TL'ye gider."""
    p = config.RISK_PROFILES[profile]
    budget = 1 - p["min_tl"]
    s = {a: max(0.0, float(scores.get(a, 0.0))) for a in RISKY}
    tot = sum(s.values())
    w = {a: 0.0 for a in ASSETS}
    if tot > 0:
        raw = {a: budget * v / tot for a, v in s.items()}
        # sınırı aşanları kırp, artanı sınırın altındakilere dağıt (birkaç tur)
        for _ in range(5):
            over = {a: v - p["max_weight"] for a, v in raw.items() if v > p["max_weight"]}
            if not over:
                break
            extra = sum(over.values())
            for a in over:
                raw[a] = p["max_weight"]
            free = {a: v for a, v in raw.items() if v < p["max_weight"] and s[a] > 0}
            ft = sum(free.values())
            if ft <= 0:
                break
            for a, v in free.items():
                raw[a] += extra * v / ft
        w.update({a: min(v, p["max_weight"]) for a, v in raw.items()})
    w["TL"] = 1 - sum(w[a] for a in RISKY)
    return w


# ----------------------------------------------------------------------------
# Modeller
# ----------------------------------------------------------------------------
class Model:
    name = "model"
    kind = "kural"
    desc = ""

    def weights(self, t: pd.Timestamp, rets: pd.DataFrame, feats: pd.DataFrame, profile: str) -> tuple[dict, dict]:
        """(ağırlıklar, açıklama bilgisi) döndürür."""
        raise NotImplementedError


class AllTL(Model):
    name, kind = "Hepsi TL (kıyas)", "kıyas"
    desc = "Tüm para para piyasası/mevduat getirisinde. Yenilmesi gereken en temel çizgi."

    def weights(self, t, rets, feats, profile):
        return {a: (1.0 if a == "TL" else 0.0) for a in ASSETS}, {}


class Equal(Model):
    name, kind = "Eşit dağılım (kıyas)", "kıyas"
    desc = "Her varlığa eşit pay; hiçbir tahmin yapmaz."

    def weights(self, t, rets, feats, profile):
        return constrain({a: 1.0 for a in RISKY}, profile), {}


class Momentum(Model):
    name, kind = "Momentum", "kural"
    desc = "Son 6-12 ayda TL'yi geçen varlıklara, oynaklığına göre ölçülü pay verir."

    def weights(self, t, rets, feats, profile):
        f = feats[feats.date == t].set_index("asset")
        sc = {a: max(0.0, 0.5 * f.loc[a, "mom6"] + 0.5 * f.loc[a, "mom12"]) / max(f.loc[a, "vol6"], 0.05) for a in RISKY}
        return constrain(sc, profile), {"momentum_12a": f["mom12"].to_dict()}


class RiskParity(Model):
    name, kind = "Risk paritesi", "kural"
    desc = "Daha az oynak varlığa daha çok pay; her varlık portföy riskine benzer katkı yapar."

    def weights(self, t, rets, feats, profile):
        vol = rets.loc[:t, RISKY].tail(12).std()
        return constrain({a: 1 / max(vol[a], 1e-3) for a in RISKY}, profile), {"oynaklik": vol.to_dict()}


class _MLBase(Model):
    kind = "ML"

    def _make(self):
        raise NotImplementedError

    def weights(self, t, rets, feats, profile):
        # Eğitim: hedefi t tarihinde zaten bilinen satırlar (t-H ve öncesi)
        cutoff = rets.index[rets.index.get_loc(t) - H]
        train = feats[(feats.date <= cutoff)].dropna(subset=FEATS + ["target"])
        now = feats[feats.date == t].dropna(subset=FEATS).set_index("asset")
        if len(train) < 60 or now.empty:
            return constrain({a: 1.0 for a in RISKY}, profile), {}
        X = pd.get_dummies(train[FEATS + ["asset"]], columns=["asset"], dtype=float)
        Xn = pd.get_dummies(now[FEATS].assign(asset=now.index), columns=["asset"], dtype=float).reindex(columns=X.columns, fill_value=0)
        m = self._make()
        m.fit(X, train["target"])
        pred = pd.Series(m.predict(Xn), index=now.index)
        sc = {a: max(0.0, pred.get(a, 0.0)) / max(now.loc[a, "vol6"], 0.05) for a in RISKY if a in now.index}
        return constrain(sc, profile), {"tahmin_3a_fazla_getiri": pred.to_dict()}


class GBM(_MLBase):
    name = "Gradient Boosting (ML)"
    desc = "Karar ağaçlarını art arda düzelterek önümüzdeki 3 ayın TL'ye göre fazla getirisini tahmin eder."

    def _make(self):
        return HistGradientBoostingRegressor(max_depth=3, learning_rate=0.05, max_iter=150, min_samples_leaf=20, random_state=0)


class RF(_MLBase):
    name = "Random Forest (ML)"
    desc = "Yüzlerce bağımsız karar ağacının ortalamasıyla aynı tahmini yapar; aşırı uyuma daha dayanıklıdır."

    def _make(self):
        return RandomForestRegressor(n_estimators=150, max_depth=4, min_samples_leaf=10, random_state=0, n_jobs=-1)


class Regime(Model):
    name, kind = "Piyasa rejimi (ML)", "ML"
    desc = "Piyasayı 3 'hava durumuna' ayırır (sakin / stresli / kur şoku) ve geçmişte o rejimde iyi giden varlıklara ağırlık verir."
    N = 3

    def weights(self, t, rets, feats, profile):
        lr = np.log1p(rets.loc[:t])
        X = pd.DataFrame({
            "bist3": lr["BIST"].rolling(3).sum(), "usd3": lr["USD"].rolling(3).sum(),
            "gold3": lr["ALTIN"].rolling(3).sum(), "vol": lr["BIST"].rolling(6).std(),
        }).dropna()
        if len(X) < 36:
            return constrain({a: 1.0 for a in RISKY}, profile), {}
        sc = StandardScaler().fit(X)
        gm = GaussianMixture(self.N, covariance_type="full", random_state=0, n_init=3).fit(sc.transform(X))
        states = pd.Series(gm.predict(sc.transform(X)), index=X.index)
        post_now = gm.predict_proba(sc.transform(X.iloc[[-1]]))[0]
        cutoff = rets.index[rets.index.get_loc(t) - H]
        tgt = feats[feats.date <= cutoff].pivot(index="date", columns="asset", values="target")
        joined = tgt.join(states.rename("s"), how="inner").dropna()
        exp = {}
        for a in RISKY:
            means = joined.groupby("s")[a].mean().reindex(range(self.N)).fillna(0)
            exp[a] = float(np.dot(post_now, means.values))
        vol = rets.loc[:t, RISKY].tail(12).std() * np.sqrt(12)
        scores = {a: max(0.0, exp[a]) / max(vol[a], 0.05) for a in RISKY}
        # rejimi insan diline çevir
        cur = int(np.argmax(post_now))
        c = X.assign(s=states).groupby("s").mean().loc[cur]
        label = "Kur şoku" if c["usd3"] > X["usd3"].quantile(0.7) else ("Stresli / oynak" if c["vol"] > X["vol"].median() else "Sakin")
        return constrain(scores, profile), {"rejim": label, "rejim_olasiligi": float(post_now.max()), "beklenen_fazla_getiri": exp}


class Ensemble(Model):
    name, kind = "Ensemble (ortak karar)", "ML"
    desc = "Momentum, risk paritesi, iki ML modeli ve rejim modelinin ağırlıklarının ortalaması."

    def __init__(self, members):
        self.members = members

    def weights(self, t, rets, feats, profile):
        ws = [m.weights(t, rets, feats, profile)[0] for m in self.members]
        return {a: float(np.mean([w[a] for w in ws])) for a in ASSETS}, {}


def all_models() -> list[Model]:
    core = [Momentum(), RiskParity(), GBM(), RF(), Regime()]
    return [AllTL(), Equal(), *core, Ensemble(core)]
