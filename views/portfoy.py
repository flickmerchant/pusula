import datetime as dt

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import config, journal, ui
from core import signals as sg
from pipeline.universe import HORIZON_LABELS, HORIZONS, MARKETS

p = ui.panel()
prof = ui.profile()
st.title("💼 Portföyüm")
ui.demo_banner(p)

if journal.persistent():
    st.caption("🔒 İşlemlerin GitHub reponda ('gunluk' dalı) kalıcı olarak saklanıyor.")
else:
    st.warning("GITHUB_TOKEN tanımlı değil: girdiğin işlemler sadece bu oturumda durur. Alttan CSV olarak yedekleyebilirsin.")
if st.session_state.get("journal_error"):
    st.error(f"Günlük okunamadı: {st.session_state['journal_error']}")

df = journal.load()
MK = {"BIST hisse": "TR", "ABD hisse": "US"}


def stock_key(tur, sembol):
    s = str(sembol).upper().strip()
    return s + ".IS" if tur == "BIST hisse" and not s.endswith(".IS") else s


# ------------------------------------------------------------------ Yeni işlem
with st.expander("➕ Yeni işlem ekle", expanded=df.empty):
    c1, c2, c3 = st.columns(3)
    tur = c1.selectbox("Varlık türü", list(journal.TYPES))
    islem = c2.radio("İşlem", ["Al", "Sat"], horizontal=True)
    tarih = c3.date_input("Tarih", value=dt.date.today(), max_value=dt.date.today(), format="DD.MM.YYYY")
    sinif = journal.TYPES[tur]["sinif"]
    if tur in MK:
        opts = [t for t, _, _ in MARKETS[MK[tur]]["stocks"]]
        nm = {t: n for t, n, _ in MARKETS[MK[tur]]["stocks"]}
        sel = st.selectbox("Hisse", opts + ["Listede yok, kendim yazacağım"],
                           format_func=lambda x: x if x.startswith("Listede") else f"{x.replace('.IS', '')} · {nm[x]}")
        sembol = st.text_input("Hisse kodu", placeholder="Örn. ASELS veya NVDA").upper() if sel.startswith("Listede") else sel.replace(".IS", "")
    elif tur == "Döviz":
        sembol = st.selectbox("Döviz", ["USD", "EUR"])
    elif tur == "Altın":
        sembol = "GRAM"
        st.caption("Gram altın (ons fiyatı × dolar/TL ÷ 31,1).")
    else:
        sembol = st.text_input("Fon kodu (TEFAS)", placeholder="Örn. 3 harfli fon kodu").upper()
        sinif = st.selectbox("Bu fon hangi varlık sınıfına giriyor?", list(config.ASSETS), format_func=config.ASSETS.get)
    birim = journal.TYPES[tur]["birim"]
    mode = st.radio("Nasıl gireceksin?", ["Tutar (₺)", f"Miktar ({birim})"], horizontal=True)
    val = st.number_input("Değer", min_value=0.0, value=0.0, step=100.0)
    manual = st.number_input("Birim fiyat (₺) – 0 bırakırsan o günün kapanış fiyatı kullanılır", min_value=0.0, value=0.0, step=0.01)
    note = st.text_input("Not (isteğe bağlı)", placeholder="Neden aldım / sattım?")
    if st.button("Kaydet", type="primary", disabled=not sembol or val <= 0):
        price = manual if manual > 0 else journal.price_on(tur, sembol, tarih)
        if not price:
            st.error("Bu tarih için fiyat bulunamadı. Birim fiyatı elle gir.")
        else:
            adet = val / price if mode.startswith("Tutar") else val
            ok, msg = journal.add({"tarih": pd.Timestamp(tarih), "tur": tur, "sembol": sembol, "islem": islem, "adet": adet,
                                   "fiyat_tl": price, "tutar_tl": adet * price, "sinif": sinif, "not": note})
            st.session_state["last_msg"] = (ok, f"{msg} · {sembol}: {adet:,.4f} {birim} × {price:,.2f} ₺ = {ui.tl(adet * price)}")
            st.rerun()
if st.session_state.get("last_msg"):
    ok, msg = st.session_state.pop("last_msg")
    (st.success if ok else st.warning)(msg)

df = journal.load()
if df.empty:
    st.info("Henüz işlem yok. Yukarıdan ilk alımını ekle; örneğin 'BIST hisse · ASELS · Al · Tutar 1.000 ₺' ya da 'Döviz · USD · Al · Miktar 100'.")
    st.stop()

pos = journal.positions(df)
ev = journal.evaluate(pos, p)
for c in ["fiyat", "deger", "kz", "kz_pct", "reel_kz_pct", "tl_alternatif", "endeks_alternatif", "gunluk", "haftalik",
          "gunluk_bant", "haftalik_bant", "zarar_durdur", "kar_al", "gun"]:
    if c not in ev:
        ev[c] = np.nan
t_rec, recs = ui.load_recs(p["returns"], p["macro"], prof)
target = recs["Ensemble (ortak karar)"]["weights"]
sigdata = {m: sg.load(m) for m in ["TR", "US"]}


def stock_signals(tur, sembol, since):
    m = MK.get(tur)
    if not m:
        return {}, {}
    d = sigdata[m]
    s = d["signals"]
    key = stock_key(tur, sembol)
    if s.empty or key not in set(s["ticker"]):
        return {}, {}
    now = s[(s.ticker == key) & (s.varyant == "fiyat+haber")].set_index("ufuk")["avantaj"].to_dict()
    then = {}
    h = d["sighist"]
    if not h.empty:
        hh = h[(h.ticker == key) & (h.varyant == "fiyat+haber")].copy()
        hh["tarih"] = pd.to_datetime(hh["tarih"])
        hh = hh[hh["tarih"] >= pd.Timestamp(since)]
        if not hh.empty:
            then = hh[hh["tarih"] == hh["tarih"].min()].set_index("ufuk")["avantaj"].to_dict()
    return now, then


def verdict(r, now):
    if pd.notna(r.get("zarar_durdur")) and r["fiyat"] <= r["zarar_durdur"]:
        return "🔴 Zarar durdurma seviyesinin altında: satışı düşün"
    if pd.notna(r.get("kar_al")) and r["fiyat"] >= r["kar_al"]:
        return "🟢 Kâr al seviyesine ulaştı: bir kısmını satmayı düşün"
    if now:
        mid = [now.get(k) for k in ["1a", "3a"] if now.get(k) is not None]
        if mid and all(x <= -0.04 for x in mid):
            return "🟠 1 ve 3 aylık sinyaller zayıf: azaltmayı düşün"
        if mid and np.mean(mid) >= 0.04:
            return "🟢 Sinyaller olumlu: tut"
        return "⚪ Tut"
    w = target.get(r["sinif"], np.nan)
    if pd.notna(w) and w < 0.05:
        return "🟠 Model bu varlık sınıfına şu an pay ayırmıyor"
    return "⚪ Tut (dağılım modeline uygun)"


# ------------------------------------------------------------------ Uyarılar
alerts = []
for _, r in ev.iterrows():
    name = r["sembol"]
    if pd.isna(r.get("fiyat")):
        alerts.append(f"⚠️ **{name}**: güncel fiyat alınamadı.")
        continue
    if pd.notna(r["zarar_durdur"]) and r["fiyat"] <= r["zarar_durdur"] * 1.03:
        alerts.append(f"🔴 **{name}** zarar durdurma seviyesine ({r['zarar_durdur']:,.2f} ₺) yakın ya da altında.")
    if pd.notna(r["kar_al"]) and r["fiyat"] >= r["kar_al"] * 0.97:
        alerts.append(f"🟢 **{name}** kâr al seviyesine ({r['kar_al']:,.2f} ₺) yakın ya da üstünde.")
    if pd.notna(r["haftalik_bant"]) and pd.notna(r["haftalik"]) and abs(r["haftalik"]) > r["haftalik_bant"]:
        alerts.append(f"⚡ **{name}** bu hafta olağan dışı hareket etti: {ui.pct(r['haftalik'])} (normal aralık ±%{r['haftalik_bant']*100:.0f}).")
    elif pd.notna(r["gunluk_bant"]) and pd.notna(r["gunluk"]) and abs(r["gunluk"]) > r["gunluk_bant"]:
        alerts.append(f"⚡ **{name}** bugün olağan dışı hareket etti: {ui.pct(r['gunluk'])}.")
    m_ = MK.get(r["tur"])
    if m_:
        tb = sigdata[m_]["tb_signals"]
        x = tb[(tb.ticker == stock_key(r["tur"], r["sembol"])) & (tb.ufuk == "1a")] if not tb.empty else tb
        if len(x):
            stt = sg.radar_state(x.iloc[0]["avantaj"])
            if stt.startswith("🔴"):
                alerts.append(f"🔴 **{name}** çıkış radarı KIRMIZI: düşüş olasılığı baskın ({sg.fmt_pct(x.iloc[0]['p_dusus'])}). Satmayı değerlendir.")
            elif stt.startswith("🟡"):
                alerts.append(f"🟡 **{name}** çıkış radarı SARI: düşüş riski genel oranın üstünde; stopu daralt.")
    now, then = stock_signals(r["tur"], r["sembol"], r["ilk_alim"])
    for k in ["1a", "3a"]:
        if k in now and k in then and sg.label(now[k]) != sg.label(then[k]):
            alerts.append(f"🔄 **{name}** {HORIZON_LABELS[k]}lık sinyali alımdan beri değişti: {sg.label(then[k])} → {sg.label(now[k])}.")
st.subheader("📌 Bugün dikkat etmen gerekenler")
if alerts:
    for a in alerts:
        st.markdown(f"- {a}")
else:
    st.success("Olağan dışı bir durum yok. Pozisyonların normal aralıkta.")

# ------------------------------------------------------------------ Özet
ok_ev = ev[ev["fiyat"].notna()]
tot_cost, tot_val = ok_ev["maliyet"].sum(), ok_ev["deger"].sum()
k = st.columns(4)
k[0].metric("Toplam değer", ui.tl(tot_val), delta=ui.pct(tot_val / tot_cost - 1) if tot_cost else None)
k[1].metric("Kâr / zarar", ui.tl(tot_val - tot_cost))
k[2].metric("Hepsi TL faizde olsaydı", ui.tl(ok_ev["tl_alternatif"].sum()))
k[3].metric("Gerçekleşen K/Z (satışlar)", ui.tl(pos["gerceklesen_kz"].sum()))

rows = []
for _, r in ev.iterrows():
    now, _ = stock_signals(r["tur"], r["sembol"], r["ilk_alim"])
    has = pd.notna(r.get("fiyat"))
    rows.append({
        "Varlık": r["sembol"], "Tür": r["tur"], "Gün": int(r["gun"]) if has else 0,
        "Maliyet": ui.tl(r["maliyet"]), "Değer": ui.tl(r["deger"]) if has else "–",
        "K/Z": ui.pct(r.get("kz_pct")), "Reel K/Z": ui.pct(r.get("reel_kz_pct")),
        "TL faizde olsa": ui.tl(r["tl_alternatif"]) if has else "–",
        "Endekste olsa": ui.tl(r["endeks_alternatif"]) if has and pd.notna(r.get("endeks_alternatif")) else "–",
        "Bugün": ui.pct(r.get("gunluk")), "Bu hafta": ui.pct(r.get("haftalik")),
        "Değerlendirme": verdict(r, now) if has else "–",
    })
st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
st.caption("Reel K/Z: enflasyondan arındırılmış kâr/zarar. 'TL faizde olsa' ve 'Endekste olsa': her alımı aynı gün faize ya da "
           "endekse (BIST100 / S&P 500, TL) koysaydın bugün ne kadar olurdu.")

# ------------------------------------------------------------------ Detay
st.subheader("🔍 Pozisyon detayı")
sel = st.selectbox("Pozisyon", list(ev.index), format_func=lambda i: f"{ev.loc[i, 'sembol']} · {ev.loc[i, 'tur']}")
r = ev.loc[sel]
if pd.notna(r.get("fiyat")):
    s = r["seri"]
    s = s[s.index >= pd.Timestamp(r["ilk_alim"]) - pd.Timedelta(days=60)]
    fig = go.Figure(go.Scatter(x=s.index, y=s.values, mode="lines", name="Fiyat (₺)"))
    for y, lab, col in [(r["ort_maliyet"], "Ortalama maliyet", "#95a5a6"), (r["zarar_durdur"], "Zarar durdur", "#e74c3c"),
                        (r["kar_al"], "Kâr al", "#2ecc71")]:
        if pd.notna(y):
            fig.add_hline(y=y, line_dash="dot", line_color=col, annotation_text=lab)
    for d_, _a in r["lotlar"]:
        fig.add_vline(x=pd.Timestamp(d_), line_dash="dash", line_color="#d4a017")
    fig.update_layout(height=340, margin=dict(t=10, b=10, l=10, r=10), showlegend=False)
    st.plotly_chart(fig, width="stretch")
    st.caption("Sarı kesikli çizgi: alım tarihlerin. **Zarar durdur**: alımdan beri görülen zirvenin, aylık oynaklığın 2 katı altı. "
               "**Kâr al**: maliyetin, aylık oynaklığın 2 katı üstü. Bu seviyeler varlığın kendi oynaklığından hesaplanır; "
               "kesin kurallar değil, kontrol noktalarıdır.")
    now, then = stock_signals(r["tur"], r["sembol"], r["ilk_alim"])
    if now:
        st.markdown("**Sinyaller: alım günü → bugün** (haber dahil model)")
        st.dataframe(pd.DataFrame([{"Ufuk": HORIZON_LABELS[h], "Alım günü": sg.label(then.get(h, np.nan)),
                                    "Bugün": sg.label(now.get(h, np.nan))} for h in HORIZONS if h in now]),
                     hide_index=True, width="stretch")
        if not then:
            st.caption("Alım gününe ait sinyal arşivi yok (arşiv, veri hattının ilk çalıştığı günden itibaren tutuluyor).")
    elif r["tur"] in MK:
        st.info("Bu hisse için sinyal henüz üretilmedi. Gece veri hattı günlüğündeki hisseleri de modele ekleyecek.")
    else:
        w = target.get(r["sinif"], np.nan)
        st.markdown(f"Dağılım modeli (Ensemble) bu çeyrek **{config.ASSETS.get(r['sinif'], r['sinif'])}** için "
                    f"**{ui.pct(w, 0)}** pay öneriyor.")

# ------------------------------------------------------------------ Gerçek dağılım vs hedef
st.subheader("⚖️ Gerçek dağılımın, önerilen dağılıma göre")
cur = ok_ev.groupby("sinif")["deger"].sum().reindex(list(config.ASSETS)).fillna(0)
if cur.sum() > 0:
    c1, c2 = st.columns(2)
    c1.plotly_chart(ui.donut(cur.to_dict(), "Şu an"), width="stretch")
    c2.plotly_chart(ui.donut(target, "Önerilen (Ensemble)"), width="stretch")
    diff = pd.DataFrame({"Varlık": [config.ASSETS[a] for a in cur.index], "Şu an": [ui.pct(v / cur.sum(), 0) for v in cur],
                         "Önerilen": [ui.pct(target[a], 0) for a in cur.index],
                         "Fark": [f"{(cur[a] / cur.sum() - target[a]) * 100:+.0f} puan" for a in cur.index]})
    st.dataframe(diff, hide_index=True, width="stretch")

# ------------------------------------------------------------------ İşlem listesi
st.subheader("🧾 İşlem geçmişi")
show = df.sort_values("tarih", ascending=False).assign(
    Tarih=lambda x: x["tarih"].dt.strftime("%d.%m.%Y"), Tutar=lambda x: x["tutar_tl"].map(ui.tl),
    Fiyat=lambda x: x["fiyat_tl"].map(lambda v: f"{v:,.2f} ₺"), Miktar=lambda x: x["adet"].map(lambda v: f"{v:,.4f}"))
st.dataframe(show[["Tarih", "tur", "sembol", "islem", "Miktar", "Fiyat", "Tutar", "not"]].rename(
    columns={"tur": "Tür", "sembol": "Sembol", "islem": "İşlem", "not": "Not"}), hide_index=True, width="stretch")
with st.expander("İşlem sil / yedekle"):
    lab = {i: f"{r_.tarih:%d.%m.%Y} · {r_.sembol} · {r_.islem} · {ui.tl(r_.tutar_tl)}" for i, r_ in zip(df["id"], df.itertuples())}
    ids = st.multiselect("Silinecek işlemler", list(df["id"]), format_func=lab.get)
    if st.button("Seçilenleri sil", disabled=not ids):
        ok, msg = journal.delete(ids)
        st.session_state["last_msg"] = (ok, msg)
        st.rerun()
    st.download_button("💾 CSV olarak indir", df.to_csv(index=False).encode("utf-8"), "islemlerim.csv", "text/csv")
    up = st.file_uploader("CSV'den geri yükle (mevcut günlüğün yerine geçer)", type="csv")
    if up is not None and st.button("Yükle"):
        new = pd.read_csv(up)
        new["tarih"] = pd.to_datetime(new["tarih"])
        ok, msg = journal.save(new)
        st.session_state["last_msg"] = (ok, msg)
        st.rerun()
