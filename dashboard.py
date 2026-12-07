"""Дашборд: streamlit run dashboard.py"""
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

import collector
import db

load_dotenv()
st.set_page_config(page_title="Ad Library: конкуренты", layout="wide")
con = db.connect()

with st.sidebar:
    st.header("Сбор")
    countries = st.text_input("Страны (ISO-2)", "DE,FR,GB")
    pages = st.text_area("page_id конкурентов (через запятую или с новой строки)")
    terms = st.text_input("или ключевые слова")
    status = st.selectbox("Статус", ["ALL", "ACTIVE", "INACTIVE"])
    date_min = st.text_input("Показ с даты (YYYY-MM-DD)", "")
    max_ads = st.number_input("Лимит на запрос (0 = без лимита)", 0, 100000, 0)
    if st.button("Собрать"):
        page_list = [p.strip() for p in pages.replace("\n", ",").split(",") if p.strip()]
        if not (page_list or terms):
            st.error("Укажите page_id или ключевые слова")
        else:
            with st.spinner("Собираю..."):
                n = collector.collect([c.strip() for c in countries.split(",") if c.strip()],
                                      page_list or None, terms or None, status,
                                      date_min or None, max_ads or None, con=con)
            st.success(f"Загружено/обновлено: {n}")

df = con.execute("""
    SELECT id, page_id, page_name, ad_delivery_start_time AS start, ad_delivery_stop_time AS stop,
           coalesce(json_extract_string(bodies, '$[0]'), '') AS body,
           coalesce(json_extract_string(link_titles, '$[0]'), '') AS title,
           eu_total_reach, snapshot_url
    FROM ads
""").df()

st.title("Рынок креативов: итерации и концепты")
if df.empty:
    st.info("База пустая. Запустите сбор слева.")
    st.stop()

now = pd.Timestamp.now()
df["active"] = df["stop"].isna()
df["lifespan_days"] = ((df["stop"].fillna(now) - df["start"]).dt.days).clip(lower=0)
df["concept_key"] = (df["body"].str.strip().str.lower() + "|" + df["title"].str.strip().str.lower())

sel = st.multiselect("Рекламодатели", sorted(df["page_name"].dropna().unique()))
if sel:
    df = df[df["page_name"].isin(sel)]

summary = df.groupby("page_name").agg(
    ads=("id", "count"),
    active=("active", "sum"),
    new_7d=("start", lambda s: (s >= now - pd.Timedelta(days=7)).sum()),
    new_30d=("start", lambda s: (s >= now - pd.Timedelta(days=30)).sum()),
    concepts=("concept_key", "nunique"),
    median_lifespan_d=("lifespan_days", "median"),
    eu_reach=("eu_total_reach", "sum"),
).sort_values("ads", ascending=False)
summary["ads_per_concept"] = (summary["ads"] / summary["concepts"]).round(1)
st.subheader("Сводка по рекламодателям")
st.dataframe(summary, use_container_width=True)

st.subheader("Запуски по неделям")
weekly = (df.set_index("start").groupby("page_name").resample("W")["id"].count()
          .unstack(0).fillna(0))
st.line_chart(weekly)

st.subheader("Долгожители (часто это прибыльные креативы)")
st.dataframe(df.sort_values("lifespan_days", ascending=False)
             [["page_name", "title", "body", "start", "lifespan_days", "eu_total_reach", "snapshot_url"]]
             .head(50),
             use_container_width=True,
             column_config={"snapshot_url": st.column_config.LinkColumn("снапшот")})
