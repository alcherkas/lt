"""Общие утилиты пайплайна: пути, чтение kaikki, снятие ударений."""
import gzip
import json
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
BUILD = ROOT / "build"
DOCS_DATA = ROOT / "docs" / "data"

# Литовский алфавит (строчные)
LT_LETTERS = set("aąbcčdeęėfghiįyjklmnoprsštuųūvzž")

# Акцентные знаки, которых нет в орфографии: акут, гравис, тильда.
# Точка над i (U+0307) сама по себе часть ė, но сочетание i+U+0307 —
# это акцентированная i, которую надо схлопнуть в обычную i.
_ACCENTS = {"̀", "́", "̃"}


def strip_accents(s: str) -> str:
    """nãmas → namas, namai̇̃ → namai; ą č ę ė į š ų ū ž сохраняются."""
    d = unicodedata.normalize("NFD", s)
    d = "".join(ch for ch in d if ch not in _ACCENTS)
    d = d.replace("i̇", "i")
    return unicodedata.normalize("NFC", d)


def is_lt_word(s: str) -> bool:
    return bool(s) and all(ch in LT_LETTERS for ch in s)


def iter_jsonl_gz(path: Path):
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        for line in fh:
            yield json.loads(line)


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def dump_json(obj, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8"
    )
