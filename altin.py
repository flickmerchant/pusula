import pandas as pd
import streamlit as st

from core import ui

p = ui.panel()
st.title("🥇 Altın & Değerli Madenler")
ui.demo_banner(p)
st.markdown("Altın Türkiye'de hem **kur** hem **küresel kriz** sigortası gibi çalışır: gram altın = ons fiyatı × dolar/TL.")

d = p["daily"]
c = st.columns(2)
for col, (k, lab) in zip(c, [("ALTIN", "Gram altın (₺)"), ("GUMUS", "Gram gümüş (₺)")]):
    s = d[k].dropna()
    col.metric(lab, f"{s.iloc[-1]:,.2f}", delta=f"3 ay: {ui.pct(ui.change(s, 91))}")
    col.caption(f"1 yıl: {ui.pct(ui.change(s, 365))}")

sub = d[["ALTIN", "USD"]].dropna()
sub = sub[sub.index >= sub.index[-1] - pd.Timedelta(days=730)]
norm = (sub / sub.iloc[0] * 100).rename(columns={"ALTIN": "Gram altın", "USD": "Dolar"})
st.plotly_chart(ui.line(norm, "Son 2 yıl: altın mı dolar mı? (başlangıç = 100)"), width="stretch")
st.caption("İki çizgi arasındaki fark, altının dolar karşısındaki (ons) performansıdır.")

ui.asset_view("ALTIN", p)
