"""Шаг 2б. Сборка пилотного Excel по формату ТЗ из выборки и файла разметки.

Вход:  data/prepared/pilot_sample.pkl, data/labels/pilot_200.txt, «Дерево кодов.xlsx»
Выход: output/пилот_200_отзывов.xlsx — листы Reviews, Review_Codes, Codebook, Quality_Control,
       плюс «Просмотр» (отзыв и новая разметка рядом) и «Статистика».
"""
from collections import Counter

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from load import ROOT, TREE, raw_path

CODES = {
    "UX": ("БК", "UX/UI"), "GEO": ("БК", "Геопозиция"), "SET": ("БК", "Настройки"),
    "OFF": ("БК", "Офлайн"), "PERF": ("БК", "Перф"),
    "MAP": ("Карта", None), "VAC": ("Карта", "Вакансии"), "IMM": ("Карта", "Иммерсивность"),
    "REAL": ("Карта", "Недвижимость"), "STY": ("Карта", "Стили"),
    "MKT": ("Маркетинг 2ГИС", None), "NEW": ("Новые фичи", None), "WEB": ("Онлайн / монлайн", None),
    "SRCH": ("Поиск и дискавери", None), "AGENT": ("Поиск и дискавери", "Агенты"),
    "GID": ("Поиск и дискавери", "Гид"), "DQ": ("Поиск и дискавери", "Качество данных"),
    "AD": ("Реклама", None),
    "SOC": ("Социальность и UGC", None), "UGC": ("Социальность и UGC", "UGC"),
    "FAV": ("Социальность и UGC", "Избранное"), "FRI": ("Социальность и UGC", "Друзья"),
    "TR": ("Транспорт", None), "AUTO": ("Транспорт", "Авто"), "TRUCK": ("Транспорт", "Грузовой"),
    "OT": ("Транспорт", "ОТ"), "PESH": ("Транспорт", "Пешик"), "SIM": ("Транспорт", "СИМ"),
    "TAXI": ("Транспорт", "Такси"), "PAY": ("Транспорт", "Транзакции"),
}
TONE = {"p": "позитивная", "n": "негативная", "0": "нейтральная", "": None}
TYPE = {"П": "похвала", "Ж": "жалоба", "Р": "предложение", "В": "вопрос", "О": "описание опыта", "": None}
STATUS = {"R": "Размечено", "C": "Требует проверки", "G": "Общий отзыв",
          "N": "Нерелевантный", "E": "Пустой", "A": "Неоднозначный"}
ORIG = ["Длина строки", "Отзыв", "Название проекта", "Город(а)", "Дата",
        "Хвалят или ругают/предлагают", "Хвалят", "Хвалят (категории)", "Хвалят (тэги)",
        "Ругают/предлагают", "Ругают / предлагают (категории)",
        "Ругают / предлагают (категории текст)", "Ругают / предлагают (тэги)"]
RC_COLS = ["ID отзыва", "Уровень 1", "Уровень 2", "Тональность", "Тип высказывания", "Цитата", "Статус разметки"]


def code_name(l1, l2):
    return " / ".join(x for x in (l1, l2) if x)


def codebook():
    d = pd.read_excel(raw_path(TREE), sheet_name="ИТОГ дерево кодов", dtype=object)
    d.columns = ["Уровень 1", "Уровень 2", "Пояснение"]
    d[["Уровень 1", "Пояснение"]] = d[["Уровень 1", "Пояснение"]].ffill()
    return d


def read_labels(sample):
    text = dict(zip(sample["n"], sample["Отзыв"]))
    rid = dict(zip(sample["n"], sample["review_id"]))
    rows = []
    for line in (ROOT / "data" / "labels" / "pilot_200.txt").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        n, code, tone, typ, status, quote, note = line.split("|")
        n = int(n)
        l1, l2 = CODES[code] if code != "-" else (None, None)
        rows.append({
            "ID отзыва": rid[n], "Уровень 1": l1, "Уровень 2": l2,
            "Тональность": TONE[tone], "Тип высказывания": TYPE[typ],
            "Цитата": text[n] if quote == "*" else quote,
            "Статус разметки": STATUS[status], "note": note or None,
        })
    return pd.DataFrame(rows).astype(object).where(lambda d: d.notna(), None)


def validate(rc, sample, cb):
    """Проверки из раздела 6 ТЗ. Возвращает список ошибок (пустой = всё в порядке)."""
    err = []
    text = dict(zip(sample["review_id"], sample["Отзыв"]))
    l2 = cb["Уровень 2"].astype(object).where(cb["Уровень 2"].notna(), None)
    tree = set(zip(cb["Уровень 1"], l2)) | {(a, None) for a in cb["Уровень 1"]}
    missing = set(sample["review_id"]) - set(rc["ID отзыва"])
    if missing:
        err.append(f"не обработаны: {sorted(missing)}")
    for r in rc.to_dict("records"):
        rid, st = r["ID отзыва"], r["Статус разметки"]
        if r["Уровень 1"] is not None:
            if (r["Уровень 1"], r["Уровень 2"]) not in tree:
                err.append(f"{rid}: кода {r['Уровень 1']} / {r['Уровень 2']} нет в дереве")
            if st not in ("Размечено", "Требует проверки"):
                err.append(f"{rid}: код при статусе {st}")
            if r["Тональность"] is None or r["Тип высказывания"] is None:
                err.append(f"{rid}: у кода нет тональности или типа")
        elif st in ("Размечено", "Требует проверки"):
            err.append(f"{rid}: статус {st} без кода")
        if r["Цитата"] not in text[rid]:
            err.append(f"{rid}: цитаты нет в тексте: {r['Цитата']!r}")
        if st in ("Требует проверки", "Неоднозначный") and not r["note"]:
            err.append(f"{rid}: статус {st} без причины")
    key = ["ID отзыва", "Уровень 1", "Уровень 2", "Тональность", "Тип высказывания"]
    dup = rc.duplicated(key)
    if dup.any():
        err.append("дублирующиеся метки: " + ", ".join(rc.loc[dup, "ID отзыва"]))
    no_code = rc[rc["Уровень 1"].isna()]["ID отзыва"]
    bad = set(no_code[no_code.duplicated()]) | (set(no_code) & set(rc[rc["Уровень 1"].notna()]["ID отзыва"]))
    if bad:
        err.append(f"строка без кода рядом с другими строками: {sorted(bad)}")
    return err


def quality_control(rc, sample):
    """Требует проверки, неоднозначные и расхождения со старой разметкой."""
    out = []
    s = sample.set_index("review_id")
    for r in rc.to_dict("records"):
        if r["Статус разметки"] in ("Требует проверки", "Неоднозначный"):
            out.append((r["ID отзыва"], r["Статус разметки"],
                        code_name(r["Уровень 1"], r["Уровень 2"]) or None, r["note"]))
    for rid, g in rc.groupby("ID отзыва", sort=False):
        old = s.at[rid, "Хвалят или ругают/предлагают"]
        if not old:
            continue
        tones = set(g["Тональность"].dropna())
        st = g["Статус разметки"].iloc[0]
        new = ", ".join(sorted(tones)) or "не определена"
        if "Ругают" not in old and "позитивная" not in tones:
            out.append((rid, "Расхождение со старой разметкой", None,
                        f"В старой разметке «Хвалят», в новой тональность: {new} (статус: {st})"))
        if "Хвалят" not in old and not (tones & {"негативная", "нейтральная"}):
            out.append((rid, "Расхождение со старой разметкой", None,
                        f"В старой разметке «Ругают/предлагают», в новой тональность: {new} (статус: {st})"))
    qc = pd.DataFrame(out, columns=["ID отзыва", "Тип записи", "Код", "Причина"])
    qc.insert(1, "Отзыв", qc["ID отзыва"].map(s["Отзыв"]))
    return qc


def view(rc, sample):
    def join(g):
        return "\n".join(
            " · ".join([code_name(r["Уровень 1"], r["Уровень 2"]) or "—", r["Тональность"] or "—",
                        r["Тип высказывания"] or "—", r["Статус разметки"]])
            for r in g.to_dict("records"))

    new = {rid: join(g) for rid, g in rc.groupby("ID отзыва", sort=False)}
    v = sample[["review_id", "Название проекта", "nps_score", "Отзыв"]].copy()
    v.columns = ["ID отзыва", "Опрос", "Оценка 0–10", "Отзыв"]
    v["Новая разметка (код · тональность · тип · статус)"] = v["ID отзыва"].map(new)
    pairs = (("тон", "Хвалят или ругают/предлагают"), ("хвалят", "Хвалят (тэги)"),
             ("ругают", "Ругают / предлагают (тэги)"))
    v["Старая разметка"] = [
        "; ".join(f"{k}: {r[c]}" for k, c in pairs if r[c]) or None for r in sample.to_dict("records")]
    return v


def review_status(rc):
    """Статус отзыва целиком: если хоть одна строка требует проверки — весь отзыв требует проверки."""
    return rc.groupby("ID отзыва")["Статус разметки"].agg(
        lambda s: "Требует проверки" if "Требует проверки" in set(s) else s.iloc[0])


def stats(rc, sample):
    rev = review_status(rc)
    them = rc[rc["Уровень 1"].notna()]
    rows = [("Отзывов в пилоте", len(sample)), ("Обработано отзывов", rc["ID отзыва"].nunique()),
            ("Строк в Review_Codes", len(rc)), ("Тематических меток", len(them)),
            ("Отзывов с тематическим кодом", them["ID отзыва"].nunique()), ("", None),
            ("Отзывы по статусу", None)]
    rows += [("  " + k, v) for k, v in rev.value_counts().items()]
    share = rev.isin(["Требует проверки", "Неоднозначный"]).mean()
    rows += [("  доля на ручную проверку (требует проверки + неоднозначный)", f"{share:.1%}"), ("", None),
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


WIDTHS = {"Отзыв": 70, "Цитата": 60, "Причина": 60, "Пояснение": 90, "Вопрос анкеты": 50,
          "Новая разметка (код · тональность · тип · статус)": 62, "Старая разметка": 45, "Показатель": 60,
          "Опрос": 34, "Название проекта": 34}


def style(ws):
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="305496")
        c.alignment = Alignment(wrap_text=True, vertical="center")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    for i, c in enumerate(ws[1], 1):
        col = get_column_letter(i)
        ws.column_dimensions[col].width = WIDTHS.get(c.value) or min(max(len(str(c.value)) + 4, 14), 28)
        if c.value in WIDTHS:
            for cell in ws[col][1:]:
                cell.alignment = Alignment(wrap_text=True, vertical="top")


def build():
    sample = pd.read_pickle(ROOT / "data" / "prepared" / "pilot_sample.pkl")
    sample = sample.astype(object).where(sample.notna(), None)
    cb = codebook()
    rc = read_labels(sample)
    err = validate(rc, sample, cb)
    if err:
        raise SystemExit("ОШИБКИ:\n" + "\n".join(err))
    reviews = sample[["review_id", "source_sheet", "excel_row"] + ORIG + ["question", "nps_score"]].rename(
        columns={"review_id": "ID отзыва", "source_sheet": "Лист-источник", "excel_row": "Строка в источнике",
                 "question": "Вопрос анкеты", "nps_score": "Оценка 0–10"})
    reviews["Дата"] = pd.to_datetime(reviews["Дата"]).dt.date  # то же значение, но датой, а не текстом
    return {
        "Reviews": reviews,
        "Review_Codes": rc[RC_COLS],
        "Codebook": cb,
        "Quality_Control": quality_control(rc, sample),
        "Просмотр": view(rc, sample),
        "Статистика": stats(rc, sample),
    }


if __name__ == "__main__":
    import sys

    sys.stdout.reconfigure(encoding="utf-8")
    sheets = build()
    out = ROOT / "output" / "пилот_200_отзывов.xlsx"
    out.parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(out, engine="openpyxl") as xw:
        for name, d in sheets.items():
            d.to_excel(xw, sheet_name=name, index=False)
            style(xw.sheets[name])
    print("проверки пройдены;", out.name)
    print(sheets["Статистика"].to_string(index=False, header=False, na_rep=""))
    qc = sheets["Quality_Control"]
    print("\nQuality_Control:", len(qc))
    print(qc["Тип записи"].value_counts().to_string())
