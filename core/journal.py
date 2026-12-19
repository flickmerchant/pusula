"""İşlem günlüğü: alım/satımların kalıcı kaydı, fiyatlandırma ve pozisyon kontrolü.

Kayıt yeri: GitHub reposundaki 'gunluk' dalında data/_gunluk.csv (GITHUB_TOKEN gerekir).
Ana dala değil ayrı dala yazıyoruz ki her kayıtta Streamlit uygulaması yeniden başlamasın.
Token yoksa günlük sadece bu oturumda tutulur (CSV indir/yükle ile yedeklenebilir).
"""
from __future__ import annotations

import base64
import datetime as dt
import io
import uuid

import numpy as np
import pandas as pd
import requests
import streamlit as st

from . import data, ui

BRANCH = "gunluk"
PATH = "data/_gunluk.csv"
COLS = ["id", "tarih", "tur", "sembol", "islem", "adet", "fiyat_tl", "tutar_tl", "sinif", "not"]
TYPES = {
    "BIST hisse": {"sinif": "BIST", "birim": "adet"},
    "ABD hisse": {"sinif": "ABD", "birim": "adet"},
    "Döviz": {"sinif": "USD", "birim": "birim (ör. 100 dolar)"},
    "Altın": {"sinif": "ALTIN", "birim": "gram"},
    "TEFAS fonu": {"sinif": None, "birim": "pay"},
}
GRAM_PER_OZ = 31.1035


# ----------------------------------------------------------------------------
# Kalıcı kayıt (GitHub)
# ----------------------------------------------------------------------------
def _repo() -> str:
    return ui.secret("GITHUB_REPO") or "flickmerchant/pusula"


def _headers():
    return {"Authorization": f"Bearer {ui.secret('GITHUB_TOKEN')}", "Accept": "application/vnd.github+json"}


def persistent() -> bool:
    return bool(ui.secret("GITHUB_TOKEN"))


def _ensure_branch():
    api = f"https://api.github.com/repos/{_repo()}"
    r = requests.get(f"{api}/git/ref/heads/{BRANCH}", headers=_headers(), timeout=20)
    if r.status_code == 200:
        return
    main = requests.get(f"{api}/git/ref/heads/main", headers=_headers(), timeout=20).json()["object"]["sha"]
    requests.post(f"{api}/git/refs", headers=_headers(), timeout=20,
                  json={"ref": f"refs/heads/{BRANCH}", "sha": main}).raise_for_status()


def load() -> pd.DataFrame:
    if "journal" in st.session_state:
        return st.session_state["journal"]
    df = pd.DataFrame(columns=COLS)
    st.session_state["journal_sha"] = None
    if persistent():
        try:
            r = requests.get(f"https://api.github.com/repos/{_repo()}/contents/{PATH}", params={"ref": BRANCH},
                             headers=_headers(), timeout=20)
            if r.status_code == 200:
                js = r.json()
                df = pd.read_csv(io.StringIO(base64.b64decode(js["content"]).decode("utf-8")))
                st.session_state["journal_sha"] = js["sha"]
        except Exception as e:
            st.session_state["journal_error"] = str(e)
    df = df.reindex(columns=COLS)
    df["tarih"] = pd.to_datetime(df["tarih"])
    st.session_state["journal"] = df
    return df


def save(df: pd.DataFrame) -> tuple[bool, str]:
    df = df.reindex(columns=COLS).sort_values("tarih")
    st.session_state["journal"] = df
    if not persistent():
        return False, "GITHUB_TOKEN tanımlı değil: kayıt sadece bu oturumda duruyor."
    try:
        _ensure_branch()
        out = df.assign(tarih=df["tarih"].dt.strftime("%Y-%m-%d")).to_csv(index=False)
        body = {"message": f"Günlük güncellemesi {dt.date.today()}", "branch": BRANCH,
                "content": base64.b64encode(out.encode("utf-8")).decode()}
        if st.session_state.get("journal_sha"):
            body["sha"] = st.session_state["journal_sha"]
        r = requests.put(f"https://api.github.com/repos/{_repo()}/contents/{PATH}", headers=_headers(), json=body, timeout=30)
        if r.status_code == 409 or r.status_code == 422:  # sha eskimiş: yeniden okuyup tekrar dene
            g = requests.get(f"https://api.github.com/repos/{_repo()}/contents/{PATH}", params={"ref": BRANCH},
                             headers=_headers(), timeout=20)
            if g.status_code == 200:
                body["sha"] = g.json()["sha"]
            r = requests.put(f"https://api.github.com/repos/{_repo()}/contents/{PATH}", headers=_headers(), json=body, timeout=30)
        r.raise_for_status()
        st.session_state["journal_sha"] = r.json()["content"]["sha"]
        return True, "Kaydedildi ✅"
    except Exception as e:
        return False, f"GitHub'a kaydedilemedi: {e}"


def add(row: dict) -> tuple[bool, str]:
    df = load()
    row = {**row, "id": uuid.uuid4().hex[:8]}
    return save(pd.concat([df, pd.DataFrame([row])], ignore_index=True))


def delete(ids: list[str]) -> tuple[bool, str]:
    df = load()
    return save(df[~df["id"].isin(ids)])


# ----------------------------------------------------------------------------
# Fiyatlar (TL)
# ----------------------------------------------------------------------------
def _yahoo_symbol(tur: str, sembol: str) -> str:
    s = sembol.upper().strip()
    if tur == "BIST hisse":
        return s if s.endswith(".IS") else s + ".IS"
    return s


@st.cache_data(ttl=3600, show_spinner=False)
def price_history(tur: str, sembol: str, start: str) -> pd.Series:
    """Varlığın TL cinsinden günlük kapanış fiyatı (start'tan 15 gün öncesinden bugüne)."""
    st_ = str((pd.Timestamp(start) - pd.Timedelta(days=400)).date())
    try:
        if tur == "TEFAS fonu":
            f = data.fetch_tefas([sembol], days=(pd.Timestamp.today() - pd.Timestamp(st_)).days + 5)
            return f.iloc[:, 0].dropna() if not f.empty else pd.Series(dtype=float)
        if tur == "Döviz":
            sym = {"USD": "USDTRY=X", "EUR": "EURTRY=X"}.get(sembol.upper(), f"{sembol.upper()}TRY=X")
            return data.fetch_yahoo([sym], start=st_)[sym].dropna()
        if tur == "Altın":
            px = data.fetch_yahoo(["GC=F", "USDTRY=X"], start=st_).ffill()
            return (px["GC=F"] * px["USDTRY=X"] / GRAM_PER_OZ).dropna()
        ys = _yahoo_symbol(tur, sembol)
        if tur == "ABD hisse":
            px = data.fetch_yahoo([ys, "USDTRY=X"], start=st_).ffill()
            return (px[ys] * px["USDTRY=X"]).dropna()
        return data.fetch_yahoo([ys], start=st_)[ys].dropna()
    except Exception:
        return pd.Series(dtype=float)


def price_on(tur: str, sembol: str, date) -> float | None:
    s = price_history(tur, sembol, str(pd.Timestamp(date).date()))
    s = s[s.index <= pd.Timestamp(date) + pd.Timedelta(hours=23)]
    return float(s.iloc[-1]) if len(s) else None


# ----------------------------------------------------------------------------
# Pozisyonlar
# ----------------------------------------------------------------------------
def positions(df: pd.DataFrame) -> pd.DataFrame:
    """Ortalama maliyet yöntemiyle açık pozisyonlar ve gerçekleşen kâr/zarar."""
    rows = []
    for (tur, sembol), g in df.sort_values("tarih").groupby(["tur", "sembol"]):
        units = cost = realized = 0.0
        first = None
        lots = []
        for _, r in g.iterrows():
            if r["islem"] == "Al":
                units += r["adet"]
                cost += r["adet"] * r["fiyat_tl"]
                first = first or r["tarih"]
                lots.append((r["tarih"], r["adet"] * r["fiyat_tl"]))
            else:
                avg = cost / units if units else 0
                q = min(r["adet"], units)
                realized += q * (r["fiyat_tl"] - avg)
                cost -= q * avg
                keep = (units - q) / units if units else 0
                lots = [(d, a * keep) for d, a in lots]  # satılan kısım kıyaslardan da düşülür
                units -= q
                if units <= 1e-9:
                    units, cost, first, lots = 0.0, 0.0, None, []
        sinif = g["sinif"].dropna().iloc[-1] if g["sinif"].notna().any() else TYPES[tur]["sinif"]
        rows.append({"tur": tur, "sembol": sembol, "adet": units, "maliyet": cost, "ort_maliyet": cost / units if units else np.nan,
                     "gerceklesen_kz": realized, "ilk_alim": first, "lotlar": lots, "sinif": sinif})
    return pd.DataFrame(rows)


def _tl_accrual(macro: pd.DataFrame, start, end) -> float:
    r = macro["FAIZ_YILLIK"].dropna()
    days = pd.date_range(pd.Timestamp(start).normalize(), pd.Timestamp(end).normalize(), freq="D")
    if len(days) < 2 or r.empty:
        return 0.0
    rr = r.reindex(r.index.union(days)).ffill().bfill().reindex(days)
    return float(np.prod((1 + rr.values[1:]) ** (1 / 365)) - 1)


def _inflation(macro: pd.DataFrame, start, end) -> float:
    m = macro["ENFLASYON"].dropna()
    if m.empty:
        return np.nan
    days = (pd.Timestamp(end) - pd.Timestamp(start)).days
    sub = m[m.index > pd.Timestamp(start)]
    if sub.empty:  # bu ayın enflasyonu henüz açıklanmadı: son ayın oranını gün oranında uygula
        return float((1 + m.iloc[-1]) ** (days / 30.4) - 1)
    covered = (1 + sub).prod() - 1
    rest = max(0, (pd.Timestamp(end) - sub.index[-1]).days)
    return float((1 + covered) * (1 + m.iloc[-1]) ** (rest / 30.4) - 1)


def evaluate(pos: pd.DataFrame, p: dict) -> pd.DataFrame:
    """Her açık pozisyon için değer, kıyaslar, günlük/haftalık durum ve kontrol seviyeleri."""
    out = []
    today = pd.Timestamp.today().normalize()
    daily = p["daily"]
    for _, r in pos[pos["adet"] > 0].iterrows():
        s = price_history(r["tur"], r["sembol"], str(pd.Timestamp(r["ilk_alim"]).date()))
        if s.empty:
            out.append({**r.to_dict(), "fiyat": np.nan})
            continue
        px = float(s.iloc[-1])
        ret = s.pct_change().dropna().tail(252)
        sd = float(ret.std()) if len(ret) > 20 else np.nan
        val = r["adet"] * px
        kz = val - r["maliyet"]
        # alternatifler: her alım lotunu ayrı ayrı faizde / endekste tutmuş olsaydın
        tl_alt = sum(a * (1 + _tl_accrual(p["macro"], d, today)) for d, a in r["lotlar"])
        idx_col = {"BIST hisse": "BIST", "ABD hisse": "SP500_TL"}.get(r["tur"])
        idx_alt = np.nan
        if idx_col and idx_col in daily:
            ix = daily[idx_col].dropna()
            idx_alt = sum(a * ix.iloc[-1] / ix[ix.index <= d + pd.Timedelta(hours=23)].iloc[-1] for d, a in r["lotlar"]
                          if len(ix[ix.index <= d + pd.Timedelta(hours=23)]))
        infl = _inflation(p["macro"], r["ilk_alim"], today)
        since = s[s.index >= pd.Timestamp(r["ilk_alim"])]
        peak = float(since.max()) if len(since) else px
        sm = sd * np.sqrt(21) if not np.isnan(sd) else np.nan
        d1 = float(s.iloc[-1] / s.iloc[-2] - 1) if len(s) > 1 else np.nan
        w1 = float(s.iloc[-1] / s.iloc[-6] - 1) if len(s) > 5 else np.nan
        out.append({**r.to_dict(), "fiyat": px, "deger": val, "kz": kz, "kz_pct": kz / r["maliyet"] if r["maliyet"] else np.nan,
                    "reel_kz_pct": (val / r["maliyet"]) / (1 + infl) - 1 if r["maliyet"] and not np.isnan(infl) else np.nan,
                    "tl_alternatif": tl_alt, "endeks_alternatif": idx_alt, "gun": (today - pd.Timestamp(r["ilk_alim"])).days,
                    "gunluk": d1, "haftalik": w1, "gunluk_bant": 2 * sd if not np.isnan(sd) else np.nan,
                    "haftalik_bant": 2 * sd * np.sqrt(5) if not np.isnan(sd) else np.nan,
                    "zarar_durdur": peak * (1 - 2 * sm) if not np.isnan(sm) else np.nan,
                    "kar_al": r["ort_maliyet"] * (1 + 2 * sm) if not np.isnan(sm) else np.nan,
                    "zirve": peak, "seri": s})
    return pd.DataFrame(out)
