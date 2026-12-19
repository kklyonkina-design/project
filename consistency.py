"""Проверка единообразия: почти одинаковые тексты в одном контексте должны быть размечены одинаково.

Сравниваем единицы, у которых совпадает текст без знаков препинания, пробелов и регистра (ё = е).
Запуск: python src/consistency.py        — показать расхождения
"""
import re
import sys
from collections import Counter, defaultdict

import pandas as pd

from check_labels import read
from load import ROOT

sys.stdout.reconfigure(encoding="utf-8")


def loose(s):
    return re.sub(r"[^a-zа-я0-9]+", "", s.lower().replace("ё", "е"))


def groups():
    u = pd.read_pickle(ROOT / "data" / "work" / "units.pkl")
    rows, _ = read()
    sig = defaultdict(set)
    for n, code, tone, typ, st, *_ in rows:
        sig[n].add((code, tone, typ, st))
    g = defaultdict(list)
    for n, ctx, text in zip(u["unit"], u["ctx"], u["text"]):
        if n in sig:
            g[(ctx, loose(text))].append((n, text, frozenset(sig[n])))
    return {k: v for k, v in g.items() if len({s for *_, s in v}) > 1}


if __name__ == "__main__":
    bad = groups()
    print("групп с разной разметкой:", len(bad), "| единиц в них:", sum(len(v) for v in bad.values()))
    for (ctx, _), v in sorted(bad.items(), key=lambda kv: -len(kv[1]))[:60]:
        print(f"[{ctx}]")
        for n, text, s in v:
            lab = "; ".join(" ".join(x for x in t if x) for t in sorted(s))
            print(f"   {n}: {text[:60]!r} -> {lab}")
