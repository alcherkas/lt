#!/usr/bin/env python3
"""Нормализует исходный список словоформ.

Вход:  lietuviu_zodziai_unikalus.csv (одна форма на строку)
Выход: build/01_forms.json           — прошедшие фильтр формы
       build/review_junk.csv         — карантин с колонкой reason
"""
import csv
import unicodedata

from lt_common import BUILD, ROOT, is_lt_word

SRC = ROOT / "lietuviu_zodziai_unikalus.csv"


def main() -> None:
    seen = set()
    forms = []
    junk = []  # (form, reason)
    for line in SRC.read_text(encoding="utf-8").splitlines():
        raw = line.strip()
        if not raw:
            continue
        w = unicodedata.normalize("NFC", raw).lower()
        if w in seen:
            continue
        seen.add(w)
        if not is_lt_word(w):
            junk.append((w, "non_lithuanian_chars"))
        else:
            forms.append(w)

    forms.sort()
    BUILD.mkdir(exist_ok=True)
    import json

    (BUILD / "01_forms.json").write_text(
        json.dumps(forms, ensure_ascii=False, indent=0), encoding="utf-8"
    )
    with open(BUILD / "review_junk.csv", "w", newline="", encoding="utf-8") as fh:
        wr = csv.writer(fh)
        wr.writerow(["form", "reason"])
        wr.writerows(junk)

    print(f"входных строк (уник.): {len(seen)}")
    print(f"прошло фильтр символов: {len(forms)}")
    print(f"в карантине:            {len(junk)}")


if __name__ == "__main__":
    main()
