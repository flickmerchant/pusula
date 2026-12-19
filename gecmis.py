import pandas as pd
import plotly.express as px
import streamlit as st

from core import config, ui

p = ui.panel()
prof = ui.profile()
st.title("⏪ Geçmiş Testi")
ui.demo_banner(p)
st.markdown("**\"Bu sisteme X yıl önce uysaydım ne olurdu?\"** sorusunun cevabı.")

bt = ui.load_backtest(p["returns"], p["macro"], prof)
R = bt["returns"]
c1, c2, c3 = st.columns(3)
model = c1.selectbox("Model", list(R.columns), index=list(R.columns).index("Ensemble (ortak karar)"))
years = sorted(set(R.index.year))
start_y = c2.selectbox("Başlangıç yılı", years, index=max(0, len(years) - 4))
amount = c3.number_input("Başlangıç tutarı (₺)", min_value=1000, value=100_000, step=10_000)

r = R.loc[R.index.year >= start_y]
tlr = p["returns"]["TL"].reindex(r.index)
inf = p["macro"]["ENFLASYON"].reindex(r.index).fillna(0)
curve = pd.DataFrame({
    model: (1 + r[model]).cumprod() * amount,
    "Hepsi TL": (1 + tlr).cumprod() * amount,
    "Enflasyona göre gereken": (1 + inf).cumprod() * amount,
})
end = curve.iloc[-1]
k = st.columns(3)
k[0].metric("Bugün olurdu", ui.tl(end[model]), delta=ui.pct(end[model] / amount - 1))
k[1].metric("Hepsi TL'de olsa", ui.tl(end["Hepsi TL"]))
k[2].metric("Alım gücünü korumak için gereken", ui.tl(end["Enflasyona göre gereken"]))
st.plotly_chart(ui.line(curve, height=400), width="stretch")

dd = curve[model] / curve[model].cummax() - 1
fig = px.area(dd.rename("Düşüş"))
fig.update_layout(height=220, showlegend=False, margin=dict(t=10, b=10, l=10, r=10), yaxis_tickformat=".0%", xaxis_title=None, yaxis_title=None)
st.subheader("Zirveden düşüşler")
st.plotly_chart(fig, width="stretch")
st.caption(f"Bu dönemdeki en kötü düşüş: {ui.pct(dd.min())}. Gerçek parayla bu düşüşü yaşasaydın satmadan bekleyebilir miydin?")

st.subheader("Model hangi çeyrekte ne önerdi?")
W = pd.DataFrame(bt["weights"][model]).T
W = W[W.index.year >= start_y]
W.columns = [config.ASSETS[a] for a in W.columns]
fig = px.area(W, color_discrete_map={config.ASSETS[a]: c for a, c in config.ASSET_COLORS.items()})
fig.update_layout(height=320, margin=dict(t=10, b=10, l=10, r=10), yaxis_tickformat=".0%", xaxis_title=None, yaxis_title=None, legend=dict(orientation="h", y=-0.2, title=None))
st.plotly_chart(fig, width="stretch")
st.caption("İşlem maliyeti olarak her yeniden dengelemede el değiştiren tutarın %0,2'si düşüldü.")
