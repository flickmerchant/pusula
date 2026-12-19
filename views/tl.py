import pandas as pd
import streamlit as st

from core import data, ui

p = ui.panel()
st.title("🏦 TL & Para Piyasası")
ui.demo_banner(p)
st.markdown("Paranın 'güvenli liman' kısmı. Diğer tüm modellerin **yenmesi gereken çizgi** de bu.")

m = p["macro"]
infl12 = (1 + m["ENFLASYON"]).rolling(12).apply(lambda x: x.prod(), raw=True) - 1
df = pd.DataFrame({"Faiz (yıllık)": m["FAIZ_YILLIK"], "Enflasyon (yıllık)": infl12}).dropna().tail(96)
st.plotly_chart(ui.line(df, "Faiz mi, enflasyon mu önde?", yfmt=".0%"), width="stretch")
real = df["Faiz (yıllık)"].iloc[-1] - df["Enflasyon (yıllık)"].iloc[-1]
st.metric("Reel faiz (faiz − enflasyon)", ui.pct(real), help="Pozitifse TL'de durmak alım gücünü koruyor.")

st.subheader("TEFAS fonlarını izle")
st.caption("Para piyasası ya da altın fonlarının kodlarını gir (örn. bankanın mobil uygulamasında fonun adının yanındaki 3 harfli kod).")
codes = st.text_input("Fon kodları (virgülle)", value=st.session_state.get("tefas_codes", ""))
st.session_state["tefas_codes"] = codes
code_list = [c.strip().upper() for c in codes.split(",") if c.strip()]
if code_list:
    @st.cache_data(ttl=6 * 3600, show_spinner="TEFAS'tan fon fiyatları çekiliyor...")
    def _f(c):
        return data.fetch_tefas(list(c))

    f = _f(tuple(code_list))
    if f.empty:
        st.error("Fon verisi alınamadı. Kodları kontrol et; TEFAS geçici olarak erişilemiyor da olabilir.")
    else:
        st.plotly_chart(ui.line(f / f.bfill().iloc[0] * 100, "Fonlar (başlangıç = 100)"), width="stretch")
        rows = [{"Fon": c, "1 ay": ui.pct(ui.change(f[c], 30)), "3 ay": ui.pct(ui.change(f[c], 91)),
                 "1 yıl": ui.pct(ui.change(f[c], 365))} for c in f.columns]
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

ui.asset_view("TL", p)
