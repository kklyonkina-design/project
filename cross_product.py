"""Единообразие между пятью продуктовыми опросами: один и тот же текст должен отличаться только кодом продукта."""
import sys
from collections import Counter, defaultdict

import pandas as pd

from check_labels import read
from consistency import loose
from load import ROOT

sys.stdout.reconfigure(encoding="utf-8")
PROD = {"Авто": "AUTO", "ОТ": "OT", "Пешик": "PESH", "Карта": "MAP", "Справочник": "SRCH"}


def table():
    u = pd.read_pickle(ROOT / "data" / "work" / "units.pkl")
    u = u[u["ctx"].isin(PROD)]
    rows, _ = read()
    sig = defaultdict(set)
    for n, code, tone, typ, st, *_ in rows:
        sig[n].add((code, tone, typ, st))
    g = defaultdict(list)
    for n, ctx, text in zip(u["unit"], u["ctx"], u["text"]):
        if n in sig:
            s = frozenset(("PROD" if c == PROD[ctx] else c, t, y, st) for c, t, y, st in sig[n])
            g[loose(text)].append((ctx, n, text, s))
    return g


if __name__ == "__main__":
    g = table()
    multi = {k: v for k, v in g.items() if len(v) > 1}
    bad = {k: v for k, v in multi.items() if len({s for *_, s in v}) > 1}
    print("текстов в 2+ опросах:", len(multi), "| с разной разметкой:", len(bad), "| единиц в них:", sum(map(len, bad.values())))
    lim = int(sys.argv[1]) if len(sys.argv) > 1 else 400
    for k, v in sorted(bad.items(), key=lambda kv: -len(kv[1]))[:lim]:
        c = Counter(s for *_, s in v)
        print(repr(v[0][2][:50]), "|", " ;; ".join(
            f"{'+'.join(' '.join(x for x in t if x) for t in sorted(s))} ×{m} [{','.join(x[0][:2] for x in v if x[3] == s)}]"
            for s, m in c.most_common()))
