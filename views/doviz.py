import pandas as pd
import streamlit as st

from core import ui

p = ui.panel()
st.title("💵 Döviz")
ui.demo_banner(p)
st.markdown("Dolar ve euro, TL'nin değer kaybına karşı klasik korumadır. Ama faizin enflasyonun üstünde olduğu dönemlerde TL'nin gerisinde kalabilir.")

d = p["daily"]
c = st.columns(2)
for col, (k, lab) in zip(c, [("USD", "Dolar/TL"), ("EUR", "Euro/TL")]):
    s = d[k].dropna()
    col.metric(lab, f"{s.iloc[-1]:,.4f}", delta=f"3 ay: {ui.pct(ui.change(s, 91))}")
    col.caption(f"1 yıl: {ui.pct(ui.change(s, 365))}")

# Dolar mı TL faizi mi?
r = p["returns"]
both = pd.DataFrame({"Dolarda tutsaydın": (1 + r["USD"]).cumprod(), "TL faizde tutsaydın": (1 + r["TL"]).cumprod()}).tail(36)
st.plotly_chart(ui.line(both / both.iloc[0] * 100, "Son 3 yıl: dolar mı, TL faiz mi? (başlangıç = 100)"), width="stretch")

ui.asset_view("USD", p)
