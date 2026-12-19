"""Шаг 1. Подготовка базы к разметке. Исходные xlsx только читаются.

Результат: data/prepared/reviews_prepared.xlsx (и .pkl) — одна строка = один отзыв:
  review_id      стабильный ID: OS-<строка листа «Таблица ОС»>, ST-<строка листа «Столицы ОС»>
  source_sheet   лист-источник
  excel_row      номер строки в листе-источнике
  <исходные колонки без изменений>
  question       вопрос анкеты, на который отвечал человек (где известен)
  nps_score      оценка 0–10 рядом с ответом (где однозначно восстанавливается)
  nps_note       почему оценки нет
  text_key       текст в нижнем регистре без лишних пробелов
  dup_group      номер группы одинаковых текстов внутри одного опроса и вопроса
  dup_size       размер группы
  old_state      состояние старой разметки
"""
import re

import pandas as pd

from load import DB, ROOT, label_state, load, raw_path

OUT = ROOT / "data" / "prepared"

# проект в «Таблица ОС» -> скрытый лист с вопросом и оценкой
NPS_SHEETS = {
    "BHT / NPS": "BHT (авг.23) - NPS",
    "BHT / NPS / Карта": "BHT (авг.23) - NPS карты",
    "BHT / NPS / Справочник": "BHT (авг.23) - NPS справочника",
    "BHT / NPS / Авто": "BHT (авг.23) - NPS авто",
    "BHT / NPS / Пеш. маршруты": "BHT (авг.23) - NPS пеш.маршруто",
    "BHT / NPS / ОТ": "BHT (авг.23) - ОТ",
}


# вопросы остальных анкет: взяты из шапок скрытых листов базы
Q_MAP = "Здесь вы можете написать свои пожелания, замечания и предложения по карте 2ГИС."
Q_TEAM = "Если вам хочется сказать что-то команде 2ГИС — напишите здесь, пожалуйста."
Q_DISLIKE = "Что вам не понравилось в использовании мобильного приложения 2ГИС? Чем остались недовольны?"
QUESTIONS = {
    "Исследование по карте": Q_MAP,
    "Регионы": Q_MAP,
    "Столицы": Q_MAP,
    "Замер по карте (МСК СПБ)": Q_MAP,
    "Замер заметности рекламы": Q_TEAM,
    "ГЛК": "Если хотите поделиться чем-нибудь с командой 2ГИС — напишите нам.",
    "NPS (Сбер)": "Комментарий к оценке готовности рекомендовать 2ГИС (0–10).",
    "NPS Benchmarks B2C (Сбер)": "Комментарий к оценке готовности рекомендовать 2ГИС (0–10).",
    "Стор": "Отзыв в магазине приложений.",
    # «Исследование пользователей онлайн»: формулировки вопроса в базе нет
}
# у проекта BHT вопрос зависит от волны
BHT_Q = {
    "2022-12": Q_DISLIKE,
    "2023-08": "Расскажите, зачем вы пользуетесь приложением 2ГИС, если вы также используете приложение Яндекс Карты?",
    "2024-04": Q_DISLIKE,
    "2024-08": Q_DISLIKE,
}


def key(s):
    return re.sub(r"\s+", " ", str(s)).strip().lower()


def capitals_wave():
    """Строки «Столиц ОС», которых нет в основном листе: «Исследование по карте», 2025-04, МСК/СПБ."""
    st = load(sheet="Столицы ОС")
    m = (
        (st["Название проекта"] == "Исследование по карте")
        & (st["Город(а)"] == "МСК, СПБ")
        & st["Дата"].str.startswith("2025-04")
    )
    return st[m].copy()


def nps_lookup():
    """(проект, text_key) -> (вопрос, оценка | None, примечание)."""
    x = pd.ExcelFile(raw_path(DB))
    out, questions = {}, {}
    for proj, sheet in NPS_SHEETS.items():
        d = x.parse(sheet, header=None, dtype=object)
        questions[proj] = str(d.iloc[0, 1]).strip()
        d = d.iloc[1:].dropna(subset=[1])
        d["k"] = d[1].map(key)
        d["score"] = pd.to_numeric(d[0], errors="coerce")
        for k, g in d.groupby("k"):
            vals = sorted(set(g["score"].dropna().astype(int)))
            if len(vals) == 1:
                out[(proj, k)] = (vals[0], None)
            elif not vals:
                out[(proj, k)] = (None, "оценки нет в исходном листе")
            else:
                out[(proj, k)] = (None, "одинаковый текст с разными оценками: " + ", ".join(map(str, vals)))
    return out, questions


def build():
    main = load()
    main["source_sheet"] = "Таблица ОС"
    main["review_id"] = "OS-" + main["excel_row"].astype(str).str.zfill(5)
    cap = capitals_wave()
    cap["source_sheet"] = "Столицы ОС"
    cap["review_id"] = "ST-" + cap["excel_row"].astype(str).str.zfill(5)
    df = pd.concat([main, cap], ignore_index=True)

    df["old_state"] = label_state(df)
    df["text_key"] = df["Отзыв"].map(key)

    lut, questions = nps_lookup()
    df["question"] = df["Название проекта"].map({**QUESTIONS, **questions})
    bht = df["Название проекта"] == "BHT"
    df.loc[bht, "question"] = df.loc[bht, "Дата"].str[:7].map(BHT_Q)
    sc, note = [], []
    for proj, k in zip(df["Название проекта"], df["text_key"]):
        if proj in NPS_SHEETS:
            s, n = lut.get((proj, k), (None, "текст не найден в исходном листе"))
        else:
            s, n = None, None
        sc.append(s)
        note.append(n)
    df["nps_score"] = pd.array(sc, dtype="Int64")
    df["nps_note"] = note

    # одинаковый текст в одном проекте с одним вопросом = одна единица разметки
    grp = df.groupby(["Название проекта", df["question"].fillna(""), "text_key"], sort=False)
    df["dup_group"] = grp.ngroup() + 1
    df["dup_size"] = grp["review_id"].transform("size")

    orig = [c for c in main.columns if c not in ("excel_row", "len_real", "source_sheet", "review_id")]
    cols = (["review_id", "source_sheet", "excel_row"] + orig
            + ["question", "nps_score", "nps_note", "len_real", "text_key", "dup_group", "dup_size", "old_state"])
    return df[cols]


if __name__ == "__main__":
    import sys

    sys.stdout.reconfigure(encoding="utf-8")
    df = build()
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_pickle(OUT / "reviews_prepared.pkl")
    df.to_excel(OUT / "reviews_prepared.xlsx", index=False, sheet_name="Reviews")
    print("строк:", len(df), "| уникальных ID:", df["review_id"].nunique())
    print(df["source_sheet"].value_counts().to_string())
    print("единиц разметки (проект + текст):", df["dup_group"].nunique())
