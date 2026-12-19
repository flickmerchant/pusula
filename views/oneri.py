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

st.info("Bu öneriler geçmiş verilerden istatistiksel çıkarımdır; gelecek için garanti vermez. Son kararı her zaman sen verirsin.", icon="ℹ️")
