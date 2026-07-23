#!/usr/bin/env python3
"""Разрешает каждую словоформу в лемму + часть речи по kaikki (en-Викисловарь).

Слои:
  1) форма — сама лемма в kaikki;
  2) форма найдена в обратном индексе парадигм kaikki (forms[]);
  3) отрицательные приставки ne-/nebe- → повторный поиск базы (глаголы);
  4) spaCy lt_core_news_md — лемма принимается, если есть в kaikki-en
     или в ru-Викисловаре (kaikki-ru);
  5) simplemma — то же условие;
  6) форма сама — заголовок ru-Викисловаря (леммы, которых нет в kaikki-en);
  7) кросс-валидация: ≥2 разных форм сходятся к одной spaCy-лемме
     с корректным словарным окончанием → принять с флагом heuristic;
  8) hunspell lt (LibreOffice, ~86 тыс. корней): нераспознанное → мусор,
     распознанное → лемма из стема (глаголам возвращается приставка);
  9) не разрешено → review_junk.csv (reason=unlemmatizable).

Выход: build/02_lemmas.json      — {лемма|pos: {lemma, pos, attested, ...}}
       build/review_conflicts.csv — формы с несколькими леммами-кандидатами
       build/02_unresolved.json   — остаток для ручного разбора
"""
import csv
from collections import Counter, defaultdict

from lt_common import BUILD, RAW, dump_json, is_lt_word, iter_jsonl_gz, load_json, strip_accents

# Части речи, из которых делаем карточки
CONTENT_POS = {
    "verb", "noun", "adj", "adv", "pron", "num", "prep", "conj",
    "particle", "intj", "det", "name", "phrase", "prep_phrase",
}
# Служебные значения в forms[], не являющиеся словоформами
SKIP_FORM_TAGS = {"table-tags", "inflection-template", "class", "romanization"}


def is_form_of(entry):
    """Статья-перенаправление словоформы: все значения — form-of."""
    senses = entry.get("senses") or []
    return bool(senses) and all(
        s.get("form_of") or "form-of" in (s.get("tags") or [])
        for s in senses
    )


def build_indexes():
    lemma_index = defaultdict(set)  # plain lemma -> {(word, pos)}
    form_index = defaultdict(set)   # plain form  -> {(word, pos)}
    for e in iter_jsonl_gz(RAW / "kaikki-lt.jsonl.gz"):
        pos = e.get("pos")
        if pos not in CONTENT_POS:
            continue
        word = e["word"]
        plain = strip_accents(word).lower()
        if not is_lt_word(plain):
            continue
        if is_form_of(e):
            # apgavo (past of apgauti) → форма леммы apgauti
            for s in e["senses"]:
                for fo in s.get("form_of") or []:
                    target = strip_accents(fo.get("word", "")).lower()
                    if is_lt_word(target):
                        form_index[plain].add((fo["word"], pos))
            continue
        lemma_index[plain].add((word, pos))
        for f in e.get("forms", []):
            tags = set(f.get("tags", []))
            if tags & SKIP_FORM_TAGS:
                continue
            pf = strip_accents(f.get("form", "")).lower()
            if is_lt_word(pf):
                form_index[pf].add((word, pos))
    return lemma_index, form_index


def build_ru_index():
    """Заголовки русского Викисловаря: plain-слово → {(word, pos)}."""
    ru_index = defaultdict(set)
    for e in iter_jsonl_gz(RAW / "kaikki-ru-lt.jsonl.gz"):
        pos = e.get("pos")
        if pos not in CONTENT_POS or is_form_of(e) \
                or "form-of" in (e.get("tags") or []):
            continue
        word = e["word"]
        plain = strip_accents(word).lower()
        if is_lt_word(plain):
            ru_index[plain].add((word, pos))
    return ru_index


# spaCy UPOS → kaikki pos
UPOS_MAP = {
    "NOUN": "noun", "VERB": "verb", "ADJ": "adj", "ADV": "adv",
    "PRON": "pron", "NUM": "num", "ADP": "prep", "CCONJ": "conj",
    "SCONJ": "conj", "PART": "particle", "INTJ": "intj",
    "PROPN": "name", "DET": "det",
}


def kaikki_lookup(form, lemma_index, form_index):
    """Слои 1–2: вернуть кандидатов (word, pos) и имя слоя."""
    if form in lemma_index:
        return lemma_index[form], "kaikki_lemma"
    if form in form_index:
        return form_index[form], "kaikki_form"
    return None, None


def neg_prefix_lookup(form, lemma_index, form_index):
    """Слой 3: nebegali → gali → galėti. Только глагольные кандидаты."""
    for pref in ("nebe", "ne"):
        if form.startswith(pref) and len(form) - len(pref) >= 3:
            cands, _ = kaikki_lookup(form[len(pref):], lemma_index, form_index)
            if cands:
                verbs = {(w, p) for w, p in cands if p == "verb"}
                if verbs:
                    return verbs, f"neg_prefix_{pref}"
    return None, None


# Глагольные приставки (длинные раньше коротких), с возвратным -si-
PREVERBS = ("nebepasi", "nepasi", "pasi", "apsi", "atsi", "išsi", "nusi",
            "persi", "prisi", "susi", "užsi", "įsi", "nebe", "api", "ati",
            "ne", "ap", "at", "iš", "nu", "pa", "par", "per", "pra", "pri",
            "su", "te", "už", "į", "be")

CITATION = ("tis", "ti", "ias", "as", "is", "ys", "ius", "us", "uo", "a", "ė")


def hunspell_stems(words):
    """form -> [stem, ...] через `hunspell -s` (по слову на строку)."""
    import subprocess

    dict_path = str(RAW / "lt")
    out = subprocess.run(
        ["hunspell", "-d", dict_path, "-s", "-i", "UTF-8"],
        input="\n".join(words), capture_output=True, text=True, check=True,
    ).stdout
    stems = defaultdict(list)
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 2:
            stems[parts[0]].append(parts[1])
    return stems


def pick_hunspell_lemma(form, analyses, spacy_guess):
    """Выбрать лемму из hunspell-стемов; глаголу вернуть приставку формы."""
    # предпочесть стем со словарным окончанием, самый короткий
    cited = sorted((s for s in analyses if s.endswith(CITATION)), key=len)
    stem = cited[0] if cited else sorted(analyses, key=len)[0]
    pos = ("verb" if stem.endswith(("ti", "tis")) else None)
    if pos is None and spacy_guess and spacy_guess[1]:
        pos = spacy_guess[1]
    if pos is None:
        pos = "adv" if stem.endswith(("ai", "iai")) else "noun"
    # pažiūrėk → стем žiūrėti, приставка pa- → pažiūrėti
    # (pasi- и прочие возвратные приставки уже содержат -si-)
    if pos == "verb" and not form.startswith(stem[:3]):
        for p in PREVERBS:
            if form.startswith(p):
                return p + stem, pos
    return stem, pos


def main() -> None:
    forms = load_json(BUILD / "01_forms.json")
    lemma_index, form_index = build_indexes()
    print(f"kaikki: {len(lemma_index)} лемм, {len(form_index)} форм в индексе")

    lemmas = defaultdict(lambda: {"attested": set()})
    conflicts = []
    unresolved = []
    hist = Counter()

    def accept(form, cands, layer):
        hist[layer] += 1
        lemma_keys = {(strip_accents(w).lower(), p) for w, p in cands}
        if len(lemma_keys) > 1:
            conflicts.append(
                (form, "; ".join(sorted(f"{w}({p})" for w, p in cands)))
            )
        for w, p in cands:
            key = f"{strip_accents(w).lower()}|{p}"
            lemmas[key]["lemma"] = strip_accents(w).lower()
            lemmas[key]["pos"] = p
            lemmas[key]["attested"].add(form)
            lemmas[key].setdefault("source", layer.split("_")[0]
                                    if layer.startswith("kaikki") else layer)

    pending = []
    for form in forms:
        cands, layer = kaikki_lookup(form, lemma_index, form_index)
        if not cands:
            cands, layer = neg_prefix_lookup(form, lemma_index, form_index)
        if cands:
            accept(form, cands, layer)
        else:
            pending.append(form)

    # Слои 4–7: spaCy / simplemma / ru-Викисловарь / кросс-валидация
    import spacy

    nlp = spacy.load("lt_core_news_md", disable=["parser", "ner"])
    import simplemma

    ru_index = build_ru_index()
    print(f"ru-Викисловарь: {len(ru_index)} заголовков")

    def validated(lem, upos):
        """Кандидаты для леммы из валидационных множеств (en → ru)."""
        for idx in (lemma_index, ru_index):
            if lem in idx:
                cands = idx[lem]
                match = {(w, p) for w, p in cands if p == upos}
                return match or cands
        return None

    # словарные окончания цитатных форм (инфинитив, ном. ед.)
    CITATION_ENDINGS = ("tis", "ti", "ias", "as", "is", "ys", "ius",
                       "us", "uo", "a", "ė")

    still = []
    guesses = defaultdict(set)  # spaCy-лемма -> формы (для слоя 7)
    guess_pos = {}
    spacy_lemma = {}  # форма -> (spaCy-лемма, upos), для слоя 8
    for form, doc in zip(pending, nlp.pipe(pending, batch_size=256)):
        tok = doc[0]
        lem = strip_accents(tok.lemma_).lower()
        upos = UPOS_MAP.get(tok.pos_)
        spacy_lemma[form] = (lem, upos)
        if lem != form:
            cands = validated(lem, upos)  # слой 4
            if cands:
                accept(form, cands, "spacy")
                continue
        lem2 = strip_accents(simplemma.lemmatize(form, lang="lt")).lower()
        if lem2 != form:
            cands = validated(lem2, upos)  # слой 5
            if cands:
                accept(form, cands, "simplemma")
                continue
        if form in ru_index:  # слой 6: сама форма — заголовок ru-Викисловаря
            accept(form, ru_index[form], "ruwikt_lemma")
            continue
        if is_lt_word(lem) and lem.endswith(CITATION_ENDINGS):
            guesses[lem].add(form)
            guess_pos[lem] = upos
        still.append(form)

    # Слой 7: ≥2 разных форм сходятся к одной невалидированной лемме
    heuristic_forms = set()
    for lem, fset in guesses.items():
        if len(fset) >= 2:
            pos = guess_pos.get(lem) or ("verb" if lem.endswith("ti") else "noun")
            for f in fset:
                accept(f, {(lem, pos)}, "heuristic")
                heuristic_forms.add(f)
    still = [f for f in still if f not in heuristic_forms]

    # Слой 8: hunspell — валидация реальности слова + лемма из стема
    stems = hunspell_stems(still)
    unresolved = []
    for form in still:
        analyses = stems.get(form)
        if not analyses:
            unresolved.append(form)  # hunspell не знает слова → мусор
            continue
        lem, pos = pick_hunspell_lemma(form, analyses, spacy_lemma.get(form))
        accept(form, {(lem, pos)}, "hunspell")
    hist["unresolved"] = len(unresolved)

    out = {
        k: {**v, "attested": sorted(v["attested"])}
        for k, v in sorted(lemmas.items())
    }
    dump_json(out, BUILD / "02_lemmas.json")
    dump_json(sorted(unresolved), BUILD / "02_unresolved.json")
    with open(BUILD / "review_conflicts.csv", "w", newline="", encoding="utf-8") as fh:
        wr = csv.writer(fh)
        wr.writerow(["form", "candidates"])
        wr.writerows(conflicts)
    with open(BUILD / "review_junk.csv", "a", newline="", encoding="utf-8") as fh:
        wr = csv.writer(fh)
        wr.writerows((w, "unlemmatizable") for w in unresolved)

    total = sum(hist.values())
    print("--- гистограмма разрешения ---")
    for k, v in hist.most_common():
        print(f"{k:14s} {v:5d}  ({v / total:.1%})")
    print(f"лемм получено: {len(out)}")
    print(f"омографов (в review_conflicts.csv): {len(conflicts)}")


if __name__ == "__main__":
    main()
