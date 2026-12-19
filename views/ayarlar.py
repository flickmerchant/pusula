import streamlit as st

from core import ui

st.title("⚙️ Ayarlar & Kurulum")
p = ui.panel()

st.subheader("Bağlantı durumu")
for k, v in p["status"].items():
    st.markdown(f"- **{k}:** {v}")
for name, label in [("EVDS_API_KEY", "TCMB EVDS"), ("FINNHUB_API_KEY", "Finnhub"), ("MARKETAUX_API_KEY", "Marketaux (isteğe bağlı)")]:
    st.markdown(f"- **{label} anahtarı:** {'✅ tanımlı' if ui.secret(name) else '⚠️ eksik'}")

st.subheader("API anahtarları")
st.markdown(
    "Kalıcı yöntem: Streamlit Cloud'da uygulamanın **Settings > Secrets** bölümüne şunu yapıştır "
    "(tırnakların arasına kendi anahtarlarını yaz):"
)
st.code('EVDS_API_KEY = "..."\nFINNHUB_API_KEY = "..."\nMARKETAUX_API_KEY = "..."', language="toml")
with st.expander("Geçici olarak bu oturumda dene"):
    st.caption("Buraya girilen anahtar sadece sayfa açık kaldığı sürece kullanılır, hiçbir yere kaydedilmez.")
    for name in ["EVDS_API_KEY", "FINNHUB_API_KEY", "MARKETAUX_API_KEY"]:
        v = st.text_input(name, type="password", key=f"in_{name}")
        if v:
            st.session_state[f"key_{name}"] = v
    if st.button("Anahtarlarla verileri yeniden çek"):
        st.cache_data.clear()
        st.rerun()
