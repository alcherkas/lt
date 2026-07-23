#!/usr/bin/env python3
"""Скачивает словарные источники kaikki.org в data/raw/ (сжатыми, идемпотентно).

- kaikki-lt.jsonl.gz  — литовский extract английского Викисловаря
  (леммы, парадигмы с ударениями, IPA, английские глоссы)
- kaikki-ru-lt.jsonl.gz — литовский extract русского Викисловаря
  (русские переводы)
"""
import gzip
import shutil
import urllib.request
from pathlib import Path

RAW = Path(__file__).resolve().parent.parent / "data" / "raw"

SOURCES = {
    "kaikki-lt.jsonl.gz": (
        "https://kaikki.org/dictionary/Lithuanian/"
        "kaikki.org-dictionary-Lithuanian.jsonl"
    ),
    "kaikki-ru-lt.jsonl.gz": (
        "https://kaikki.org/ruwiktionary/%D0%9B%D0%B8%D1%82%D0%BE%D0%B2%D1%81"
        "%D0%BA%D0%B8%D0%B9/kaikki.org-dictionary-%D0%9B%D0%B8%D1%82%D0%BE%D0"
        "%B2%D1%81%D0%BA%D0%B8%D0%B9.jsonl"
    ),
}


def fetch(name: str, url: str) -> None:
    dest = RAW / name
    if dest.exists():
        print(f"[skip] {name} уже скачан ({dest.stat().st_size:,} байт)")
        return
    tmp = dest.with_suffix(".tmp")
    print(f"[get ] {url}")
    with urllib.request.urlopen(url) as resp, gzip.open(tmp, "wb") as out:
        shutil.copyfileobj(resp, out)
    tmp.rename(dest)
    print(f"[ok  ] {name} ({dest.stat().st_size:,} байт)")


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    for name, url in SOURCES.items():
        fetch(name, url)


if __name__ == "__main__":
    main()
