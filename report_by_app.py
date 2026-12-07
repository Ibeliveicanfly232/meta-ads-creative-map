"""Сводка по приложению и платформе (по таблицам ads + ad_app) -> markdown.

    python report_by_app.py data/pilot_by_app.md
"""
import sys

import config
import db

OFFICIAL = tuple(a["page_id"] for a in config.load().values())

BASE = """
WITH a AS (
  SELECT ads.*, ad_app.app, ad_app.method, ad_app.platform,
    ads.ad_delivery_stop_time IS NULL AS active,
    date_diff('day', ad_delivery_start_time, coalesce(ad_delivery_stop_time, current_date::timestamp)) AS life_d,
    coalesce(bodies::varchar, '') || '|' || coalesce(link_titles::varchar, '') AS txt,
    trim(json_extract_string(link_titles, '$[0]')) AS title
  FROM ads JOIN ad_app USING (id)
  WHERE ad_app.app IS NOT NULL AND ad_app.method IN ('store_id', 'official_page', 'payer+name')
)
"""


def md_table(df):
    cols = list(df.columns)
    out = ["| " + " | ".join(map(str, cols)) + " |", "|" + "---|" * len(cols)]
    for r in df.itertuples(index=False):
        out.append("| " + " | ".join("" if v is None else str(v).replace("|", "\\|") for v in r) + " |")
    return "\n".join(out)


def main(path):
    con = db.connect()
    q = lambda sql: con.execute(BASE + sql).df()
    out = ["# Пилот: сводка по приложениям и платформам", ""]
    out.append("Источник: объявления с показами с 2026-11-01, страны DE, FR, GB, таблица ads, атрибуция ad_app "
               "(методы store_id, official_page, payer+name). Активное = нет даты конца показа. "
               "Сумма EU-охвата складывает охват объявлений, это не уникальные люди.\n")

    out.append("## Приложение × платформа\n")
    df = q("""
SELECT app, platform, count(*) AS ads, sum(active::int) AS active, count(DISTINCT page_id) AS pages,
  count(DISTINCT txt) AS uniq_texts, median(life_d) AS median_life_d, sum(eu_total_reach) AS eu_reach
FROM a GROUP BY ALL ORDER BY app, platform""")
    df["eu_reach"] = (df["eu_reach"] / 1e6).round(1).astype(str) + " млн"
    out.append(md_table(df))

    out.append("\n## Итого по приложению\n")
    df = q("""
SELECT app, count(*) AS ads, sum(active::int) AS active, count(DISTINCT page_id) AS pages,
  count(DISTINCT txt) AS uniq_texts, median(life_d) AS median_life_d, sum(eu_total_reach) AS eu_reach,
  count(*) FILTER (WHERE page_id NOT IN {OFFICIAL}) AS not_official_page
FROM a GROUP BY ALL ORDER BY ads DESC""".replace("{OFFICIAL}", str(OFFICIAL)))
    df["eu_reach"] = (df["eu_reach"] / 1e6).round(1).astype(str) + " млн"
    out.append(md_table(df))

    out.append("\n## Метод атрибуции\n")
    out.append(md_table(q("SELECT app, method, platform, count(*) AS ads FROM a GROUP BY ALL ORDER BY ALL")))

    out.append("\n## Страницы-источники\n")
    out.append(md_table(q("SELECT app, page_id, any_value(page_name) AS page_name, count(*) AS ads, "
                          "string_agg(DISTINCT method, ', ') AS methods FROM a GROUP BY app, page_id ORDER BY app, ads DESC")))

    out.append("\n## Запуски по неделям (дата старта, неделя с понедельника; с 2026-10-01)\n")
    w = q("""SELECT date_trunc('week', ad_delivery_start_time)::date AS week, app || ' ' || platform AS k, count(*) n
             FROM a WHERE ad_delivery_start_time >= '2026-10-01' GROUP BY ALL""")
    w = w.pivot(index="week", columns="k", values="n").fillna(0).astype(int).sort_index().reset_index()
    w["week"] = w["week"].astype(str).str[:10]
    out.append(md_table(w))
    early = q("SELECT app, platform, count(*) AS n FROM a WHERE ad_delivery_start_time < '2026-10-01' GROUP BY ALL ORDER BY ALL")
    if len(early):
        out.append("\nСтартовали раньше 2026-10-01, но показывались в ноябре:\n")
        out.append(md_table(early))

    out.append("\n## Топ-5 заголовков\n")
    out.append(md_table(q("""
, g AS (SELECT app, platform, coalesce(nullif(title, ''), '(без заголовка)') AS t, count(*) AS n,
          row_number() OVER (PARTITION BY app, platform ORDER BY count(*) DESC, t) AS rn
        FROM a GROUP BY app, platform, t)
SELECT app, platform, rn, n, t AS title FROM g WHERE rn <= 5 ORDER BY app, platform, rn""".lstrip())))

    other = con.execute("SELECT method, count(*) FROM ad_app WHERE method NOT IN ('store_id','official_page','payer+name') "
                        "GROUP BY 1 ORDER BY 1").fetchall()
    out.append("\n## Не вошло в сводку\n")
    out.append("; ".join(f"{m}: {n}" for m, n in other) +
               ". name_only: название игры упоминается, но страница и плательщик чужие (романы, дорамы, магазины); "
               "none: совпадение по слову без признаков игры.")

    text = "\n".join(out) + "\n"
    open(path, "w").write(text)
    print(text)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "data/pilot_by_app.md")
