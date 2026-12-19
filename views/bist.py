import pandas as pd
import streamlit as st

from core import config, ui

p = ui.panel()
st.title("🇹🇷 Türkiye Borsası")
ui.demo_banner(p)
st.markdown("BIST hisseleri enflasyonla birlikte nominal olarak yükselme eğilimindedir ama oynaklığı yüksektir.")

d = p["daily"]["BIST"].dropna()
period = st.radio("Dönem", ["6 ay", "1 yıl", "3 yıl"], index=1, horizontal=True)
days = {"6 ay": 182, "1 yıl": 365, "3 yıl": 1095}[period]
st.plotly_chart(ui.line(d[d.index >= d.index[-1] - pd.Timedelta(days=days)].rename("BIST100")), width="stretch")

st.subheader("İzleme listesi")
wl = st.multiselect("Hisseler", config.BIST_WATCHLIST, default=config.BIST_WATCHLIST)
if wl and p["mode"] == "gercek":
    px_ = ui.load_watchlist(tuple(wl))
    if not px_.empty:
        rows = [{"Hisse": s.replace(".IS", ""), "Fiyat": round(px_[s].dropna().iloc[-1], 2),
                 "1 ay": ui.pct(ui.change(px_[s], 30)), "3 ay": ui.pct(ui.change(px_[s], 91)),
                 "1 yıl": ui.pct(ui.change(px_[s], 365))} for s in px_.columns if px_[s].notna().any()]
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
elif p["mode"] == "demo":
    st.info("Hisse listesi gerçek veriye bağlanınca görünecek.")
st.caption("KAP bildirimleri 4. aşamada (haber modülü) bu sayfaya eklenecek.")

ui.asset_view("BIST", p)
