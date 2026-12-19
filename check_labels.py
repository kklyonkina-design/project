"""Проверка файлов разметки. Запуск: python src/check_labels.py b03   (или без аргумента — все файлы)

Читает data/labels/full/<batch>*.txt, сверяет с data/work/units.pkl и печатает ошибки.
"""
import re
import sys

import pandas as pd

from load import ROOT
from pilot_build import CODES, STATUS, TONE, TYPE

sys.stdout.reconfigure(encoding="utf-8")
FULL = ROOT / "data" / "labels" / "full"
CODES = {**CODES, "BK": ("БК", None)}


def norm(s):
    return re.sub(r"\s+", " ", s).strip()


def read(batch=None):
    """Строки разметки: список (unit, code, tone, type, status, quote, note, файл:строка) и ошибки формата."""
    rows, err = [], []
    files = sorted(FULL.glob(f"{batch}_p*.txt")) if batch else sorted(FULL.glob("*.txt"))
    for f in files:
        for i, ln in enumerate(f.read_text(encoding="utf-8-sig").splitlines(), 1):
            ln = ln.strip()
            if not ln or ln.startswith("#"):
                continue
            p = ln.split("|")
            where = f"{f.name}:{i}"
            if len(p) != 7:
                err.append(f"{where}: полей {len(p)}, нужно 7: {ln[:80]}")
                continue
            if not p[0].strip().isdigit():
                err.append(f"{where}: номер не число: {ln[:60]}")
                continue
            rows.append((int(p[0]), p[1].strip(), p[2].strip(), p[3].strip(), p[4].strip(),
                         p[5].strip(), p[6].strip(), where))
    # файлы «zz_…» — правки после сверки: их строки заменяют всю прежнюю разметку тех же номеров
    fixed = {r[0] for r in rows if r[7].startswith("zz")}
    rows = [r for r in rows if r[0] not in fixed or r[7].startswith("zz")]
    return rows, err


def check(batch=None):
    u = pd.read_pickle(ROOT / "data" / "work" / "units.pkl")
    text = {n: norm(t) for n, t in zip(u["unit"], u["text"])}
    want = set(u.loc[u["batch"] == batch, "unit"]) if batch else set(u["unit"])
    rows, err = read(batch)
    seen, by = set(), {}
    for n, code, tone, typ, st, quote, note, where in rows:
        if n not in text:
            err.append(f"{where}: номера {n} нет")
            continue
        if batch and n not in want:
            err.append(f"{where}: номер {n} не из файла {batch}")
            continue
        by.setdefault(n, []).append((code, tone, typ, st))
        if code != "-" and code not in CODES:
            err.append(f"{where}: неизвестный код {code!r}")
        if tone not in TONE:
            err.append(f"{where}: тональность {tone!r} (нужно p, n, 0 или пусто)")
        if typ not in TYPE:
            err.append(f"{where}: тип {typ!r} (нужно П, Ж, Р, В, О или пусто)")
        if st not in STATUS:
            err.append(f"{where}: статус {st!r}")
            continue
        if code != "-":
            if st not in ("R", "C"):
                err.append(f"{where}: код {code} при статусе {st} (с кодом только R или C)")
            if not tone or not typ:
                err.append(f"{where}: у строки с кодом нет тональности или типа")
            if code == "TR" and st != "C":
                err.append(f"{where}: TR всегда со статусом C")
        else:
            if st in ("R", "C"):
                err.append(f"{where}: статус {st} без кода")
            if st in ("E", "A") and (tone or typ):
                err.append(f"{where}: у статуса {st} тональность и тип пустые")
            if st == "G" and (not tone or not typ):
                err.append(f"{where}: у общего отзыва нужны тональность и тип")
        if st in ("C", "A") and not note:
            err.append(f"{where}: статус {st} без причины")
        if quote != "*" and norm(quote) not in text[n]:
            err.append(f"{where}: цитаты нет в тексте дословно: {quote[:70]!r}")
        k = (n, code, tone, typ)
        if k in seen:
            err.append(f"{where}: дубль метки {code} {tone} {typ} у номера {n}")
        seen.add(k)
    for n, labs in by.items():
        if any(c == "-" for c, *_ in labs) and len(labs) > 1:
            err.append(f"номер {n}: строка без кода стоит рядом с другими строками")
    missing = sorted(want - set(by))
    if missing:
        err.append(f"не размечено {len(missing)} номеров: {missing[:40]}{' …' if len(missing) > 40 else ''}")
    return rows, err, len(want), len(by)


if __name__ == "__main__":
    batch = sys.argv[1] if len(sys.argv) > 1 else None
    rows, err, want, done = check(batch)
    print(f"{batch or 'все файлы'}: размечено {done} из {want}, строк {len(rows)}, ошибок {len(err)}")
    for e in err[:80]:
        print("  " + e)
    sys.exit(1 if err else 0)
