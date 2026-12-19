import pandas as pd
import plotly.express as px
import streamlit as st

from core import backtest, config, models, ui

p = ui.panel()
prof = ui.profile()
st.title("🤖 Model Karşılaştırma")
ui.demo_banner(p)
st.markdown(
    "Her model, geçmişte **sadece o güne kadarki veriyi görerek** 3 ayda bir karar verdi. "
    "Altta, bu kararlara uyulsaydı ne olacağı var. Bir ML modeli **kıyas** modellerini (gri) yenemiyorsa ona güvenme."
)

bt = ui.load_backtest(p["returns"], p["macro"], prof)
m = bt["metrics"].copy()
kinds = {mm.name: mm.kind for mm in models.all_models()} | {backtest.SMART: "ML"}

# Karne tablosu
show = pd.DataFrame(index=m.index)
show["Tür"] = [kinds.get(i, "") for i in m.index]
for c in ["Yıllık getiri", "Reel yıllık getiri (enflasyon sonrası)", "En büyük düşüş", "TL'yi yendiği çeyrek oranı", "Enflasyonu yendiği çeyrek oranı"]:
    show[c] = m[c].map(lambda x: ui.pct(x, 1 if "getiri" in c or "düşüş" in c else 0))
show["Risk başına getiri"] = m["Risk başına getiri (TL'ye göre)"].round(2)
st.dataframe(show.sort_values("Risk başına getiri", ascending=False), width="stretch")
with st.expander("Bu ölçüler ne anlama geliyor?"):
    st.markdown(
        "- **Reel yıllık getiri:** Enflasyondan arındırılmış kazanç. Asıl hedefimiz bunun pozitif olması.\n"
        "- **En büyük düşüş:** Zirveden dibe yaşanan en kötü kayıp. Sinirlerinin dayanması gereken senaryo.\n"
        "- **Risk başına getiri:** TL faizinin üstünde kazanılan getirinin oynaklığa oranı (Sharpe). Yüksek = daha verimli.\n"
        "- **TL'yi yendiği çeyrek oranı:** 3 aylık dönemlerin yüzde kaçında para piyasasından iyi sonuç verdi."
    )

# Fark gerçek mi?
st.subheader("Fark gerçek mi, şans mı?")
st.markdown(
    "Her modelin aylık getirisinden kıyas modelinin getirisini çıkardık ve bu farkları **2.000 kez yeniden karıştırarak** "
    "(6 aylık bloklarla bootstrap) şu soruyu sorduk: *Bu üstünlük tesadüf olabilir mi?*"
)
base_sel = st.radio("Kıyas", ["Eşit dağılım", "Hepsi TL"], horizontal=True)
sig = bt["sig_esit"] if base_sel == "Eşit dağılım" else bt["sig_tl"]
if not sig.empty:
    def verdict(p):
        return "🟢 Güçlü kanıt" if p >= 0.95 else ("🟡 Zayıf kanıt" if p >= 0.80 else ("⚪ Ayırt edilemiyor" if p >= 0.20 else "🔴 Muhtemelen daha kötü"))
    sg_ = pd.DataFrame({
        "Yıllık fark": sig["yillik_fark"].map(lambda x: f"{x*100:+.1f} puan"),
        "%90 aralık": [f"{a*100:+.1f} / {b*100:+.1f}" for a, b in zip(sig["alt"], sig["ust"])],
        "Daha iyi olma olasılığı": sig["olasilik_daha_iyi"].map(lambda x: ui.pct(x, 0)),
        "Karar": sig["olasilik_daha_iyi"].map(verdict),
    }).sort_values("Daha iyi olma olasılığı", ascending=False)
    st.dataframe(sg_, width="stretch")
    st.caption("%95 ve üstü: üstünlük tesadüfle açıklanamayacak kadar tutarlı. %80-95: işaret var ama kesin değil. "
               "%90 aralık sıfırı içeriyorsa model kıyastan ayırt edilemiyor demektir.")

# Büyüme eğrileri
st.subheader("100 TL zamanla ne oldu?")
eq = (1 + bt["returns"]).cumprod() * 100
infl = (1 + p["macro"]["ENFLASYON"].reindex(eq.index).fillna(0)).cumprod() * 100
eq["Enflasyon (alım gücünü korumak için gereken)"] = infl
sel = st.multiselect("Gösterilecek modeller", list(eq.columns), default=list(eq.columns))
fig = ui.line(eq[sel], height=450)
fig.update_yaxes(type="log")
st.plotly_chart(fig, width="stretch")
st.caption("Dikey eksen logaritmik: eşit aralıklar eşit yüzde değişimi gösterir.")

# Yıllara göre kazanan
st.subheader("Yıl yıl: hangi model kazandı?")
yr = (1 + bt["returns"]).groupby(bt["returns"].index.year).prod() - 1
heat = px.imshow(yr.T, text_auto=".0%", aspect="auto", color_continuous_scale="RdYlGn")
heat.update_layout(height=420, margin=dict(t=10, b=10, l=10, r=10), coloraxis_showscale=False, xaxis_title=None, yaxis_title=None)
st.plotly_chart(heat, width="stretch")

# Güncel öneriler yan yana
st.subheader("Bugün her model ne öneriyor?")
t, recs = ui.load_recs(p["returns"], p["macro"], prof)
W = pd.DataFrame({n: r["weights"] for n, r in recs.items()}).T
long = W.reset_index().melt(id_vars="index", var_name="Varlık", value_name="Pay").rename(columns={"index": "Model"})
long["Varlık"] = long["Varlık"].map(config.ASSETS)
fig = px.bar(long, y="Model", x="Pay", color="Varlık", orientation="h",
             color_discrete_map={config.ASSETS[a]: c for a, c in config.ASSET_COLORS.items()})
fig.update_layout(height=380, margin=dict(t=10, b=10, l=10, r=10), xaxis_tickformat=".0%", yaxis_title=None, legend=dict(orientation="h", y=-0.2, title=None))
st.plotly_chart(fig, width="stretch")

with st.expander("Modeller nasıl çalışıyor?"):
    for mm in models.all_models():
        st.markdown(f"**{mm.name}** · _{mm.kind}_  \n{mm.desc}")
