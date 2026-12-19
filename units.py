"""Шаг 3а. Единицы разметки для всей базы и входные файлы для разметчиков.

Единица = (контекст вопроса, текст в нижнем регистре). Одинаковые единицы размечаются один раз.

Выход:
  data/work/units.pkl            все единицы: unit, ctx, text, подсказки, batch (или «пилот»)
  data/work/review_units.pkl     review_id -> unit
  data/work/bNN.txt              входные файлы для разметки
  data/work/примеры_пилота.txt   200 размеченных примеров из пилота
"""
import re

import pandas as pd

from load import ROOT, TAG_COLS

WORK = ROOT / "data" / "work"
PRODUCT = {"BHT / NPS / Авто": "Авто", "BHT / NPS / ОТ": "ОТ", "BHT / NPS / Пеш. маршруты": "Пешик",
           "BHT / NPS / Карта": "Карта", "BHT / NPS / Справочник": "Справочник"}
CHUNK_CHARS = 27000  # размер одного файла контекста «общий»


def ctx_of(proj, date):
    if proj in PRODUCT:
        return PRODUCT[proj]
    if proj == "BHT":
        return "зачем" if str(date)[:7] == "2023-08" else "не понравилось"
    return "общий"


def one_line(s):
    return re.sub(r"\s+", " ", s).strip()


def scores(g):
    vals = set(int(x) for x in g["nps_score"].dropna())
    for note in g["nps_note"].dropna():
        m = re.search(r"оценками: ([\d, ]+)", note)
        if m:
            vals |= {int(x) for x in m.group(1).split(",")}
    if not vals:
        return None
    return str(min(vals)) if len(vals) == 1 else f"{min(vals)}–{max(vals)}"


def old_hint(g):
    seen = []
    for r in g.to_dict("records"):
        tone = r["Хвалят или ругают/предлагают"]
        if not tone:
            continue
        parts = [tone]
        for label, c in (("хв", TAG_COLS[0]), ("руг", TAG_COLS[1])):
            if r[c]:
                parts.append(f"{label}[{one_line(r[c])}]")
        h = " ".join(parts)
        if h not in seen:
            seen.append(h)
    return " // ".join(seen[:3]) or None


def build():
    df = pd.read_pickle(ROOT / "data" / "prepared" / "reviews_prepared.pkl")
    df = df.astype(object).where(df.notna(), None)
    df["ctx"] = [ctx_of(p, d) for p, d in zip(df["Название проекта"], df["Дата"])]
    rows = []
    for (ctx, key), g in df.groupby(["ctx", "text_key"], sort=False):
        rows.append({"ctx": ctx, "text_key": key, "text": g["Отзыв"].iloc[0], "n_rows": len(g),
                     "score": scores(g), "old": old_hint(g), "len": len(g["Отзыв"].iloc[0])})
    u = pd.DataFrame(rows)
    order = {c: i for i, c in enumerate(["Авто", "ОТ", "Пешик", "Карта", "Справочник", "зачем", "не понравилось", "общий"])}
    u = u.sort_values(["ctx", "text_key"], key=lambda s: s.map(order) if s.name == "ctx" else s).reset_index(drop=True)
    u.insert(0, "unit", range(1, len(u) + 1))
    uid = {(c, k): n for c, k, n in zip(u["ctx"], u["text_key"], u["unit"])}
    df["unit"] = [uid[(c, k)] for c, k in zip(df["ctx"], df["text_key"])]

    # единицы, уже размеченные в пилоте
    pilot = pd.read_csv(ROOT / "data" / "labels" / "pilot_200_ids.csv")  # какие 200 отзывов вошли в пилот
    rid2unit = dict(zip(df["review_id"], df["unit"]))
    pilot_units = {rid2unit[r] for r in pilot["review_id"]}

    # разбиение на файлы
    batch, b = {}, 0
    for ctx in ["Авто", "ОТ", "Пешик", "Карта", "Справочник"]:
        b += 1
        for n in u.loc[u["ctx"] == ctx, "unit"]:
            batch[n] = b
    b += 1
    for n in u.loc[u["ctx"].isin(["зачем", "не понравилось"]), "unit"]:
        batch[n] = b
    b += 1
    acc = 0
    for n, ln in zip(u.loc[u["ctx"] == "общий", "unit"], u.loc[u["ctx"] == "общий", "len"]):
        if n in pilot_units:
            batch[n] = b
            continue
        if acc + ln > CHUNK_CHARS:
            b, acc = b + 1, 0
        acc += ln
        batch[n] = b
    u["batch"] = [("пилот" if n in pilot_units else f"b{batch[n]:02d}") for n in u["unit"]]
    return df, u, pilot, rid2unit


def line(r):
    head = r["ctx"] + (f" оц={r['score']}" if r["score"] else "")
    old = f" || стар: {r['old']}" if r["old"] else ""
    return f"{r['unit']}. [{head}] {one_line(r['text'])}{old}"


def write(df, u, pilot, rid2unit):
    WORK.mkdir(parents=True, exist_ok=True)
    for f in WORK.glob("b*.txt"):
        f.unlink()
    u.to_pickle(WORK / "units.pkl")
    df[["review_id", "unit", "ctx"]].to_pickle(WORK / "review_units.pkl")
    for b, g in u[u["batch"] != "пилот"].groupby("batch"):
        (WORK / f"{b}.txt").write_text("\n".join(line(r) for r in g.to_dict("records")) + "\n", encoding="utf-8")

    # примеры пилота: входная строка + строки разметки
    n2unit = {n: rid2unit[r] for n, r in zip(pilot["n"], pilot["review_id"])}
    lab = {}
    for ln in (ROOT / "data" / "labels" / "pilot_200.txt").read_text(encoding="utf-8").splitlines():
        if ln and not ln.startswith("#"):
            n, rest = ln.split("|", 1)
            if rest not in lab.setdefault(n2unit[int(n)], []):
                lab[n2unit[int(n)]].append(rest)
    by_unit = u.set_index("unit")
    out = ["# 200 размеченных примеров из пилота (разметка проверена заказчиком).",
           "# Сначала входная строка, под ней строки разметки без номера: код|тональность|тип|статус|цитата|причина", ""]
    pl = []
    for unit, rows in lab.items():
        r = by_unit.loc[unit].to_dict()
        r["unit"] = unit
        pl.append((unit, rows))
        out.append(line(r))
        out += ["    " + x for x in rows]
    (WORK / "примеры_пилота.txt").write_text("\n".join(out) + "\n", encoding="utf-8")
    # разметка пилота в общем формате
    full = ROOT / "data" / "labels" / "full"
    full.mkdir(parents=True, exist_ok=True)
    (full / "пилот.txt").write_text(
        "\n".join(f"{unit}|{x}" for unit, rows in pl for x in rows) + "\n", encoding="utf-8")


if __name__ == "__main__":
    import sys

    sys.stdout.reconfigure(encoding="utf-8")
    df, u, pilot, rid2unit = build()
    write(df, u, pilot, rid2unit)
    print("отзывов:", len(df), "| единиц:", len(u), "| из пилота:", (u["batch"] == "пилот").sum())
    print(u.groupby("batch").agg(единиц=("unit", "size"), символов=("len", "sum"),
                                 c=("unit", "min"), по=("unit", "max")).to_string())
