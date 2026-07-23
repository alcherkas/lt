#!/usr/bin/env python3
"""Собирает финальные колоды карточек в docs/data/*.js.

- исключает имена собственные (pos=name);
- частотный ранг = число подтверждённых форм в исходном списке;
- склеивает пары профессий м/ж (mokytojas + mokytoja → одна карточка);
- прикрепляет возвратный глагол секцией к базовому (kelti + keltis);
- валидирует схему (глагол: 6 форм × 3 времени или partial; сущ.: полная
  таблица падежей или partial).

Выход: docs/data/{verbs,nouns,adjectives,function_words,meta}.js
"""
import datetime
import json
from collections import defaultdict

from lt_common import BUILD, DOCS_DATA, ROOT, load_json

# Реестр стабильных номеров карточек (для битовой упаковки прогресса
# в localStorage). Append-only: номер выдаётся один раз и НИКОГДА не
# переиспользуется, даже если карточка исчезла из датасета.
REGISTRY_PATH = ROOT / "data" / "card_registry.json"


def assign_numbers(decks):
    reg = load_json(REGISTRY_PATH) if REGISTRY_PATH.exists() else {}
    nxt = max(reg.values(), default=-1) + 1
    fresh = 0
    for name in sorted(decks):
        for c in decks[name]:
            if c["id"] not in reg:
                reg[c["id"]] = nxt
                nxt += 1
                fresh += 1
            c["n"] = reg[c["id"]]
    REGISTRY_PATH.write_text(
        json.dumps(dict(sorted(reg.items(), key=lambda kv: kv[1])),
                   ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(f"реестр номеров: {len(reg)} всего, новых {fresh}")

FUNCTION_POS = {"adv", "pron", "num", "prep", "conj", "particle",
                "intj", "det", "phrase", "prep_phrase"}

FEM_SUFFIX = {"tojas": "toja", "ininkas": "ininkė", "orius": "orė",
              "ėjas": "ėja"}

# управление предлогов (падеж после предлога)
PREP_GOV = {
    "į": "+ Acc", "iš": "+ Gen", "su": "+ Ins", "be": "+ Gen",
    "ant": "+ Gen", "prie": "+ Gen", "nuo": "+ Gen", "iki": "+ Gen",
    "po": "+ Ins/Gen", "per": "+ Acc", "apie": "+ Acc", "pas": "+ Acc",
    "tarp": "+ Gen", "prieš": "+ Acc", "dėl": "+ Gen", "už": "+ Acc/Gen",
    "virš": "+ Gen", "šalia": "+ Gen", "link": "+ Gen", "greta": "+ Gen",
    "anot": "+ Gen", "pagal": "+ Acc", "aplink": "+ Acc",
}

ADJ_COMP_EXCEPTIONS = {"didelis": ("didesnis", "didžiausias"),
                       "mažas": ("mažesnis", "mažiausias"),
                       "geras": ("geresnis", "geriausias")}

# ручные поправки переводов (кривые первые глоссы ru-Викисловаря)
RU_OVERRIDES = {
    "anas|pron": "тот",
}

# карточки-артефакты омографии: формы уже покрыты другой леммой
# (miršti «забывать» без приставки в корпусе не встречается; mirs/miršta —
# формы mirti «умирать», забывание покрыто pamiršti)
DROP_KEYS = {
    "miršti|verb",
}

# --- групповые карточки: закрытые классы, куратированные вручную ---

# числа: количественное (м/ж), собирательное, порядковое (м/ж)
NUMBERS = [
    (1, "vienas", "viena", "vieneri", "pirmas", "pirma", "один"),
    (2, "du", "dvi", "dveji", "antras", "antra", "два"),
    (3, "trys", "trys", "treji", "trečias", "trečia", "три"),
    (4, "keturi", "keturios", "ketveri", "ketvirtas", "ketvirta", "четыре"),
    (5, "penki", "penkios", "penkeri", "penktas", "penkta", "пять"),
    (6, "šeši", "šešios", "šešeri", "šeštas", "šešta", "шесть"),
    (7, "septyni", "septynios", "septyneri", "septintas", "septinta", "семь"),
    (8, "aštuoni", "aštuonios", "aštuoneri", "aštuntas", "aštunta", "восемь"),
    (9, "devyni", "devynios", "devyneri", "devintas", "devinta", "девять"),
    (10, "dešimt", None, None, "dešimtas", "dešimta", "десять"),
    (11, "vienuolika", None, None, "vienuoliktas", None, "одиннадцать"),
    (12, "dvylika", None, None, "dvyliktas", None, "двенадцать"),
    (13, "trylika", None, None, "tryliktas", None, "тринадцать"),
    (14, "keturiolika", None, None, "keturioliktas", None, "четырнадцать"),
    (15, "penkiolika", None, None, "penkioliktas", None, "пятнадцать"),
    (16, "šešiolika", None, None, "šešioliktas", None, "шестнадцать"),
    (17, "septyniolika", None, None, "septynioliktas", None, "семнадцать"),
    (18, "aštuoniolika", None, None, "aštuonioliktas", None, "восемнадцать"),
    (19, "devyniolika", None, None, "devynioliktas", None, "девятнадцать"),
    (20, "dvidešimt", None, None, "dvidešimtas", None, "двадцать"),
    (30, "trisdešimt", None, None, "trisdešimtas", None, "тридцать"),
    (40, "keturiasdešimt", None, None, "keturiasdešimtas", None, "сорок"),
    (50, "penkiasdešimt", None, None, "penkiasdešimtas", None, "пятьдесят"),
    (60, "šešiasdešimt", None, None, "šešiasdešimtas", None, "шестьдесят"),
    (70, "septyniasdešimt", None, None, "septyniasdešimtas", None, "семьдесят"),
    (80, "aštuoniasdešimt", None, None, "aštuoniasdešimtas", None, "восемьдесят"),
    (90, "devyniasdešimt", None, None, "devyniasdešimtas", None, "девяносто"),
    (100, "šimtas", None, None, "šimtasis", None, "сто"),
    (1000, "tūkstantis", None, None, "tūkstantasis", None, "тысяча"),
]
NUM_COLL_RU = {1: "одни", 2: "двое", 3: "трое", 4: "четверо", 5: "пятеро",
               6: "шестеро", 7: "семеро", 8: "восьмеро", 9: "девятеро"}

# семьи местоимений: (id, заголовок, ru, [(lt, ru), ...])
PRONOUN_FAMILIES = [
    ("pers", "Asmeniniai įvardžiai", "личные местоимения", [
        ("aš", "я"), ("tu", "ты"), ("jis", "он"), ("ji", "она"),
        ("mes", "мы"), ("jūs", "вы"), ("jie", "они (м)"), ("jos", "они (ж)"),
    ]),
    ("poss", "Savybiniai įvardžiai", "притяжательные местоимения", [
        ("mano", "мой"), ("tavo", "твой"), ("jo", "его"), ("jos", "её"),
        ("mūsų", "наш"), ("jūsų", "ваш"), ("jų", "их"),
        ("savo", "свой"),
    ]),
    ("dem", "Parodomieji įvardžiai", "указательные местоимения", [
        ("šis / ši", "этот / эта"), ("šitas / šita", "этот (разг.)"),
        ("tas / ta", "тот / та"), ("anas / ana", "вон тот / та"),
        ("toks / tokia", "такой / такая"),
    ]),
    ("int", "Klausiamieji įvardžiai", "вопросительные местоимения", [
        ("kas", "кто? что?"), ("kuris / kuri", "который / -ая"),
        ("koks / kokia", "какой / -ая"), ("kieno", "чей?"),
        ("kiek", "сколько?"), ("kelintas / kelinta", "который по счёту"),
    ]),
    ("indef", "Neapibrėžiamieji įvardžiai", "неопределённые и др.", [
        ("kažkas", "кто-то, что-то"), ("niekas", "никто, ничто"),
        ("viskas", "всё"), ("visi / visos", "все"),
        ("kiekvienas", "каждый"), ("joks / jokia", "никакой"),
        ("kitas / kita", "другой"), ("pats / pati", "сам / сама"),
        ("abu / abi", "оба / обе"),
    ]),
]

# склонение личных местоимений (Kas/Ko/Kam/Ką/Kuo/Kur)
PERS_DECLENSION = [
    ("aš", "manęs", "man", "mane", "manimi", "manyje"),
    ("tu", "tavęs", "tau", "tave", "tavimi", "tavyje"),
    ("jis", "jo", "jam", "jį", "juo", "jame"),
    ("ji", "jos", "jai", "ją", "ja", "joje"),
    ("mes", "mūsų", "mums", "mus", "mumis", "mumyse"),
    ("jūs", "jūsų", "jums", "jus", "jumis", "jumyse"),
    ("jie", "jų", "jiems", "juos", "jais", "juose"),
    ("jos", "jų", "joms", "jas", "jomis", "jose"),
]


RU_ORD = {1: "первый", 2: "второй", 3: "третий", 4: "четвёртый", 5: "пятый",
          6: "шестой", 7: "седьмой", 8: "восьмой", 9: "девятый",
          10: "десятый", 11: "одиннадцатый", 12: "двенадцатый",
          13: "тринадцатый", 14: "четырнадцатый", 15: "пятнадцатый",
          16: "шестнадцатый", 17: "семнадцатый", 18: "восемнадцатый",
          19: "девятнадцатый", 20: "двадцатый", 30: "тридцатый",
          40: "сороковой", 50: "пятидесятый", 60: "шестидесятый",
          70: "семидесятый", 80: "восьмидесятый", 90: "девяностый",
          100: "сотый", 1000: "тысячный"}


def coll_fem(coll):
    """vieneri→vienerios, dveji→dvejos, treji→trejos."""
    if coll.endswith("eri"):
        return coll + "os"
    if coll.endswith("eji"):
        return coll[:-1] + "os"
    return None


def build_group_cards(data):
    """Групповые карточки чисел и семей местоимений; возвращает
    (карточки, ключи поглощённых одиночных карточек)."""
    cards = []
    removed = set()

    def take(lemma, poses):
        att = []
        for p in poses:
            k = f"{lemma}|{p}"
            if k in data:
                att += data[k]["attested"]
                removed.add(k)
        return att

    for i, (val, card, fem, coll, ordm, ordf, ru) in enumerate(NUMBERS):
        members = {m for m in (card, fem, coll, ordm, ordf) if m}
        if coll and coll_fem(coll):
            members.add(coll_fem(coll))
        attested = []
        for m in members:
            attested += take(m, ("num", "adj", "pron", "det"))
        if not attested and val > 10:
            continue  # редких чисел без подтверждения в корпусе не создаём
        rows = [["kiekinis (сколько?)",
                 card + (f" / {fem}" if fem and fem != card else ""), ru]]
        if coll:
            cf = coll_fem(coll)
            rows.append(["kuopinis (собир.)",
                         coll + (f" / {cf}" if cf else ""),
                         NUM_COLL_RU.get(val, "")])
        if ordm:
            of = ordf or (ordm[:-1] + "a" if ordm.endswith("as") else None)
            rows.append(["kelintinis (какой по счёту?)",
                         ordm + (f" / {of}" if of else ""),
                         RU_ORD.get(val, "")])
        cards.append({
            "id": f"grp_num_{val}", "lt": card, "plain": card, "pos": "num",
            "ru": ru, "tag": str(val), "freq": 6000 - i,
            "forms": sorted(set(attested) | {m.lower() for m in members}),
            "grp": {"head": ["", "", ""], "rows": rows},
        })

    ru_by_member = {}
    for i, (fid, title, ru, members) in enumerate(PRONOUN_FAMILIES):
        attested = []
        for lt, mru in members:
            for token in lt.split(" / "):
                attested += take(token, ("pron", "det"))
            ru_by_member[lt.split(" / ")[0]] = mru
        if fid == "pers":
            head = ["Kas?", "Ko?", "Kam?", "Ką?", "Kuo?", "Kur?"]
            rows = [[f"{r[0]} · {ru_by_member.get(r[0], '')}", *r[1:]]
                    for r in PERS_DECLENSION]
            attested += [f for r in PERS_DECLENSION for f in r]
        else:
            head = ["", ""]
            rows = [[lt, mru] for lt, mru in members]
        cards.append({
            "id": f"grp_pron_{fid}", "lt": title, "plain": title.lower(),
            "pos": "pron", "ru": ru, "freq": 7000 - i,
            "forms": sorted(set(f.lower() for f in attested)),
            "grp": {"head": head, "rows": rows},
        })
    return cards, removed


def adj_degrees(lemma):
    if lemma in ADJ_COMP_EXCEPTIONS:
        return ADJ_COMP_EXCEPTIONS[lemma]
    for end in ("as", "us"):
        if lemma.endswith(end):
            stem = lemma[: -len(end)]
            return stem + "esnis", stem + "iausias"
    return None, None


def base_card(key, e):
    card = {
        "id": key,
        "lt": e.get("display") or e["lemma"],
        "plain": e["lemma"],
        "pos": e["pos"],
        "ru": e.get("ru"),
        "ipa": e.get("ipa"),
        "en": e.get("en"),
        "freq": len(e["attested"]),
        "forms": e["attested"],
    }
    if e.get("ru_source") == "model_unverified":
        card["ru_unverified"] = True
    if e.get("partial") or not e.get("ipa"):
        pass
    return card


def build_verb(key, e):
    c = base_card(key, e)
    t = e.get("tenses")
    if t:
        c["pres"], c["past"], c["fut"] = t["pres"], t["past"], t["fut"]
        if t.get("freq"):
            c["iter"] = t["freq"]
        if e.get("tenses_source") == "rules":
            c["gen_table"] = True
    else:
        c["partial"] = True
    parts = e.get("parts")
    if parts and parts[1] and parts[2]:
        c["parts"] = parts
    if e.get("group"):
        c["group"] = e["group"]
    return c


def build_noun(key, e):
    c = base_card(key, e)
    if e.get("gender"):
        c["g"] = e["gender"]
    if e.get("cases"):
        c["cases"] = e["cases"]
    else:
        c["partial"] = True
    return c


def build_adj(key, e):
    c = base_card(key, e)
    if e.get("adj_forms"):
        c["af"] = e["adj_forms"]
    comp, sup = adj_degrees(e["lemma"])
    if comp:
        c["comp"], c["sup"] = comp, sup
    return c


def build_function(key, e):
    c = base_card(key, e)
    if e["pos"] == "prep" and e["lemma"] in PREP_GOV:
        c["gov"] = PREP_GOV[e["lemma"]]
    return c


def validate(cards, pos):
    bad = []
    for c in cards:
        if pos == "verb" and not c.get("partial"):
            if not all(len(c.get(t, [])) == 6 and all(c[t]) for t in
                       ("pres", "past", "fut")):
                bad.append(c["id"])
        if pos == "noun" and not c.get("partial"):
            cs = c.get("cases", {})
            if len(cs.get("sg", {})) < 6 or len(cs.get("pl", {})) < 6:
                bad.append(c["id"])
    return bad


def main() -> None:
    src = BUILD / "03b_final.json"
    if not src.exists():
        src = BUILD / "03_enriched.json"
        print("ВНИМАНИЕ: 03b_final.json нет, беру 03_enriched.json")
    data = load_json(src)
    data = {k: v for k, v in data.items()
            if v["pos"] != "name" and k not in DROP_KEYS}
    for k, ru in RU_OVERRIDES.items():
        if k in data:
            data[k]["ru"] = ru
            data[k].pop("ru_source", None)

    # пары профессий: mokytojas (m) + mokytoja (f) → одна карточка
    fem_merged = set()
    for key, e in list(data.items()):
        if e["pos"] != "noun":
            continue
        for m_suf, f_suf in FEM_SUFFIX.items():
            if e["lemma"].endswith(m_suf):
                f_key = f'{e["lemma"][: -len(m_suf)] + f_suf}|noun'
                fe = data.get(f_key)
                if fe:
                    e["fem"] = {
                        "lt": fe.get("display") or fe["lemma"],
                        "cases": fe.get("cases"),
                        "ipa": fe.get("ipa"),
                    }
                    e["attested"] = sorted(
                        set(e["attested"]) | set(fe["attested"]))
                    fem_merged.add(f_key)
    for k in fem_merged:
        del data[k]

    # возвратные глаголы → секция базового глагола
    refl_merged = set()
    for key, e in list(data.items()):
        if e["pos"] == "verb" and e["lemma"].endswith("tis"):
            base_key = f'{e["lemma"][:-3]}ti|verb'
            be = data.get(base_key)
            if be:
                t = e.get("tenses")
                be["refl"] = {
                    "lt": e.get("display") or e["lemma"],
                    "ru": e.get("ru"),
                    "tenses": ({k2: t[k2] for k2 in ("pres", "past", "fut")}
                               if t else None),
                }
                be["attested"] = sorted(
                    set(be["attested"]) | set(e["attested"]))
                refl_merged.add(key)
    for k in refl_merged:
        del data[k]

    # групповые карточки (числа, семьи местоимений) поглощают одиночные
    group_cards, grouped_keys = build_group_cards(data)
    for k in grouped_keys:
        del data[k]
    print(f"групповых карточек: {len(group_cards)}, "
          f"поглощено одиночных: {len(grouped_keys)}")

    decks = defaultdict(list)
    decks["function_words"].extend(group_cards)
    for key, e in sorted(data.items()):
        pos = e["pos"]
        if pos == "verb":
            card = build_verb(key, e)
            if e.get("refl"):
                card["refl"] = e["refl"]
            decks["verbs"].append(card)
        elif pos == "noun":
            card = build_noun(key, e)
            if e.get("fem"):
                card["fem"] = e["fem"]
            decks["nouns"].append(card)
        elif pos == "adj":
            decks["adjectives"].append(build_adj(key, e))
        elif pos in FUNCTION_POS:
            decks["function_words"].append(build_function(key, e))

    DOCS_DATA.mkdir(parents=True, exist_ok=True)
    for cards in decks.values():
        cards.sort(key=lambda c: (-c["freq"], c["plain"]))
    assign_numbers(decks)
    meta = {"built": datetime.date.today().isoformat(), "decks": {}}
    for name, cards in decks.items():
        bad = validate(cards, "verb" if name == "verbs"
                       else "noun" if name == "nouns" else "-")
        if bad:
            print(f"!! {name}: схема нарушена у {len(bad)}: {bad[:8]}")
        payload = json.dumps(cards, ensure_ascii=False,
                             separators=(",", ":"))
        (DOCS_DATA / f"{name}.js").write_text(
            f'window.DECKS = window.DECKS || {{}};\n'
            f'window.DECKS.{name} = {payload};\n', encoding="utf-8")
        meta["decks"][name] = len(cards)
        print(f"{name:16s} {len(cards):5d} карточек")
    (DOCS_DATA / "meta.js").write_text(
        f"window.DECKS_META = {json.dumps(meta, ensure_ascii=False)};\n",
        encoding="utf-8")


if __name__ == "__main__":
    main()
