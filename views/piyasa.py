import pandas as pd
import streamlit as st

from core import ui

p = ui.panel()
st.title("📊 Piyasa Özeti")
ui.demo_banner(p)
d = p["daily"]

items = [("USD", "Dolar/TL"), ("EUR", "Euro/TL"), ("ALTIN", "Gram altın"), ("GUMUS", "Gram gümüş"),
         ("BIST", "BIST100"), ("ABD", "Nasdaq-100 (TL)")]
cols = st.columns(3)
for i, (k, label) in enumerate(items):
    s = d[k].dropna()
    with cols[i % 3]:
        st.metric(label, f"{s.iloc[-1]:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."),
                  delta=f"1 ay: {ui.pct(ui.change(s, 30))}")
        st.caption(f"3 ay: {ui.pct(ui.change(s, 91))} · 1 yıl: {ui.pct(ui.change(s, 365))}")

macro = p["macro"]
infl12 = (1 + macro["ENFLASYON"]).rolling(12).apply(lambda x: x.prod(), raw=True) - 1
c1, c2 = st.columns(2)
c1.metric("Yıllık enflasyon (TÜFE)", ui.pct(infl12.iloc[-1]))
c2.metric("TCMB fonlama faizi (yıllık)", ui.pct(macro["FAIZ_YILLIK"].iloc[-1]))

st.subheader("Son 1 yıl: 100 TL nereye gitti?")
period = st.radio("Dönem", ["3 ay", "1 yıl", "3 yıl"], index=1, horizontal=True)
days = {"3 ay": 91, "1 yıl": 365, "3 yıl": 1095}[period]
sub = d[["USD", "ALTIN", "BIST", "ABD"]]
sub = sub[sub.index >= sub.index[-1] - pd.Timedelta(days=days)].dropna()
norm = sub / sub.iloc[0] * 100
norm.columns = ["Dolar", "Gram altın", "BIST100", "Nasdaq-100 (TL)"]
st.plotly_chart(ui.line(norm), width="stretch")
st.caption("Tüm varlıklar TL cinsinden. Başlangıçta 100 TL yatırılsaydı bugün ne kadar olurdu?")
