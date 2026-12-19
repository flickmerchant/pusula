"""Haber başlıklarının duygu puanı.

- İngilizce: ProsusAI/finbert (finans metinleriyle eğitilmiş BERT)
- Türkçe: savasy/bert-base-turkish-sentiment-cased (genel amaçlı Türkçe duygu modeli)
Puan = P(olumlu) - P(olumsuz), -1 ile +1 arasında.
Modeller yüklenemezse (ör. internet sorunu) None döner ve hat bu adımı atlar.
"""
from __future__ import annotations

import logging

import pandas as pd

log = logging.getLogger("sentiment")
MODELS = {"english": "ProsusAI/finbert", "turkish": "savasy/bert-base-turkish-sentiment-cased"}
_pipes: dict = {}


def _pipe(lang: str):
    if lang in _pipes:
        return _pipes[lang]
    try:
        from transformers import pipeline

        _pipes[lang] = pipeline("text-classification", model=MODELS[lang], top_k=None, truncation=True, max_length=64)
    except Exception as e:
        log.warning("Duygu modeli yüklenemedi (%s): %s", lang, e)
        _pipes[lang] = None
    return _pipes[lang]


def _score(out: list[dict]) -> float:
    d = {o["label"].lower(): o["score"] for o in out}
    return float(d.get("positive", 0.0) - d.get("negative", 0.0))


def score_titles(df: pd.DataFrame, text_col: str = "title", lang_col: str = "language") -> pd.Series:
    """df satırlarını dillerine göre uygun modelle puanlar; desteklenmeyen dil NaN olur."""
    res = pd.Series(float("nan"), index=df.index)
    if df.empty:
        return res
    lang = df[lang_col].fillna("english").str.lower() if lang_col in df else pd.Series("english", index=df.index)
    for key in MODELS:
        mask = lang.str.startswith(key[:3])
        if not mask.any():
            continue
        p = _pipe(key)
        if p is None:
            continue
        texts = df.loc[mask, text_col].fillna("").astype(str).str.slice(0, 300).tolist()
        outs = p(texts, batch_size=32)
        res.loc[mask] = [_score(o) for o in outs]
    return res


def monthly(df: pd.DataFrame, score_col: str = "sent") -> pd.DataFrame:
    """Ticker bazında aylık ortalama duygu ve olumsuz haber payı."""
    d = df.dropna(subset=[score_col]).copy()
    if d.empty:
        return pd.DataFrame(columns=["ticker", "month", "sent_mean", "sent_neg", "sent_n"])
    d["month"] = d["date"].dt.to_period("M").dt.to_timestamp("M")
    g = d.groupby(["ticker", "month"])[score_col]
    return pd.DataFrame({"sent_mean": g.mean(), "sent_neg": g.apply(lambda s: (s < -0.3).mean()), "sent_n": g.size()}).reset_index()
