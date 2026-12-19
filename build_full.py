"""Шаг 4. Сборка итогового Excel по всей базе.

Вход:  data/prepared/reviews_prepared.pkl, data/work/units.pkl, data/work/review_units.pkl,
       data/labels/full/*.txt, «Дерево кодов.xlsx»
Выход: output/разметка_отзывов_2ГИС.xlsx — Reviews, Review_Codes, Codebook, Quality_Control, Просмотр, Статистика
"""
import re
import sys
from collections import Counter

import pandas as pd

from check_labels import CODES, check, norm
from load import ROOT, TAG_COLS, TREE, raw_path
from pilot_build import ORIG, RC_COLS, STATUS, TONE, TYPE, code_name, codebook, style, view

sys.stdout.reconfigure(encoding="utf-8")
WORK = ROOT / "data" / "work"
OUT = ROOT / "output" / "разметка_отзывов_2ГИС.xlsx"
CHECK = ("Требует проверки", "Неоднозначный")


def find_quote(quote, text):
    """Цитата из разметки -> дословный фрагмент конкретного отзыва (регистр и пробелы как в отзыве)."""
    if quote == "*":
        return text, True
    pat = r"\s+".join(re.escape(t) for t in norm(quote).split(" "))
    m = re.search(pat, text) or re.search(pat, text, re.I)
    return (m.group(0), True) if m else (text, False)


def tag_map():
    t = pd.read_excel(raw_path(TREE), sheet_name="Теги", header=None, dtype=object).iloc[1:]
    return {str(tag).strip().lower(): str(l1).strip()
            for tag, l1, _ in t.itertuples(index=False) if isinstance(tag, str) and isinstance(l1, str)}


def expand(df, labels):
    """Разметка единиц -> строки Review_Codes по каждому отзыву."""
    by = {}
    for n, code, tone, typ, st, quote, note, _ in labels:
        by.setdefault(n, []).append((code, tone, typ, st, quote, note))
    rows, lost = [], 0
    for rid, unit, text in zip(df["review_id"], df["unit"], df["Отзыв"]):
        for code, tone, typ, st, quote, note in by[unit]:
            l1, l2 = CODES[code] if code != "-" else (None, None)
            q, ok = find_quote(quote, text)
            lost += not ok
            rows.append({"ID отзыва": rid, "Уровень 1": l1, "Уровень 2": l2, "Тональность": TONE[tone],
                         "Тип высказывания": TYPE[typ], "Цитата": q, "Статус разметки": STATUS[st],
                         "note": note or None})
    return pd.DataFrame(rows).astype(object).where(lambda d: d.notna(), None), lost


def review_status(rc):
    def agg(s):
        s = list(s)
        return "Требует проверки" if "Требует проверки" in s else s[0]
    return rc.groupby("ID отзыва", sort=False)["Статус разметки"].agg(agg)


def quality_control(rc, df):
    tm = tag_map()
    s = df.set_index("review_id")
    out = []
    for r in rc.to_dict("records"):
        if r["Статус разметки"] in CHECK:
            out.append((r["ID отзыва"], r["Статус разметки"], code_name(r["Уровень 1"], r["Уровень 2"]) or None, r["note"]))
    for rid, g in rc.groupby("ID отзыва", sort=False):
        tones = set(g["Тональность"].dropna())
        st = g["Статус разметки"].iloc[0]
        new_tone = ", ".join(sorted(tones)) or "не определена"
        row = s.loc[rid]
        old = row["Хвалят или ругают/предлагают"]
        if old:
            if "Ругают" not in old and "позитивная" not in tones:
                out.append((rid, "Расхождение со старой разметкой: тональность", None,
                            f"В старой разметке «Хвалят», в новой: {new_tone} (статус: {st})"))
            if "Хвалят" not in old and not (tones & {"негативная", "нейтральная"}):
                out.append((rid, "Расхождение со старой разметкой: тональность", None,
                            f"В старой разметке «Ругают/предлагают», в новой: {new_tone} (статус: {st})"))
        tags = [x.strip().lower() for c in TAG_COLS if row[c] for x in re.split(r"[,\n]+", row[c]) if x.strip()]
        old1 = {tm[x] for x in tags if x in tm}
        new1 = set(g["Уровень 1"].dropna())
        if old1 and not (old1 & new1):
            out.append((rid, "Расхождение со старой разметкой: код", None,
                        f"Старые тэги ({', '.join(tags)}) → {', '.join(sorted(old1))}; "
                        f"в новой: {', '.join(sorted(new1)) or 'кода нет, ' + st.lower()}"))
        sc = row["nps_score"]
        if sc is not None and tones:
            # оценка 9 с оговоркой «иногда ошибается» — норма, поэтому берём только крайние случаи
            if sc == 10 and tones == {"негативная"}:
                out.append((rid, "Расхождение с оценкой", None, f"Оценка {sc}, а тональность негативная"))
            if sc <= 4 and tones == {"позитивная"}:
                out.append((rid, "Расхождение с оценкой", None, f"Оценка {sc}, а тональность позитивная"))
    qc = pd.DataFrame(out, columns=["ID отзыва", "Тип записи", "Код", "Причина"])
    qc.insert(1, "Отзыв", qc["ID отзыва"].map(s["Отзыв"]))
    return qc


def stats(rc, df, units_n):
    rev = review_status(rc)
    them = rc[rc["Уровень 1"].notna()]
    n = len(df)
    pct = lambda k: f"{k / n:.1%}"
    rows = [("Исходных отзывов", n), ("Обработано отзывов", rc["ID отзыва"].nunique()),
            ("Уникальных текстов (с учётом вопроса анкеты)", units_n),
            ("Строк в Review_Codes", len(rc)), ("Тематических меток", len(them)),
            ("Отзывов с тематическим кодом", them["ID отзыва"].nunique()),
            ("Отзывов с двумя и более метками", int((them.groupby("ID отзыва").size() > 1).sum())), ("", None),
            ("Отзывы по статусу", None)]
    rows += [("  " + k, v) for k, v in rev.value_counts().items()]
    rows += [("  доля на ручную проверку (требует проверки + неоднозначный)", pct(rev.isin(CHECK).sum())), ("", None),
             ("Метки по уровню 1", None)]
    rows += [("  " + k, v) for k, v in them["Уровень 1"].value_counts().items()]
    rows += [("", None), ("Метки по коду", None)]
    c = Counter(code_name(a, b) for a, b in zip(them["Уровень 1"], them["Уровень 2"]))
    rows += [("  " + k, v) for k, v in c.most_common()]
    rows += [("", None), ("Метки по тональности", None)]
    rows += [("  " + k, v) for k, v in them["Тональность"].value_counts().items()]
    rows += [("", None), ("Метки по типу высказывания", None)]
    rows += [("  " + k, v) for k, v in them["Тип высказывания"].value_counts().items()]
    return pd.DataFrame(rows, columns=["Показатель", "Значение"])


def validate(rc, df, cb):
    err = []
    l2 = cb["Уровень 2"].astype(object).where(cb["Уровень 2"].notna(), None)
    tree = set(zip(cb["Уровень 1"], l2)) | {(a, None) for a in cb["Уровень 1"]}
    miss = set(df["review_id"]) - set(rc["ID отзыва"])
    if miss:
        err.append(f"не обработано отзывов: {len(miss)}")
    bad = {(a, b) for a, b in zip(rc["Уровень 1"], rc["Уровень 2"]) if a is not None and (a, b) not in tree}
    if bad:
        err.append(f"коды не из дерева: {bad}")
    text = dict(zip(df["review_id"], df["Отзыв"]))
    nq = sum(q not in text[r] for r, q in zip(rc["ID отзыва"], rc["Цитата"]))
    if nq:
        err.append(f"цитат не из текста: {nq}")
    dup = rc.duplicated(["ID отзыва", "Уровень 1", "Уровень 2", "Тональность", "Тип высказывания"]).sum()
    if dup:
        err.append(f"дублей меток: {dup}")
    return err


def build():
    df = pd.read_pickle(ROOT / "data" / "prepared" / "reviews_prepared.pkl")
    df = df.astype(object).where(df.notna(), None)
    ru = pd.read_pickle(WORK / "review_units.pkl")
    df["unit"] = df["review_id"].map(dict(zip(ru["review_id"], ru["unit"])))
    labels, err, want, done = check()
    if err:
        raise SystemExit(f"Разметка не готова: размечено {done} из {want}, ошибок {len(err)}\n" + "\n".join(err[:30]))
    rc, lost = expand(df, labels)
    cb = codebook()
    err = validate(rc, df, cb)
    if err:
        raise SystemExit("ОШИБКИ:\n" + "\n".join(err))
    reviews = df[["review_id", "source_sheet", "excel_row"] + ORIG + ["question", "nps_score"]].rename(
        columns={"review_id": "ID отзыва", "source_sheet": "Лист-источник", "excel_row": "Строка в источнике",
                 "question": "Вопрос анкеты", "nps_score": "Оценка 0–10"})
    reviews["Дата"] = pd.to_datetime(reviews["Дата"]).dt.date
    reviews["Статус отзыва"] = reviews["ID отзыва"].map(review_status(rc))
    sheets = {"Reviews": reviews, "Review_Codes": rc[RC_COLS], "Codebook": cb,
              "Quality_Control": quality_control(rc, df),
              "Просмотр": view(rc, df.rename(columns={"review_id": "review_id"})),
              "Статистика": stats(rc, df, want)}
    return sheets, lost


if __name__ == "__main__":
    sheets, lost = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(OUT, engine="openpyxl") as xw:
        for name, d in sheets.items():
            d.to_excel(xw, sheet_name=name, index=False)
            style(xw.sheets[name])
    print("проверки пройдены;", OUT.name, "| цитат, заменённых на весь текст:", lost)
    print(sheets["Статистика"].to_string(index=False, header=False, na_rep=""))
    qc = sheets["Quality_Control"]
    print("\nQuality_Control:", len(qc), "записей,", qc["ID отзыва"].nunique(), "отзывов")
    print(qc["Тип записи"].value_counts().to_string())
