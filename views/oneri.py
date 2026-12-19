import pandas as pd
import streamlit as st

from core import config, ui

p = ui.panel()
prof = ui.profile()
st.title("🧭 Bu çeyrek için önerilen dağılım")
ui.demo_banner(p)

t, recs = ui.load_recs(p["returns"], p["macro"], prof)
bt = ui.load_backtest(p["returns"], p["macro"], prof)
names = list(recs)
default = names.index("Ensemble (ortak karar)")

c1, c2 = st.columns([2, 1])
with c2:
    model = st.selectbox("Hangi modelin önerisi?", names, index=default,
                         help="Varsayılan: tüm modellerin ortak kararı. Model Karşılaştırma sayfasında hangisinin geçmişte daha iyi olduğunu görebilirsin.")
    amount = st.number_input("Yatırım tutarın (₺)", min_value=0, value=100_000, step=10_000)
    AY = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
    p1 = t + pd.offsets.MonthEnd(1)
    p3 = t + pd.offsets.MonthEnd(config.REBALANCE_MONTHS)
    st.metric("Son tamamlanan ay", f"{AY[t.month-1]} {t.year}")
    st.metric("Öneri dönemi", f"{AY[p1.month-1]} – {AY[p3.month-1]} {p3.year}")
    st.caption("Modeller yalnızca tamamlanmış ayları kullanır; yeni ay bitince öneri güncellenir.")
    st.caption(f"Risk profili: **{prof}** – {config.RISK_PROFILES[prof]['label']}")

w = recs[model]["weights"]
with c1:
    st.plotly_chart(ui.donut(w), width="stretch")

table = pd.DataFrame({
    "Varlık": [config.ASSETS[a] for a in w],
    "Pay": [ui.pct(v, 0) for v in w.values()],
    "Tutar": [ui.tl(v * amount) for v in w.values()],
})
st.dataframe(table, hide_index=True, width="stretch")

# Modeller ne kadar hemfikir?
st.subheader("Modeller ne kadar hemfikir?")
W = pd.DataFrame({n: r["weights"] for n, r in recs.items() if r["kind"] != "kıyas"}).T
spread = (W.max() - W.min())
agree = pd.DataFrame({
    "Varlık": [config.ASSETS[a] for a in W.columns],
    "En düşük öneri": [ui.pct(W[a].min(), 0) for a in W.columns],
    "En yüksek öneri": [ui.pct(W[a].max(), 0) for a in W.columns],
    "Uyum": ["🟢 yüksek" if s < 0.15 else ("🟡 orta" if s < 0.3 else "🔴 düşük") for s in spread],
})
st.dataframe(agree, hide_index=True, width="stretch")
st.caption("Modellerin ayrıştığı varlıklarda belirsizlik yüksek demektir. Orada pay büyütmek yerine temkinli kalmak mantıklı.")

smart = recs.get("Akıllı Ensemble (performans ağırlıklı)", {}).get("info", {})
if smart.get("tl_kaydirma", 0) > 0:
    st.caption(f"Akıllı Ensemble, modeller ayrıştığı için riskli payın %{smart['tl_kaydirma']*100:.0f}'ini TL'ye kaydırıyor.")

# Gerekçeler
st.subheader("Neden bu dağılım?")
reg = recs.get("Piyasa rejimi (ML)", {}).get("info", {})
if reg.get("rejim"):
    st.markdown(f"- **Piyasa rejimi:** {reg['rejim']} (model güveni {ui.pct(reg['rejim_olasiligi'], 0)})")
gb = recs.get("Gradient Boosting (ML)", {}).get("info", {}).get("tahmin_3a_fazla_getiri", {})
if gb:
    best = max(gb, key=gb.get)
    worst = min(gb, key=gb.get)
    st.markdown(f"- **ML tahmini:** 3 ayda TL'yi en çok geçmesi beklenen **{config.ASSETS[best]}**, en zayıf **{config.ASSETS[worst]}**")
mom = recs.get("Momentum", {}).get("info", {}).get("momentum_12a", {})
if mom:
    pos = [config.ASSETS[a] for a, v in mom.items() if v > 0]
    st.markdown(f"- **Son 12 ayda TL'yi geçenler:** {', '.join(pos) if pos else 'hiçbiri'}")
m = bt["metrics"]
if model in m.index:
    r = m.loc[model]
    beat = r["TL'yi yendiği çeyrek oranı"]
    st.markdown(
        f"- **Bu modelin geçmiş karnesi:** yıllık {ui.pct(r['Yıllık getiri'])}, enflasyon sonrası {ui.pct(r['Reel yıllık getiri (enflasyon sonrası)'])}, "
        f"en kötü düşüş {ui.pct(r['En büyük düşüş'])}. TL'yi çeyreklerin {ui.pct(beat, 0)}'ında yendi."
    )

# ------------------------------------------------------------------ Haftalık kontrol
st.subheader("📅 Günlük / haftalık kontrol")
st.caption("Dağılım kararı 3 ayda bir verilir; bu bölüm aradaki dönemde her şeyin yolunda olup olmadığını kontrol eder.")
d = p["daily"]
rows, shocks = [], []
for a in ["ALTIN", "BIST", "ABD", "USD"]:
    s_ = d[a].dropna()
    if len(s_) < 30:
        continue
    r_ = s_.pct_change().dropna().tail(252)
    sd = r_.std()
    d1 = s_.iloc[-1] / s_.iloc[-2] - 1
    w1 = s_.iloc[-1] / s_.iloc[-6] - 1
    band = 2 * sd * 5 ** 0.5
    flag = "⚡ olağan dışı" if abs(w1) > band else "✅ normal"
    if abs(w1) > band:
        shocks.append(f"{config.ASSETS[a]} bu hafta {ui.pct(w1)}")
    rows.append({"Varlık": config.ASSETS[a], "Bugün": ui.pct(d1), "Bu hafta": ui.pct(w1),
                 "Normal haftalık aralık": f"±%{band*100:.1f}", "Durum": flag})
if rows:
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    mix_w = sum(w[a] * (d[a].dropna().iloc[-1] / d[a].dropna().iloc[-6] - 1) for a in ["ALTIN", "BIST", "ABD", "USD"] if a in d)
    mix_w += w["TL"] * ((1 + p["macro"]["FAIZ_YILLIK"].dropna().iloc[-1]) ** (7 / 365) - 1)
    st.metric("Önerilen dağılım bu hafta", ui.pct(mix_w), help="Seçili modelin dağılımı bu hafta yaklaşık ne getirdi")

# gerçek portföy ne kadar saptı?
try:
    from core import journal
    jdf = journal.load()
    if not jdf.empty:
        ev_ = journal.evaluate(journal.positions(jdf), p)
        ev_ = ev_[ev_["fiyat"].notna()] if "deger" in ev_ else ev_.iloc[0:0].assign(deger=[])
        cur = ev_.groupby("sinif")["deger"].sum().reindex(list(config.ASSETS)).fillna(0)
        if cur.sum() > 0:
            drift = (cur / cur.sum() - pd.Series(w)).abs()
            worst = drift.idxmax()
            if drift.max() > 0.05:
                st.warning(f"Gerçek portföyün önerilen dağılımdan saptı: en büyük fark **{config.ASSETS[worst]}** "
                           f"({drift.max()*100:.0f} puan). Fark 5 puanı geçtiği için **erken yeniden dengeleme** düşünebilirsin "
                           "(ayrıntı: Portföyüm sayfası).", icon="⚖️")
            else:
                st.success("Gerçek portföyün önerilen dağılıma yakın (tüm farklar 5 puanın altında).", icon="⚖️")
except Exception as e:  # günlük okunamasa da ana sayfa çalışsın
    st.caption(f"Portföy kontrolü yapılamadı: {e}")
if shocks:
    st.error("Bu hafta olağan dışı hareketler var: " + "; ".join(shocks) +
             ". Tek başına dağılım değiştirme sebebi değil, ama Haber & Risk sayfasına göz at.", icon="⚡")

st.info("Bu öneriler geçmiş verilerden istatistiksel çıkarımdır; gelecek için garanti vermez. Son kararı her zaman sen verirsin.", icon="ℹ️")
