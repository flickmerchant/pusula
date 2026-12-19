import pandas as pd
import streamlit as st

from core import config, ui

p = ui.panel()
st.title("🇺🇸 ABD Borsası & Yapay Zeka")
ui.demo_banner(p)
st.markdown(
    "ABD hisseleri sana **çifte etki** sağlar: hisse yükselirse kazanırsın, dolar/TL yükselirse yine kazanırsın. "
    "Türkiye'den en kolay erişim: TEFAS'taki yabancı hisse / teknoloji fonları."
)

d = p["daily"]
sub = d[["ABD", "SP500_TL"]].dropna()
sub = sub[sub.index >= sub.index[-1] - pd.Timedelta(days=730)]
st.plotly_chart(ui.line((sub / sub.iloc[0] * 100).rename(columns={"ABD": "Nasdaq-100 (TL)", "SP500_TL": "S&P 500 (TL)"}),
                        "Son 2 yıl, TL bazında (başlangıç = 100)"), width="stretch")

st.subheader("Yapay zeka & teknoloji izleme listesi")
wl = st.multiselect("Hisseler", config.US_AI_WATCHLIST, default=config.US_AI_WATCHLIST)
if wl and p["mode"] == "gercek":
    px_ = ui.load_watchlist(tuple(wl))
    if not px_.empty:
        rows = [{"Hisse": s, "Fiyat ($)": round(px_[s].dropna().iloc[-1], 2), "1 ay": ui.pct(ui.change(px_[s], 30)),
                 "3 ay": ui.pct(ui.change(px_[s], 91)), "1 yıl": ui.pct(ui.change(px_[s], 365))}
                for s in px_.columns if px_[s].notna().any()]
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

st.subheader("📰 Son haberler ve ton")
key = ui.secret("FINNHUB_API_KEY")
if not key:
    st.info("Şirket haberleri için Ayarlar sayfasından Finnhub API anahtarını ekle.")
elif wl:
    n = ui.load_finnhub(tuple(wl), key)
    if n.empty:
        st.warning("Haber alınamadı.")
    else:
        tone = n.groupby("hisse")["puan"].agg(["mean", "count"]).rename(columns={"mean": "Ortalama ton", "count": "Haber sayısı"})
        tone["Durum"] = tone["Ortalama ton"].map(lambda x: "🟢 olumlu" if x > 0.15 else ("🔴 olumsuz" if x < -0.15 else "⚪ nötr"))
        st.dataframe(tone.round(2), width="stretch")
        for _, r in n.head(25).iterrows():
            icon = "🟢" if r.puan > 0 else ("🔴" if r.puan < 0 else "⚪")
            st.markdown(f"{icon} **{r.hisse}** · [{r.baslik}]({r.link})  \n<small>{r.kaynak} · {r.tarih:%d.%m %H:%M}</small>", unsafe_allow_html=True)
        st.caption("Ton puanı şimdilik basit bir finans sözlüğüyle hesaplanıyor; 4. aşamada FinBERT modeline geçilecek.")

ui.asset_view("ABD", p)
