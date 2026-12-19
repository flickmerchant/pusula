"""TR ve ABD hisse sinyal sayfalarının ortak görünümü."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from pipeline.universe import HORIZON_LABELS, HORIZONS, MARKETS, SHORT, names, sectors

from . import signals as sg
from . import ui

TITLES = {"TR": "🇹🇷 Türkiye hisse sinyalleri", "US": "🇺🇸 ABD hisse sinyalleri"}


def render(market: str):
    st.title(TITLES[market])
    d = sg.load(market)
    if d["signals"].empty:
        st.info(
            "Hisse sinyalleri her gece GitHub'da çalışan veri hattı tarafından üretiliyor. "
            "İlk çalıştırma tamamlanınca burada görünecek (Ayarlar sayfasında durumunu görebilirsin).", icon="⏳")
        return
    nm, sc = names(market), sectors(market)
    if not d["names"].empty:  # günlükten eklenen hisseler
        nm = {**dict(zip(d["names"]["ticker"], d["names"]["isim"])), **nm}
    idx_name = MARKETS[market]["index_name"]
    son = d["status"].get(f"son_veri_{market}", "?")
    st.caption(f"Son veri: {son} · Her hisse için soru: *önümüzdeki dönemde {idx_name} endeksinden de TL faizinden de "
               f"(hangisi daha çok kazandırdıysa) fazla kazandırır mı?*")

    c1, c2 = st.columns([2, 1])
    avail = [k for k in HORIZONS if k in set(d["signals"]["ufuk"])]
    h = c1.radio("Ufuk", avail, format_func=HORIZON_LABELS.get, horizontal=True,
                 index=avail.index("1a") if "1a" in avail else 0, key=f"h_{market}")
    with_news = c2.toggle("Haber & duygu analizini dahil et", value=True, key=f"n_{market}")
    variant = "fiyat+haber" if with_news else "fiyat"
    prof = ui.profile()

    df = sg.table(d, h, variant, nm, sc)
    base = df["temel_oran"].iloc[0]
    if h in SHORT:
        st.warning("Kısa ufuk (1 gün / 1 hafta): fiyat hareketleri büyük ölçüde gürültüdür. Bu sinyalleri karar için değil, "
                   "**kontrol** amaçlı kullan ve 'Sinyal güvenilirliği' sayfasından bu ufkun gerçekten işe yarayıp yaramadığına bak.", icon="⚠️")
    ev = d["eval"]
    evr = ev[(ev.ufuk == h) & (ev.varyant == variant)]
    if not evr.empty:
        e = evr.iloc[0]
        st.markdown(
            f"**Bu ufukta genel oran %{base*100:.0f}**: rastgele bir hisse geçmişte bu sınavı 100 denemede {base*100:.0f} kez geçti. "
            f"Modelin en çok güvendiği %20'lik grup **%{e['ust20_basari']*100:.0f}**, en az güvendiği grup **%{e['alt20_basari']*100:.0f}** başarı gösterdi "
            f"(geçmiş testi, {int(e['n']):,} tahmin).".replace(",", "."))

    # ------------------------------------------------------------ İlk 25
    st.subheader(f"Profiline göre en mantıklı 25 hisse · {prof}")
    st.caption(sg.PROFILE_RANK[prof]["aciklama"])
    top = sg.rank_for_profile(df, prof)
    show = pd.DataFrame({
        "Hisse": [t.replace(".IS", "") for t in top.index],
        "Şirket": top["sirket"], "Sektör": top["sektor"],
        "Olasılık": top["olasilik"].map(sg.fmt_pct),
        "Avantaj": top["avantaj"].map(lambda x: f"{x*100:+.0f} puan"),
        "Sinyal": top["sinyal"], "Risk": top["risk"],
        f"Kötü senaryo ({HORIZON_LABELS[h]})": top["kotu"].map(sg.fmt_pct),
        "Haber tonu": top["haber_tonu"].map(lambda x: "–" if pd.isna(x) else ("🟢" if x > 0.15 else ("🔴" if x < -0.15 else "⚪")) + f" {x:+.2f}"),
    })
    st.dataframe(show, hide_index=True, width="stretch", height=min(38 * (len(show) + 1), 900))
    with st.expander("Bu sütunlar ne anlatıyor?"):
        st.markdown(
            "- **Olasılık:** Model, hissenin en iyi kolay alternatifi geçme ihtimalini bu kadar görüyor (geçmiş isabetine göre ayarlanmış).\n"
            "- **Avantaj:** Olasılığın genel orana göre farkı. Sinyal buna göre verilir: +10 puan ve üstü *Güçlü Al*, +4 ve üstü *Al*, "
            "±4 arası *Tut*, -4 altı *Azalt*, -10 altı *Uzak dur / Sat* (elindeyse azaltmayı düşün).\n"
            "- **Risk:** Hissenin son 1 yıllık oynaklığının diğer hisselere göre konumu.\n"
            "- **Kötü senaryo:** Son 6 yılda bu uzunluktaki dönemlerin en kötü %5'inde yaşanan TL bazında kayıp (20'de 1 ihtimal).\n"
            "- **Haber tonu:** Son haber başlıklarının FinBERT / Türkçe BERT ile ölçülen ortalama tonu (-1 olumsuz, +1 olumlu).")

    # ------------------------------------------------------------ Haber etkisi
    st.subheader("Haber analizi kararı nasıl değiştiriyor?")
    a = sg.table(d, h, "fiyat", nm, sc)
    b = sg.table(d, h, "fiyat+haber", nm, sc)
    cmp_ = pd.DataFrame({"Şirket": a["sirket"], "Haberli": b["sinyal"], "Habersiz": a["sinyal"],
                         "Olasılık farkı": (b["olasilik"] - a["olasilik"])}).dropna(subset=["Haberli"])
    changed = cmp_[cmp_["Haberli"] != cmp_["Habersiz"]].sort_values("Olasılık farkı", key=abs, ascending=False)
    k = st.columns(3)
    k[0].metric("Sinyali değişen hisse", f"{len(changed)} / {len(cmp_)}")
    ea = ev[(ev.ufuk == h) & (ev.varyant == "fiyat")]
    eb = ev[(ev.ufuk == h) & (ev.varyant == "fiyat+haber")]
    if not ea.empty and not eb.empty:
        k[1].metric("Ayırt etme gücü (AUC) habersiz", f"{ea.iloc[0]['auc']:.3f}")
        k[2].metric("Ayırt etme gücü (AUC) haberli", f"{eb.iloc[0]['auc']:.3f}", delta=f"{eb.iloc[0]['auc'] - ea.iloc[0]['auc']:+.3f}")
        better = eb.iloc[0]["auc"] - ea.iloc[0]["auc"]
        msg = ("Bu ufukta haber eklemek geçmiş testte modeli **iyileştirmiş**." if better > 0.005 else
               "Bu ufukta haber eklemek geçmiş testte **belirgin bir fark yaratmamış**." if better > -0.005 else
               "Bu ufukta haber eklemek geçmiş testte modeli **kötüleştirmiş**; habersiz sürüme daha çok güven.")
        st.markdown(msg + " (AUC 0,50 = yazı tura, 0,55 = hisse seçiminde anlamlı bir avantaj.)")
    if len(changed):
        changed.index = [t.replace(".IS", "") for t in changed.index]
        changed["Olasılık farkı"] = changed["Olasılık farkı"].map(lambda x: f"{x*100:+.1f} puan")
        st.dataframe(changed, width="stretch")
    st.caption("Haber verisi 2017'den beri GDELT haber tonu ve haber hacmiyle, 2022'den beri ayrıca başlıkların FinBERT puanıyla modele giriyor.")

    # ------------------------------------------------------------ Hisse detayı
    st.subheader("Hisse detayı")
    opts = list(df.sort_values("olasilik", ascending=False).index)
    t = st.selectbox("Hisse seç", opts, format_func=lambda x: f"{x.replace('.IS', '')} · {nm.get(x, '')}", key=f"t_{market}")
    rows = []
    for hh in avail:
        for v, lab in [("fiyat+haber", "Haberli"), ("fiyat", "Habersiz")]:
            tt = sg.table(d, hh, v, nm, sc)
            if t in tt.index:
                r = tt.loc[t]
                rows.append({"Ufuk": HORIZON_LABELS[hh], "Model": lab, "Olasılık": sg.fmt_pct(r["olasilik"]),
                             "Genel oran": sg.fmt_pct(r["temel_oran"]), "Sinyal": r["sinyal"],
                             "Kötü senaryo": sg.fmt_pct(r.get(f"kotu{hh}"))})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    px_ = d["prices"]
    if not px_.empty and t in px_:
        p = px_.set_index("date")[t].dropna()
        fig = go.Figure(go.Scatter(x=p.index, y=p.values, mode="lines", name=t))
        fig.update_layout(height=280, margin=dict(t=10, b=10, l=10, r=10), title=None)
        st.plotly_chart(fig, width="stretch")
    hd = d["headlines"]
    if not hd.empty:
        hh_ = hd[hd.ticker == t].sort_values("date", ascending=False).head(12)
        for _, r in hh_.iterrows():
            s = r.get("sent")
            icon = "⚪" if pd.isna(s) else ("🟢" if s > 0.15 else ("🔴" if s < -0.15 else "⚪"))
            st.markdown(f"{icon} [{r['title']}]({r['url']})  \n<small>{r.get('domain', '')} · {pd.Timestamp(r['date']):%d.%m.%Y}"
                        f"{'' if pd.isna(s) else f' · ton {s:+.2f}'}</small>", unsafe_allow_html=True)
    st.info("Sinyaller istatistiksel olasılıklardır; tek bir hissenin sonucu her zaman belirsizdir. "
            "Tek hisseye büyük pay ayırmak yerine birden çok sinyale yayılmak riski azaltır.", icon="ℹ️")
