"""Haber ve açıklama modülü (1. aşama).

Kaynaklar: Fed resmi RSS, Türkçe ekonomi RSS, Finnhub şirket haberleri, (isteğe bağlı) Marketaux.
Duygu puanı şimdilik basit bir finans sözlüğüyle hesaplanır; 4. aşamada FinBERT ile değiştirilecek.
"""
from __future__ import annotations

import datetime as dt
import re

import pandas as pd
import requests

POS = {
    "beat", "beats", "surge", "surges", "record", "growth", "upgrade", "raises", "strong", "rally", "gain", "gains",
    "profit", "partnership", "approval", "cut rates", "rate cut", "boost", "outperform", "expands", "breakthrough",
    "rekor", "yükseliş", "artış", "kâr", "kar açıkladı", "büyüme", "anlaşma", "faiz indirimi", "olumlu", "toparlanma",
}
NEG = {
    "miss", "misses", "plunge", "plunges", "lawsuit", "probe", "downgrade", "cuts guidance", "weak", "slump", "loss",
    "losses", "ban", "export controls", "tariff", "tariffs", "recession", "layoffs", "sell-off", "selloff", "fraud",
    "investigation", "rate hike", "inflation surge", "default", "war", "sanction", "sanctions",
    "düşüş", "zarar", "kriz", "faiz artırımı", "yaptırım", "savaş", "soruşturma", "enflasyon arttı", "gerileme", "iflas",
}


def score_text(text: str) -> float:
    t = (text or "").lower()
    p = sum(1 for w in POS if re.search(r"\b" + re.escape(w) + r"\b", t))
    n = sum(1 for w in NEG if re.search(r"\b" + re.escape(w) + r"\b", t))
    return 0.0 if p + n == 0 else (p - n) / (p + n)


def fetch_rss(feeds: dict[str, str], limit: int = 15) -> pd.DataFrame:
    import feedparser

    rows = []
    for src, url in feeds.items():
        try:
            d = feedparser.parse(url, agent="Mozilla/5.0 Pusula")
            for e in d.entries[:limit]:
                ts = e.get("published_parsed") or e.get("updated_parsed")
                rows.append({
                    "tarih": pd.Timestamp(*ts[:6]) if ts else pd.NaT,
                    "kaynak": src, "baslik": e.get("title", ""), "link": e.get("link", ""),
                })
        except Exception:
            continue
    df = pd.DataFrame(rows, columns=["tarih", "kaynak", "baslik", "link"])
    df["puan"] = df["baslik"].map(score_text)
    return df.sort_values("tarih", ascending=False)


def fetch_finnhub(symbols: list[str], api_key: str, days: int = 7) -> pd.DataFrame:
    end = dt.date.today()
    start = end - dt.timedelta(days=days)
    rows = []
    for s in symbols:
        try:
            r = requests.get(
                "https://finnhub.io/api/v1/company-news",
                params={"symbol": s, "from": str(start), "to": str(end), "token": api_key}, timeout=15,
            )
            r.raise_for_status()
            for it in r.json()[:20]:
                rows.append({
                    "tarih": pd.to_datetime(it.get("datetime"), unit="s"), "hisse": s,
                    "kaynak": it.get("source", ""), "baslik": it.get("headline", ""),
                    "ozet": it.get("summary", ""), "link": it.get("url", ""),
                })
        except Exception:
            continue
    df = pd.DataFrame(rows, columns=["tarih", "hisse", "kaynak", "baslik", "ozet", "link"])
    df["puan"] = (df["baslik"] + ". " + df["ozet"]).map(score_text)
    return df.sort_values("tarih", ascending=False)


def fetch_marketaux(symbols: list[str], api_key: str) -> pd.DataFrame:
    try:
        r = requests.get(
            "https://api.marketaux.com/v1/news/all",
            params={"symbols": ",".join(symbols), "filter_entities": "true", "language": "en", "api_token": api_key},
            timeout=15,
        )
        r.raise_for_status()
        rows = []
        for it in r.json().get("data", []):
            for ent in it.get("entities", []):
                rows.append({
                    "tarih": pd.to_datetime(it.get("published_at")), "hisse": ent.get("symbol"),
                    "baslik": it.get("title", ""), "puan": ent.get("sentiment_score", 0.0), "link": it.get("url", ""),
                })
        return pd.DataFrame(rows)
    except Exception:
        return pd.DataFrame()


def risk_alarm(rets: pd.DataFrame, news_scores: list[float]) -> dict:
    """Piyasa stresi + haber tonundan 0-100 arası basit bir risk göstergesi."""
    lr = rets.tail(12)
    usd_jump = float(lr["USD"].iloc[-1])
    bist_vol = float(lr["BIST"].std() * (12 ** 0.5))
    hist_vol = float(rets["BIST"].std() * (12 ** 0.5))
    neg_share = (sum(1 for s in news_scores if s < 0) / len(news_scores)) if news_scores else 0.0
    score = 0
    reasons = []
    if usd_jump > 0.05:
        score += 35
        reasons.append(f"Dolar/TL son ayda %{usd_jump*100:.1f} arttı (kur baskısı)")
    if bist_vol > hist_vol * 1.2:
        score += 30
        reasons.append("BIST oynaklığı tarihsel ortalamanın belirgin üstünde")
    if neg_share > 0.5:
        score += 35
        reasons.append(f"Takip edilen haberlerin %{neg_share*100:.0f}'i olumsuz tonda")
    elif neg_share > 0.35:
        score += 15
        reasons.append(f"Olumsuz haber oranı yükseliyor (%{neg_share*100:.0f})")
    level = "Düşük" if score < 30 else ("Orta" if score < 60 else "Yüksek")
    return {"puan": score, "seviye": level, "nedenler": reasons or ["Belirgin bir risk sinyali yok"]}
