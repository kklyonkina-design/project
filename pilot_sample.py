"""Шаг 2а. Выборка для пилота: 200 уникальных отзывов, пропорционально опросам (минимум 6 на опрос),
внутри опроса — пропорционально доле с полной старой разметкой. Зерно фиксировано."""
import pandas as pd

from load import ROOT

N, MIN_PER, SEED = 200, 6, 42
PREP = ROOT / "data" / "prepared"


def sample():
    df = pd.read_pickle(PREP / "reviews_prepared.pkl")
    u = df.drop_duplicates("dup_group").copy()
    u["has_old"] = u["old_state"] == "полностью"
    sizes = u["Название проекта"].value_counts()
    quota = (sizes / sizes.sum() * N).round().clip(lower=MIN_PER).astype(int)
    while quota.sum() > N:  # лишнее снимаем с самых крупных
        quota[quota.idxmax()] -= 1
    parts = []
    for proj, q in quota.items():
        g = u[u["Название проекта"] == proj]
        n_old = round(q * g["has_old"].mean())
        for flag, n in ((True, n_old), (False, q - n_old)):
            gg = g[g["has_old"] == flag]
            parts.append(gg.sample(min(n, len(gg)), random_state=SEED))
    s = pd.concat(parts).sort_values("review_id").reset_index(drop=True)
    s.insert(0, "n", range(1, len(s) + 1))
    return s


if __name__ == "__main__":
    import sys

    sys.stdout.reconfigure(encoding="utf-8")
    s = sample()
    s.to_pickle(PREP / "pilot_sample.pkl")
    s[["n", "review_id"]].to_csv(ROOT / "data" / "labels" / "pilot_200_ids.csv", index=False, encoding="utf-8")
    print(len(s), "отзывов;", s["has_old"].sum(), "со старой разметкой")
    print(s["Название проекта"].value_counts().to_string())
    print("длина: медиана", s.len_real.median(), "| макс", s.len_real.max(), "| сумма", s.len_real.sum())
