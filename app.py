"""Pusula - çalıştırmak için:  streamlit run app.py"""
import streamlit as st

st.set_page_config(page_title="Pusula · Yatırım Karar Destek", page_icon="🧭", layout="wide")

from core import ui  # noqa: E402

pages = {
    "Genel": [
        st.Page("views/oneri.py", title="Öneri", icon="🧭", default=True),
        st.Page("views/firsatlar.py", title="Fırsatlar & Radar", icon="🎯"),
        st.Page("views/piyasa.py", title="Piyasa Özeti", icon="📊"),
    ],
    "Varlıklar": [
        st.Page("views/tl.py", title="TL & Para Piyasası", icon="🏦"),
        st.Page("views/altin.py", title="Altın & Değerli Madenler", icon="🥇"),
        st.Page("views/bist.py", title="Türkiye Borsası", icon="🇹🇷"),
        st.Page("views/abd.py", title="ABD Borsası & Yapay Zeka", icon="🇺🇸"),
        st.Page("views/doviz.py", title="Döviz", icon="💵"),
    ],
    "Hisse Sinyalleri": [
        st.Page("views/hisse_tr.py", title="Türkiye hisseleri", icon="📈"),
        st.Page("views/hisse_abd.py", title="ABD hisseleri", icon="🗽"),
        st.Page("views/guvenilirlik.py", title="Sinyal güvenilirliği", icon="🎯"),
    ],
    "Analiz": [
        st.Page("views/haber.py", title="Haber & Risk", icon="📰"),
        st.Page("views/karsilastirma.py", title="Model Karşılaştırma", icon="🤖"),
        st.Page("views/gecmis.py", title="Geçmiş Testi", icon="⏪"),
    ],
    "Ben": [
        st.Page("views/portfoy.py", title="Portföyüm", icon="💼"),
        st.Page("views/ayarlar.py", title="Ayarlar & Kurulum", icon="⚙️"),
    ],
}

nav = st.navigation(pages)
ui.sidebar()
nav.run()
