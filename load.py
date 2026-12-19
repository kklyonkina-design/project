"""Загрузка и нормализация листа «Таблица ОС» базы отзывов 2ГИС."""
import unicodedata
import warnings
from pathlib import Path

import pandas as pd

warnings.filterwarnings("ignore", message="Unknown extension is not supported")

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"


def raw_path(name):
    """Ищет исходник в data/raw, иначе в корне проекта (сравнение с учётом Unicode-нормализации)."""
    want = unicodedata.normalize("NFC", name)
    for d in (RAW, ROOT):
        if d.exists():
            for p in d.iterdir():
                if unicodedata.normalize("NFC", p.name) == want:
                    return p
    raise FileNotFoundError(name)


DB = "Обратная_связь_пользователей_2ГИС.xlsx"
TREE = "Дерево кодов.xlsx"

TONE_COLS = ["Хвалят или ругают/предлагают", "Хвалят", "Ругают/предлагают"]
CAT_COLS = [
    "Хвалят (категории)",
    "Ругают / предлагают (категории)",
    "Ругают / предлагают (категории текст)",
]
TAG_COLS = ["Хвалят (тэги)", "Ругают / предлагают (тэги)"]


def _clean(x):
    if pd.isna(x):
        return None
    s = str(x).strip()
    return s or None


def load(path=None, sheet="Таблица ОС"):
    path = path or raw_path(DB)
    df = pd.read_excel(path, sheet_name=sheet, header=2, dtype=object)
    df = df.loc[:, [c for c in df.columns if not str(c).startswith("Unnamed")]]
    df.columns = [str(c).strip() for c in df.columns]
    for c in df.columns:
        df[c] = df[c].map(_clean)
    df["excel_row"] = df.index + 4
    df = df[df["Отзыв"].notna()].copy()
    df["len_real"] = df["Отзыв"].str.len()
    return df


def label_state(df):
    has_tone = df[TONE_COLS].notna().any(axis=1)
    has_cat = df[CAT_COLS].notna().any(axis=1)
    has_tag = df[TAG_COLS].notna().any(axis=1)
    state = pd.Series("частично", index=df.index)
    state[~has_tone & ~has_cat & ~has_tag] = "пусто"
    state[has_tone & ~has_cat & ~has_tag] = "только тональность"
    state[has_tone & has_cat & has_tag] = "полностью"
    return state


if __name__ == "__main__":
    df = load()
    print("строк:", len(df))
    print("колонки:", list(df.columns))
    st = label_state(df)
    print(st.value_counts().to_string())
    print()
    print(df.loc[st == "пусто", "Название проекта"].value_counts().to_string())
    print("\nуникальных текстов:", df["Отзыв"].nunique())
