import streamlit as st

from core import config, news, ui

p = ui.panel()
st.title("📰 Haber & Risk")
ui.demo_banner(p)

fed = ui.load_rss(tuple(config.FED_FEEDS.items()))
tr = ui.load_rss(tuple(config.TR_FEEDS.items()))
scores = list(fed["puan"]) + list(tr["puan"])
key = ui.secret("FINNHUB_API_KEY")
if key:
    us = ui.load_finnhub(tuple(config.US_AI_WATCHLIST[:5]), key)
    scores += list(us["puan"])

alarm = news.risk_alarm(p["returns"], scores)
color = {"Düşük": "🟢", "Orta": "🟡", "Yüksek": "🔴"}[alarm["seviye"]]
st.metric("Risk alarmı", f"{color} {alarm['seviye']}", help="Kur hareketi, borsa oynaklığı ve haber tonundan hesaplanan 0-100 puan")
st.progress(min(alarm["puan"], 100) / 100)
for r in alarm["nedenler"]:
    st.markdown(f"- {r}")
st.caption("Alarm yüksekse: yeni hisse alımlarını ertelemek ve TL/altın payını korumak mantıklı olabilir. Alarm tek başına al-sat sinyali değildir.")


def show(df, empty_msg):
    if df.empty:
        st.info(empty_msg)
        return
    for _, r in df.head(15).iterrows():
        icon = "🟢" if r.puan > 0 else ("🔴" if r.puan < 0 else "⚪")
        when = f"{r.tarih:%d.%m.%Y}" if str(r.tarih) != "NaT" else ""
        st.markdown(f"{icon} [{r.baslik}]({r.link})  \n<small>{r.kaynak} · {when}</small>", unsafe_allow_html=True)


t1, t2, t3 = st.tabs(["🏛️ Fed", "🇹🇷 Türkiye", "🤖 ABD teknoloji"])
with t1:
    show(fed, "Fed akışına şu an ulaşılamadı.")
with t2:
    show(tr, "Türkçe haber akışlarına şu an ulaşılamadı.")
    st.caption("KAP bildirimleri ve TCMB duyuruları 4. aşamada eklenecek.")
with t3:
    if key:
        show(us.assign(kaynak=us["hisse"] + " · " + us["kaynak"]), "Haber bulunamadı.")
    else:
        st.info("Finnhub anahtarı eklenince burada yapay zeka şirketlerinin haberleri görünecek.")
