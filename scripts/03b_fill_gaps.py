#!/usr/bin/env python3
"""Вмерживает результаты модельных агентов в обогащённый датасет.

build/out_translate_*.json — переводы надёжных (kaikki) лемм;
build/out_triage_*.json    — вердикты ok/fix/junk + переводы для лемм
                             из hunspell/эвристики.

Выход: build/03b_final.json, добавка в build/review_junk.csv
"""
import csv
from collections import defaultdict

from lt_common import BUILD, dump_json, load_json


def main() -> None:
    data = load_json(BUILD / "03_enriched.json")
    stats = defaultdict(int)
    junk_rows = []

    for path in sorted(BUILD.glob("out_translate_*.json")):
        for row in load_json(path):
            e = data.get(row["key"])
            if e is not None and not e.get("ru") and row.get("ru"):
                e["ru"] = row["ru"]
                e["ru_source"] = "model_unverified"
                stats["translated"] += 1

    renames = {}
    for path in sorted(BUILD.glob("out_triage_*.json")):
        for row in load_json(path):
            key = row["key"]
            e = data.get(key)
            if e is None:
                continue
            verdict = row.get("verdict")
            if verdict == "junk":
                for f in e["attested"]:
                    junk_rows.append((f, "model_triage_junk"))
                del data[key]
                stats["junk"] += 1
                continue
            if verdict == "fix":
                e["lemma"] = row["lemma"]
                e["pos"] = row["pos"]
                e["display"] = row["lemma"]
                renames[key] = f'{row["lemma"]}|{row["pos"]}'
                stats["fixed"] += 1
            else:
                stats["ok"] += 1
            if row.get("ru") and not e.get("ru"):
                e["ru"] = row["ru"]
                e["ru_source"] = "model_unverified"

    # переименование исправленных ключей; при коллизии — слить attested
    for old, new in renames.items():
        e = data.pop(old)
        if new in data:
            tgt = data[new]
            tgt["attested"] = sorted(set(tgt["attested"]) | set(e["attested"]))
            if not tgt.get("ru") and e.get("ru"):
                tgt["ru"] = e["ru"]
                tgt["ru_source"] = e.get("ru_source")
            stats["merged_into_existing"] += 1
        else:
            data[new] = e

    # результаты Opus-проверки непроверенных переводов (после переименований,
    # т.к. батчи verify строились по ключам 03b_final)
    for path in sorted(BUILD.glob("out_verify_*.json")):
        for row in load_json(path):
            e = data.get(row["key"])
            if e is None:
                continue
            if row.get("junk"):
                for f in e["attested"]:
                    junk_rows.append((f, "opus_verify_junk"))
                del data[row["key"]]
                stats["verify_junk"] += 1
            elif row.get("ok"):
                e["ru_source"] = "model_checked"
                stats["verify_ok"] += 1
            elif row.get("ru"):
                e["ru"] = row["ru"]
                e["ru_source"] = "model_checked"
                stats["verify_corrected"] += 1

    dump_json(data, BUILD / "03b_final.json")
    if junk_rows:
        with open(BUILD / "review_junk.csv", "a", newline="",
                  encoding="utf-8") as fh:
            csv.writer(fh).writerows(junk_rows)

    for k in sorted(stats):
        print(f"{k:22s} {stats[k]}")
    no_ru = sum(1 for v in data.values() if not v.get("ru"))
    print(f"итого лемм: {len(data)}, без перевода осталось: {no_ru}")


if __name__ == "__main__":
    main()
