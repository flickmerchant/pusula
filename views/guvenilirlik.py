import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import signals as sg
from pipeline.universe import HORIZON_LABELS, HORIZONS

st.title("🎯 Sinyallere ne kadar güvenebilirim?")
st.markdown(
    "Hisse modelleri 2019'dan bu yana her yıl, **sadece o yıldan önceki verilerle** eğitilip o yılın sonuçlarını tahmin etti. "
    "Burada bu tahminlerin karnesi var."
)
market = st.radio("Piyasa", ["TR", "US"], format_func=lambda m: {"TR": "Türkiye", "US": "ABD"}[m], horizontal=True)
d = sg.load(market)
ev = d["eval"]
if ev.empty:
    st.info("Değerlendirme verisi ilk gece çalışmasından sonra görünecek.")
    st.stop()

order = {k: i for i, k in enumerate(HORIZONS)}
t = ev.copy().sort_values(["ufuk", "varyant"], key=lambda c: c.map(order) if c.name == "ufuk" else c)
t["Ufuk"] = t["ufuk"].map(HORIZON_LABELS)
t["Model"] = t["varyant"].map({"fiyat": "Habersiz", "fiyat+haber": "Haberli"})
t["Genel oran"] = t["temel_oran"].map(sg.fmt_pct)
t["En güvenilen %20"] = t["ust20_basari"].map(sg.fmt_pct)
t["En az güvenilen %20"] = t["alt20_basari"].map(sg.fmt_pct)
t["Fark (puan)"] = ((t["ust20_basari"] - t["alt20_basari"]) * 100).round(0)
t["AUC"] = t["auc"].round(3)
t["Kesit AUC"] = t["auc_kesit"].round(3) if "auc_kesit" in t else None
t["Sıralama tutarlılığı"] = t["ic_pozitif_oran"].map(lambda x: sg.fmt_pct(x)) if "ic_pozitif_oran" in t else None
t["Olasılık kalitesi"] = ((1 - t["brier"] / t["brier_temel"]) * 100).round(1).map(lambda x: f"{x:+.1f}%")
t["Üst grup medyan fazla getiri"] = t["ust20_fazla_getiri"].map(lambda x: sg.fmt_pct(x, 1))
st.dataframe(t[["Ufuk", "Model", "Genel oran", "En güvenilen %20", "En az güvenilen %20", "Fark (puan)", "AUC", "Kesit AUC", "Sıralama tutarlılığı",
                "Olasılık kalitesi", "Üst grup medyan fazla getiri"]], hide_index=True, width="stretch")
with st.expander("Nasıl okunur?"):
    st.markdown(
        "- **Fark (puan):** Modelin en çok ve en az güvendiği hisseler arasındaki başarı farkı. 10 puan ve üstü anlamlı bir ayrım demek.\n"
        "- **Kesit AUC:** Aynı gün hisseleri birbirinden ayırma gücü (piyasanın genel yönünden bağımsız). Hisse SEÇİMİ için asıl ölçü bu.\n"
        "- **Sıralama tutarlılığı:** Modelin sıralamasının gerçekleşen getirilerle aynı yönde olduğu dönemlerin oranı. %50 üstü iyi.\n"
        "- **AUC:** 0,50 yazı tura; 0,55 üstü hisse seçiminde gerçek bir avantaj sayılır; 0,65 üstü şüphe uyandırır (veri hatası olabilir).\n"
        "- **Olasılık kalitesi:** Modelin olasılıkları, herkese genel oranı söylemekten ne kadar daha isabetli. Pozitif = iyi.\n"
        "- **Haberli / Habersiz:** Aynı model haber verisiyle ve haber verisi olmadan. Haberli sürüm kazanamıyorsa haber analizine güvenme.")

st.subheader("Model '%X' dediğinde gerçekte ne oldu?")
cal = d["calib"]
c1, c2 = st.columns(2)
h = c1.selectbox("Ufuk", [k for k in HORIZONS if k in set(cal["ufuk"])], format_func=HORIZON_LABELS.get)
fig = go.Figure()
fig.add_trace(go.Scatter(x=[0, 1], y=[0, 1], mode="lines", line=dict(dash="dot", color="gray"), name="Mükemmel uyum"))
for v, col in [("fiyat", "#95a5a6"), ("fiyat+haber", "#2e86de")]:
    c = cal[(cal.ufuk == h) & (cal.varyant == v)]
    fig.add_trace(go.Scatter(x=c["tahmin"], y=c["gerceklesen"], mode="lines+markers", name="Haberli" if v != "fiyat" else "Habersiz",
                             line=dict(color=col), text=c["adet"], hovertemplate="Tahmin %{x:.0%} → Gerçek %{y:.0%} (%{text} örnek)"))
fig.update_layout(height=380, xaxis_title="Modelin verdiği olasılık", yaxis_title="Gerçekleşme oranı",
                  xaxis_tickformat=".0%", yaxis_tickformat=".0%", margin=dict(t=10, b=10, l=10, r=10), legend=dict(orientation="h", y=-0.25))
st.plotly_chart(fig, width="stretch")
st.caption("Noktalar kesikli çizgiye ne kadar yakınsa olasılıklar o kadar dürüst. Kesikli çizgi: 'model %40 dediğinde gerçekten 10'da 4 olmuş'.")
