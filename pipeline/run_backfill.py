"""Geçmiş haber başlıklarını (2022'den bugüne) GDELT'ten toplayıp duygu puanlayan, kaldığı yerden devam eden iş.

GDELT makale listesi her sorguda 3 aylık pencereye baktığı için geçmişi çeyreklere bölüyoruz.
~155 şirket x ~20 çeyrek = ~3100 istek; 5 sn sınırıyla ~4,5 saat. İş, süre dolunca ilerlemeyi kaydeder;
bir sonraki çalıştırma kaldığı yerden devam eder.

Kullanım: python -m pipeline.run_backfill [dakika_siniri]
"""
from __future__ import annotations

import json
import logging
import sys
import time
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pipeline import gdelt, sentiment  # noqa: E402
from pipeline.universe import MARKETS  # noqa: E402

DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("backfill")
START = "2022-01-01"


def main():
    limit_min = float(sys.argv[1]) if len(sys.argv) > 1 else 300
    t_end = time.time() + limit_min * 60
    state_f = DATA / "backfill_state.json"
    state = json.loads(state_f.read_text()) if state_f.exists() else {"done": []}
    done = set(state["done"])
    quarters = pd.date_range(START, pd.Timestamp.today().normalize() - pd.offsets.QuarterBegin(1), freq="QS")
    jobs = [(mk, t, n, q) for mk in MARKETS for (t, n, _) in MARKETS[mk]["stocks"] for q in quarters
            if f"{mk}|{t}|{q.date()}" not in done]
    log.info("Kalan iş: %d", len(jobs))
    buf = {mk: [] for mk in MARKETS}

    def flush():
        for mk, rows in buf.items():
            if not rows:
                continue
            df = pd.concat(rows)
            df["sent"] = sentiment.score_titles(df)
            m = sentiment.monthly(df)
            f = DATA / f"sent_{mk}.parquet"
            old = pd.read_parquet(f) if f.exists() else pd.DataFrame()
            # aynı ay hem günlük işten hem geçmişten geldiyse günlük olanı koru
            new = pd.concat([m, old]).drop_duplicates(["ticker", "month"], keep="last") if not old.empty else m
            new.to_parquet(f, index=False)
            buf[mk] = []
        state["done"] = sorted(done)
        state_f.write_text(json.dumps(state))

    for i, (mk, t, n, q) in enumerate(jobs):
        if time.time() > t_end:
            log.info("Süre doldu; ilerleme kaydedildi.")
            break
        a = gdelt.articles(gdelt.company_query(n, mk), q, q + pd.offsets.QuarterBegin(1), max_records=250)
        if not a.empty:
            buf[mk].append(a.assign(ticker=t))
        done.add(f"{mk}|{t}|{q.date()}")
        if (i + 1) % 100 == 0:
            flush()
            log.info("%d / %d tamamlandı", i + 1, len(jobs))
    flush()
    log.info("Bitti. Kalan: %d", len([j for j in jobs if f"{j[0]}|{j[1]}|{j[3].date()}" not in done]))


if __name__ == "__main__":
    main()
