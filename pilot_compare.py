import sys, re; sys.path.insert(0,'src')
from load import *
from pilot_build import *
import pandas as pd
t = pd.read_excel(raw_path(TREE), sheet_name="Теги", header=None, dtype=object).iloc[1:]
m = {}
for tag, l1, l2 in t.itertuples(index=False):
    if isinstance(tag, str) and isinstance(l1, str):
        m[tag.strip().lower()] = (l1.strip(), l2.strip() if isinstance(l2, str) else None)
sample = pd.read_pickle(ROOT/"data/prepared/pilot_sample.pkl")
sample = sample.astype(object).where(sample.notna(), None)
rc = read_labels(sample)
new1 = rc[rc["Уровень 1"].notna()].groupby("ID отзыва")["Уровень 1"].agg(set).to_dict()
new2 = rc[rc["Уровень 1"].notna()].groupby("ID отзыва").apply(lambda g: set(zip(g["Уровень 1"], g["Уровень 2"]))).to_dict()
full = part = none = notr = 0; rows=[]
for r in sample.to_dict("records"):
    tags = []
    for c in TAG_COLS:
        if r[c]: tags += [x.strip().lower() for x in re.split(r"[,\n]+", r[c]) if x.strip()]
    if not tags: continue
    old = {m[x] for x in tags if x in m}
    old1 = {a for a, b in old}
    n1 = new1.get(r["review_id"], set())
    if not old1: notr += 1; kind = "нет перевода"
    elif old1 <= n1: full += 1; kind = "совпало"
    elif old1 & n1: part += 1; kind = "частично"
    else: none += 1; kind = "не совпало"
    if kind != "совпало":
        rows.append((kind, r["n"], r["Отзыв"][:75], tags, sorted(old), sorted(new2.get(r["review_id"], []), key=str)))
print("с тэгами:", full+part+none+notr, "| совпало:", full, "| частично:", part, "| не совпало:", none, "| тэг без перевода:", notr)
for x in rows: print(x)
