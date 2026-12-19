"""GDELT DOC 2.0 API istemcisi.

- Zaman çizelgesi modları (ton ve haber hacmi) 2017'den bugüne aranabilir.
- Makale listesi (ArtList) her sorguda en fazla 3 aylık pencereye bakar, en fazla 250 makale döner.
- Hız sınırı: 5 saniyede 1 istek. Bu yüzden her istek arasında bekliyoruz.
"""
from __future__ import annotations

import datetime as dt
import logging
import time

import pandas as pd
import requests

log = logging.getLogger("gdelt")
URL = "https://api.gdeltproject.org/api/v2/doc/doc"
WAIT = 6.5
_last = [0.0]


def _get(params: dict, retries: int = 2) -> dict | None:
    for i in range(retries):
        gap = time.time() - _last[0]
        if gap < WAIT:
            time.sleep(WAIT - gap)
        _last[0] = time.time()
        try:
            r = requests.get(URL, params={**params, "format": "json"}, timeout=30,
                             headers={"User-Agent": "Pusula research app"})
            if r.status_code == 429:
                log.warning("GDELT hız sınırı (429), bekleniyor: %s", params.get("query"))
                time.sleep(20 * (i + 1))
                continue
            r.raise_for_status()
            txt = r.text.strip()
            if not txt:
                return {}
            if not txt.startswith("{"):
                log.warning("GDELT yanıtı JSON değil (%s): %s", params.get("query"), txt[:150])
                return None  # GDELT sorgu hatalarını düz metin olarak döndürür
            return r.json()
        except Exception as e:  # ağ hatası: biraz bekleyip tekrar dene
            log.warning("GDELT hata (%s): %s", params.get("query"), e)
            time.sleep(5 * (i + 1))
    return None


def company_query(name: str, market: str) -> str:
    ctx = "(stock OR shares OR earnings OR company)" if market == "US" else "(stock OR shares OR company OR Borsa)"
    return f'"{name}" {ctx}'


def _fmt(d: dt.date | pd.Timestamp) -> str:
    return pd.Timestamp(d).strftime("%Y%m%d%H%M%S")


def _timeline(query: str, mode: str, start, end) -> pd.Series | None:
    """None = istek başarısız; boş seri = istek başarılı ama haber yok."""
    js = _get({"query": query, "mode": mode, "startdatetime": _fmt(start), "enddatetime": _fmt(end)})
    if js is None:
        return None
    if not js.get("timeline"):
        return pd.Series(dtype=float)
    data = js["timeline"][0].get("data", [])
    if not data:
        return pd.Series(dtype=float)
    s = pd.Series({pd.to_datetime(d["date"][:8]): float(d["value"]) for d in data})
    return s.sort_index()


def tone_and_volume(query: str, start, end) -> pd.DataFrame:
    """Aylık ortalama ton ve aylık haber sayısı. Uzun aralık sorunlu olursa yıllık parçalara böler."""
    tone = _timeline(query, "TimelineTone", start, end)
    if tone is None and (pd.Timestamp(end) - pd.Timestamp(start)).days > 400:
        # uzun aralık reddedildiyse 2 yıllık parçalara böl (yalnızca hata durumunda)
        parts = [_timeline(query, "TimelineTone", y0, min(y0 + pd.DateOffset(years=2), pd.Timestamp(end)))
                 for y0 in pd.date_range(pd.Timestamp(start), pd.Timestamp(end), freq="2YS")]
        parts = [p for p in parts if p is not None]
        tone = pd.concat(parts) if parts else None
    if tone is None or tone.empty:
        return pd.DataFrame(columns=["tone", "articles"])  # haber yoksa hacim sorgusuna gerek yok
    vol = _timeline(query, "TimelineVolRaw", start, end)
    vol = vol if vol is not None else pd.Series(dtype=float)
    out = pd.DataFrame({
        "tone": tone.resample("ME").mean() if not tone.empty else pd.Series(dtype=float),
        "articles": vol.resample("ME").sum() if not vol.empty else pd.Series(dtype=float),
    })
    return out


def articles(query: str, start, end, max_records: int = 250) -> pd.DataFrame:
    js = _get({"query": query, "mode": "ArtList", "maxrecords": max_records, "sort": "HybridRel",
               "startdatetime": _fmt(start), "enddatetime": _fmt(end)})
    rows = (js or {}).get("articles", [])
    df = pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(columns=["date", "title", "url", "domain", "language"])
    df["date"] = pd.to_datetime(df["seendate"].str[:8], errors="coerce")
    return df[["date", "title", "url", "domain", "language"]]
