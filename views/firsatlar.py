import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

from core import journal, ui
from core import signals as sg
from pipeline.universe import HORIZON_LABELS, names

st.title("🎯 Fırsatlar & Çıkış Radarı")
st.caption("Üçlü bariyer modeli: her hisse için, endekse göre **önce yükseliş bariyerine mi yoksa düşüş bariyerine mi** "
           "değeceğinin olasılığı. Bariyer = o sürede hissenin 1 standart sapmalık göreli hareketi. Her gece güncellenir.")

prof = ui.profile()
c1, c2 = st.columns(2)
h = c1.radio("Tutma süresi", ["1a", "3a", "6a"], format_func=HORIZON_LABELS.get, horizontal=True)
mk_sel = c2.radio("Piyasa", ["Hepsi", "TR", "US"], format_func=lambda m: {"Hepsi": "Hepsi", "TR": "Türkiye", "US": "ABD"}[m], horizontal=True)
markets = ["TR", "US"] if mk_sel == "Hepsi" else [mk_sel]

data = {m: sg.load(m) for m in markets}
if all(d["tb_signals"].empty for d in data.values()):
    st.info("İşlem döngüsü sinyalleri bir sonraki gece çalışmasından sonra görünecek.", icon="⏳")
    st.stop()


def nm(m, t):
    d = data[m]
    base = names(m)
    if not d["names"].empty:
        base = {**dict(zip(d["names"]["ticker"], d["names"]["isim"])), **base}
    return base.get(t, t.replace(".IS", ""))


# ------------------------------------------------------------------ Güvenilirlik özeti
for m in markets:
    ev = data[m]["tb_eval"]
    if ev.empty or h not in set(ev["ufuk"]):
        continue
    e = ev[ev.ufuk == h].iloc[0]
    beat = e["yillik_strateji"] > e["yillik_endeks"] and e["yillik_strateji"] > e["yillik_tl"]
    msg = (f"**{'Türkiye' if m == 'TR' else 'ABD'} · {HORIZON_LABELS[h]} strateji testi (2019'dan beri, maliyet dahil):** "
           f"yıllık {ui.pct(e['yillik_strateji'])} · endeks {ui.pct(e['yillik_endeks'])} · TL faiz {ui.pct(e['yillik_tl'])} · "
           f"{int(e['islem_sayisi'])} işlem, kazanan oranı {ui.pct(e['kazanan_orani'], 0)}, satışlar zirvenin ortalama "
           f"%{(1 - e['ort_zirveye_yakinlik']) * 100:.1f} altında.")
    (st.success if beat else st.warning)(msg + ("" if beat else " Bu ufukta strateji hem endeksi hem TL faizini yenemedi: sinyalleri izleme amaçlı kullan."))

# ------------------------------------------------------------------ Fırsat listesi
st.subheader(f"📈 Fırsat listesi · {prof}")
cfg = sg.PROFILE_RANK[prof]
for m in markets:
    d = data[m]
    s = d["tb_signals"]
    if s.empty:
        continue
    s = s[s.ufuk == h].set_index("ticker")
    risk = d["risk"].set_index("ticker") if not d["risk"].empty else pd.DataFrame()
    vp = risk["oynaklik_yuzdelik"].reindex(s.index).fillna(0.5) if "oynaklik_yuzdelik" in risk else pd.Series(0.5, index=s.index)
    s = s[(vp <= cfg["max_vol"]) & (s["avantaj"] > 0)]
    s = s.assign(skor=s["avantaj"] - cfg["lam"] * vp.reindex(s.index)).sort_values("skor", ascending=False).head(4)
    st.markdown(f"**{'Türkiye' if m == 'TR' else 'ABD'}**")
    if s.empty:
        st.info("Bu ufukta profiline uyan güçlü bir fırsat yok. Beklemek de bir karardır.")
        continue
    cols = st.columns(len(s))
    for col, (t, r) in zip(cols, s.iterrows()):
        with col.container(border=True):
            st.markdown(f"**{t.replace('.IS', '')}** · {nm(m, t)}")
            st.metric("Yükseliş önce", sg.fmt_pct(r["p_yukselis"]), delta=f"{(r['p_yukselis'] - r['temel_yukselis']) * 100:+.0f} puan")
            st.metric("Düşüş önce", sg.fmt_pct(r["p_dusus"]), delta=f"{(r['p_dusus'] - r['temel_dusus']) * 100:+.0f} puan",
                      delta_color="inverse")
            cur = "₺" if m == "TR" else "$"
            st.caption(f"Son fiyat {r['fiyat']:,.2f} {cur} · Hedef ≈ {r['hedef']:,.2f} · Stop ≈ {r['stop']:,.2f} "
                       f"(endeks yatay kalırsa, ±%{r['bariyer'] * 100:.0f})")
            st.link_button("Google Finance'te incele", sg.gf_link(t), use_container_width=True)
st.caption("Fırsat = avantajı en yüksek hisseler (yükseliş olasılığının genel orandan farkı eksi düşüş olasılığının genel orandan farkı). "
           "Almadan önce kılavuzdaki işlem öncesi kontrol listesini uygula.")

# ------------------------------------------------------------------ Radar: elimdekiler
st.subheader("📉 Çıkış radarı · elindeki hisseler")
jdf = journal.load()
held = []
if not jdf.empty:
    pos = journal.positions(jdf)
    pos = pos[(pos["adet"] > 0) & pos["tur"].isin(["BIST hisse", "ABD hisse"])]
    for _, r in pos.iterrows():
        m = "TR" if r["tur"] == "BIST hisse" else "US"
        if m not in data:
            data[m] = sg.load(m)
        t = r["sembol"].upper() + (".IS" if m == "TR" and not r["sembol"].upper().endswith(".IS") else "")
        s = data[m]["tb_signals"]
        row = s[(s.ticker == t) & (s.ufuk == h)]
        hist = data[m]["tb_hist"]
        then = np.nan
        if not hist.empty:
            hh = hist[(hist.ticker == t) & (hist.ufuk == h) & (pd.to_datetime(hist.tarih) >= pd.Timestamp(r["ilk_alim"]))]
            if not hh.empty:
                then = hh.sort_values("tarih").iloc[0]["avantaj"]
        if row.empty:
            held.append({"Hisse": t.replace(".IS", ""), "Radar": "– (sinyal yarın gelecek)"})
            continue
        x = row.iloc[0]
        held.append({"Hisse": t.replace(".IS", ""), "Radar": sg.radar_state(x["avantaj"]),
                     "Alım günü": sg.radar_state(then), "Yükseliş önce": sg.fmt_pct(x["p_yukselis"]),
                     "Düşüş önce": sg.fmt_pct(x["p_dusus"]), "Avantaj": f"{x['avantaj'] * 100:+.1f} puan"})
if held:
    st.dataframe(pd.DataFrame(held), hide_index=True, width="stretch")
    st.caption("🟢 Devam: tut. 🟡 Dikkat: düşüş riski genel oranın üstüne çıktı; stopu zirve − 1× aylık oynaklığa daralt. "
               "🔴 Çık: düşüş olasılığı belirgin biçimde baskın; ertesi işlem günü satmayı değerlendir.")
else:
    st.info("Portföyüm'de BIST ya da ABD hissesi yok. Hisse aldığında radar burada takip eder.")

with st.expander("Tüm hisselerin radarı"):
    rows = []
    for m in markets:
        s = data[m]["tb_signals"]
        if s.empty:
            continue
        for _, x in s[s.ufuk == h].iterrows():
            rows.append({"Piyasa": m, "Hisse": x["ticker"].replace(".IS", ""), "Şirket": nm(m, x["ticker"]),
                         "Radar": sg.radar_state(x["avantaj"]), "Avantaj": round(x["avantaj"] * 100, 1),
                         "Yükseliş önce": sg.fmt_pct(x["p_yukselis"]), "Düşüş önce": sg.fmt_pct(x["p_dusus"])})
    if rows:
        st.dataframe(pd.DataFrame(rows).sort_values("Avantaj", ascending=False), hide_index=True, width="stretch")

# ------------------------------------------------------------------ Strateji testi
st.subheader("🧪 Strateji testi: bu kurallarla geçmişte ne olurdu?")
st.caption("Kurallar: her ay avantajı en yüksek 4 hisse alınır · her hafta radar kırmızıysa satılır · göreli stop gelirse satılır · "
           "süre dolunca satılır · her alım ve satışta %0,2 maliyet · boş para TL faizde bekler. Tahminler örneklem dışıdır.")
for m in markets:
    cv = data[m]["tb_curve"]
    if cv.empty or h not in set(cv["ufuk"]):
        continue
    c = cv[cv.ufuk == h].pivot(index="date", columns="seri", values="deger")
    fig = px.line(c * 100, title=f"{'Türkiye' if m == 'TR' else 'ABD'} · 100 TL ne oldu?")
    fig.update_layout(height=340, margin=dict(t=40, b=10, l=10, r=10), legend=dict(orientation="h", y=-0.2, title=None),
                      xaxis_title=None, yaxis_title=None)
    fig.update_yaxes(type="log")
    st.plotly_chart(fig, width="stretch")
    tr = data[m]["tb_trades"]
    if not tr.empty and h in set(tr["ufuk"]):
        t_ = tr[tr.ufuk == h].sort_values("d1", ascending=False).head(15)
        st.dataframe(pd.DataFrame({
            "Hisse": t_["t"].str.replace(".IS", "", regex=False), "Alış": pd.to_datetime(t_["d0"]).dt.strftime("%d.%m.%Y"),
            "Satış": pd.to_datetime(t_["d1"]).dt.strftime("%d.%m.%Y"), "Neden": t_["neden"],
            "Getiri": t_["getiri"].map(sg.fmt_pct), "Satış/zirve": t_["zirveye_yakinlik"].map(lambda v: sg.fmt_pct(v))}),
            hide_index=True, width="stretch")
