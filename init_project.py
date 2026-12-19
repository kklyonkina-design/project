"""Раскладывает рабочие файлы навыка в папку проекта. Существующие файлы не перезаписывает.

Запуск: python init_project.py <папка проекта>
"""
import shutil
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
TEMPLATE = Path(__file__).resolve().parents[1] / "project-template"
SOURCES = ["Обратная_связь_пользователей_2ГИС.xlsx", "Дерево кодов.xlsx"]


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Укажите папку проекта: python init_project.py <папка>")
    target = Path(sys.argv[1]).resolve()
    target.mkdir(parents=True, exist_ok=True)
    copied, kept = 0, 0
    for src in TEMPLATE.rglob("*"):
        if src.is_dir():
            continue
        dst = target / src.relative_to(TEMPLATE)
        if dst.exists():
            kept += 1
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        copied += 1
    for d in ("data/labels/full", "data/work", "output"):
        (target / d).mkdir(parents=True, exist_ok=True)
    print(f"Скопировано файлов: {copied}; уже были и не тронуты: {kept}")
    import unicodedata
    have = {unicodedata.normalize("NFC", p.name) for d in (target, target / "data" / "raw") if d.exists() for p in d.iterdir()}
    for name in SOURCES:
        print(("есть:   " if unicodedata.normalize("NFC", name) in have else "НЕТ:    ") + name)


if __name__ == "__main__":
    main()
