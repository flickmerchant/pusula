"""İnternet olmadan veri hattını uçtan uca dener: fiyatlar, GDELT ve duygu modeli sahte verilerle değiştirilir.
Kullanım: python tests/sentetik_hat.py   (sonuçlar geçici bir klasöre yazılır)
"""
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pipeline import gdelt, run_daily, sentiment  # noqa: E402
from pipeline.universe import MARKETS  # noqa: E402

rng = np.random.default_rng(1)
tmp = Path(tempfile.mkdtemp())
run_daily.DATA = tmp


def fake_prices(market):
    m = MARKETS[market]
    syms = [t for t, _, _ in m["stocks"]][:30] + [m["index"]] + ([m["fx"]] if m["fx"] else [])
    idx = pd.bdate_range("2012-01-02", "2026-12-18")
    mk = rng.normal(0.0006, 0.012, len(idx))
    cl, vo = {}, {}
    for s in syms:
        beta = rng.uniform(0.6, 1.5)
        alpha = rng.normal(0, 0.0003)
        r = alpha + beta * mk + rng.normal(0, 0.018, len(idx))
        cl[s] = 50 * np.exp(np.cumsum(r))
        vo[s] = rng.lognormal(12, 0.5, len(idx))
    cl[m["index"]] = 1000 * np.exp(np.cumsum(mk))
    if m["fx"]:
        cl[m["fx"]] = 2 * np.exp(np.cumsum(rng.normal(0.0012, 0.006, len(idx))))
    return pd.DataFrame(cl, index=idx), pd.DataFrame(vo, index=idx)


def fake_tone(q, start, end):
    ix = pd.date_range(start, end, freq="ME")
    return pd.DataFrame({"tone": rng.normal(-1, 1, len(ix)), "articles": rng.poisson(50, len(ix)).astype(float)}, index=ix)


def fake_articles(q, start, end, max_records=250):
    n = 5
    return pd.DataFrame({"date": pd.to_datetime(rng.integers(pd.Timestamp(start).value, pd.Timestamp(end).value, n)),
                         "title": [f"haber {i}" for i in range(n)], "url": "", "domain": "x", "language": "English"})


run_daily.download_prices.__wrapped__ = None
orig = run_daily.download_prices
run_daily.download_prices = run_daily.step("fiyatlar")(fake_prices)
gdelt.tone_and_volume = fake_tone
gdelt.articles = fake_articles
sentiment.score_titles = lambda df, **k: pd.Series(rng.uniform(-1, 1, len(df)), index=df.index)
run_daily.tl_rate = lambda: pd.Series(0.4, index=pd.date_range("2011-01-31", "2026-12-31", freq="ME"))

run_daily.main()
print(sorted(p.name for p in tmp.iterdir()))
for mk in MARKETS:
    ev = pd.read_parquet(tmp / f"eval_{mk}.parquet")
    print(ev[["piyasa", "ufuk", "varyant", "n", "temel_oran", "auc", "ust20_basari", "alt20_basari"]].round(3))
    sg = pd.read_parquet(tmp / f"signals_{mk}.parquet")
    print(sg.groupby(["ufuk", "varyant"]).olasilik.describe()[["count", "mean", "min", "max"]].round(3))
print("ÇIKTI:", tmp)
