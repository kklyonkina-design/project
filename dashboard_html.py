"""Дашборд одним HTML-файлом: данные из итогового Excel зашиваются в шаблон.

Вход:  output/разметка_отзывов_2ГИС.xlsx, src/dashboard_template.html
Выход: output/дашборд_отзывы_2ГИС.html — открывается в браузере без интернета и без установки чего-либо.
"""
import json
import sys
from pathlib import Path

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "output" / "разметка_отзывов_2ГИС.xlsx"
TEMPLATE = Path(__file__).with_name("dashboard_template.html")
OUT = ROOT / "output" / "дашборд_отзывы_2ГИС.html"
MONTHS = "января февраля марта апреля мая июня июля августа сентября октября ноября декабря".split()


def index(values):
    names = sorted(set(values))
    return names, {n: i for i, n in enumerate(names)}


def main():
    x = pd.ExcelFile(SRC)
    rev = x.parse("Reviews", dtype=object)
    rc = x.parse("Review_Codes", dtype=object)
    survey_of = dict(zip(rev["ID отзыва"], rev["Название проекта"]))
    surveys, s_ix = index(rev["Название проекта"])

    t = rc[rc["Уровень 1"].notna()].copy()
    t["Уровень 2"] = t["Уровень 2"].fillna("")
    codes, c_ix = index(zip(t["Уровень 1"], t["Уровень 2"]))
    tones, tone_ix = index(t["Тональность"])
    types, type_ix = index(t["Тип высказывания"])
    labels = [
        [rid, s_ix[survey_of[rid]], c_ix[(l1, l2)], tone_ix[tone], type_ix[typ], int(st == "Требует проверки"), str(q)]
        for rid, l1, l2, tone, typ, q, st in zip(
            t["ID отзыва"], t["Уровень 1"], t["Уровень 2"], t["Тональность"],
            t["Тип высказывания"], t["Цитата"], t["Статус разметки"])
    ]
    reviews = [[s_ix[s], st, int(n)] for (s, st), n in rev.groupby(["Название проекта", "Статус отзыва"]).size().items()]

    d = pd.Timestamp(SRC.stat().st_mtime, unit="s")
    data = {"built": f"{d.day} {MONTHS[d.month - 1]} {d.year} года", "surveys": surveys, "codes": [list(c) for c in codes],
            "tones": tones, "types": types, "labels": labels, "reviews": reviews}
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\/")
    html = TEMPLATE.read_text(encoding="utf-8")
    assert html.count("/*DATA*/") == 1
    OUT.write_text(html.replace("/*DATA*/", blob), encoding="utf-8")
    print(f"{OUT.name}: {OUT.stat().st_size / 1024:.0f} КБ; меток {len(labels)}, отзывов {sum(r[2] for r in reviews)}, опросов {len(surveys)}")


if __name__ == "__main__":
    main()
