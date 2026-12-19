import pandas as pd
import streamlit as st

from core import config, ui

p = ui.panel()
prof = ui.profile()
st.title("💼 Portföyüm")
ui.demo_banner(p)
st.markdown("Gerçekte nerede ne kadar paran olduğunu gir; uygulama önerilen dağılıma ulaşmak için ne yapman gerektiğini hesaplasın.")

up = st.file_uploader("Daha önce kaydettiğin portföy dosyası (isteğe bağlı)", type="csv")
if up is not None:
    st.session_state["portfolio"] = pd.read_csv(up)
if "portfolio" not in st.session_state:
    st.session_state["portfolio"] = pd.DataFrame({"Varlık": list(config.ASSETS.values()), "Güncel değer (₺)": [0.0] * len(config.ASSETS)})

edited = st.data_editor(
    st.session_state["portfolio"], hide_index=True, width="stretch", disabled=["Varlık"],
    column_config={"Güncel değer (₺)": st.column_config.NumberColumn(min_value=0, step=1000, format="%.0f")},
)
st.session_state["portfolio"] = edited
st.download_button("💾 Portföyümü kaydet (CSV)", edited.to_csv(index=False).encode("utf-8"), "portfoyum.csv", "text/csv")
st.caption("Uygulama verini sunucuda saklamaz. Bir dahaki sefere kaydettiğin dosyayı yukarıdan yükleyebilirsin.")

total = edited["Güncel değer (₺)"].sum()
if total <= 0:
    st.info("Değerleri girince önerilen dağılımla karşılaştırma burada görünecek.")
    st.stop()

t, recs = ui.load_recs(p["returns"], p["macro"], prof)
model = st.selectbox("Karşılaştırılacak öneri", list(recs), index=list(recs).index("Ensemble (ortak karar)"))
target = recs[model]["weights"]
name_to_key = {v: k for k, v in config.ASSETS.items()}
cur = {name_to_key[r["Varlık"]]: r["Güncel değer (₺)"] for _, r in edited.iterrows()}

rows = []
for a in config.ASSETS:
    now_w = cur.get(a, 0) / total
    diff = target[a] * total - cur.get(a, 0)
    action = "—" if abs(diff) < total * 0.03 else (f"🟢 {ui.tl(diff)} ekle" if diff > 0 else f"🔴 {ui.tl(-diff)} azalt")
    rows.append({"Varlık": config.ASSETS[a], "Şu an": ui.pct(now_w, 0), "Önerilen": ui.pct(target[a], 0), "Yapılacak": action})
c1, c2 = st.columns(2)
c1.plotly_chart(ui.donut({a: cur.get(a, 0) for a in config.ASSETS}, "Şu an"), width="stretch")
c2.plotly_chart(ui.donut(target, "Önerilen"), width="stretch")
st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
st.caption("Toplamın %3'ünden küçük farklar için işlem önerilmez; gereksiz alım-satım masrafı yaratır.")
