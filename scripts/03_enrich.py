#!/usr/bin/env python3
"""Обогащает леммы из build/02_lemmas.json данными kaikki:
парадигмы (с ударениями), IPA, английский глосс, русский перевод.

Глагольные таблицы en-Викисловаря приходят с битыми тегами
(error-unrecognized-form), но порядок строк детерминирован:
блоки по 8 форм [1sg,2sg,3sg,1pl,1pl',2pl,2pl',3pl] на время в порядке
esamasis, būtasis, būtasis dažninis, būsimasis. Парсим позиционно и
верифицируем по чисто размеченным формам 3-го лица (present/past).

Выход: build/03_enriched.json, build/gaps_ru.csv
"""
import csv
from collections import defaultdict

from lt_common import BUILD, RAW, dump_json, is_lt_word, iter_jsonl_gz, load_json, strip_accents

CASES = ("nominative", "genitive", "dative", "accusative",
         "instrumental", "locative", "vocative")

# индексы лиц (aš, tu, jis/ji, mes, jūs, jie/jos) в блоке из 8 строк таблицы
PERSON_IDX = (0, 1, 2, 3, 5, 7)
TENSES = ("pres", "past", "freq", "fut")


def is_form_of(entry):
    senses = entry.get("senses") or []
    return bool(senses) and all(
        s.get("form_of") or "form-of" in (s.get("tags") or [])
        for s in senses
    )


def load_kaikki_entries():
    """plain-лемма|pos → лучшая статья kaikki-en (предпочитаем с forms)."""
    best = {}
    for e in iter_jsonl_gz(RAW / "kaikki-lt.jsonl.gz"):
        if is_form_of(e):
            continue
        pos = e.get("pos")
        word = e.get("word", "")
        key = f"{strip_accents(word).lower()}|{pos}"
        cur = best.get(key)
        if cur is None or (not cur.get("forms") and e.get("forms")):
            best[key] = e
    return best


def load_ru_glosses():
    """plain-слово → русский перевод (короткие глоссы первых значений)."""
    ru = {}
    for e in iter_jsonl_gz(RAW / "kaikki-ru-lt.jsonl.gz"):
        if is_form_of(e) or "form-of" in (e.get("tags") or []):
            continue
        plain = strip_accents(e.get("word", "")).lower()
        glosses = []
        for s in e.get("senses", []):
            for g in s.get("glosses", []):
                g = g.strip().rstrip(".")
                if g and len(g) <= 60 and g not in glosses:
                    glosses.append(g)
        if glosses and plain not in ru:
            ru[plain] = "; ".join(glosses[:2])
    return ru


def en_gloss(entry):
    out = []
    for s in entry.get("senses", []):
        for g in s.get("glosses", []):
            g = g.strip()
            if g and g not in out:
                out.append(g)
    return "; ".join(out[:2])[:120] or None


def get_ipa(entry):
    for s in entry.get("sounds", []) or []:
        if s.get("ipa"):
            return s["ipa"]
    return None


def canonical(entry):
    for f in entry.get("forms", []):
        if "canonical" in f.get("tags", []):
            return f["form"]
    return None


def noun_paradigm(entry):
    """{sg: {nom..voc}, pl: {...}} с ударениями; None если таблицы нет."""
    cases = {"sg": {}, "pl": {}}
    for f in entry.get("forms", []):
        tags = set(f.get("tags", []))
        num = "sg" if "singular" in tags else "pl" if "plural" in tags else None
        case = next((c for c in CASES if c in tags), None)
        if num and case and f.get("form", "") != "-":
            cases[num].setdefault(case[:3], f["form"])
    if len(cases["sg"]) >= 6 and len(cases["pl"]) >= 6:
        return cases
    return None


def adj_paradigm(entry):
    """Формы м/ж ном. ед./мн. (позитив)."""
    out = {}
    want = {
        ("masculine", "nominative", "singular"): "m_sg",
        ("masculine", "nominative", "plural"): "m_pl",
        ("feminine", "nominative", "singular"): "f_sg",
        ("feminine", "nominative", "plural"): "f_pl",
    }
    for f in entry.get("forms", []):
        tags = set(f.get("tags", []))
        if "comparative" in tags or "superlative" in tags:
            continue
        for req, key in want.items():
            if set(req) <= tags and key not in out and f.get("form") != "-":
                out[key] = f["form"]
    return out or None


def verb_paradigm(entry):
    """Позиционный парсинг таблицы спряжения с верификацией по 3-му лицу."""
    pres3 = past3 = None
    for f in entry.get("forms", []):
        tags = set(f.get("tags", []))
        # у части глаголов несколько вариантов — берём первый (основной)
        if tags == {"present", "third-person"} and not pres3:
            pres3 = f["form"]
        elif tags == {"past", "third-person"} and not past3:
            past3 = f["form"]
    rows = []
    for f in entry.get("forms", []):
        if f.get("source") != "conjugation":
            continue
        tags = set(f.get("tags", []))
        if tags & {"table-tags", "inflection-template"}:
            continue
        if tags & {"participle", "adverbial"}:
            break
        rows.append(f.get("form", "-"))
    if len(rows) < 32 or not (pres3 and past3):
        return None, pres3, past3
    # верификация: 3-е лицо блоков должно совпасть с якорными формами
    # (сравниваем без ударений — часть таблиц в kaikki не акцентирована)
    if strip_accents(rows[2]) != strip_accents(pres3) \
            or strip_accents(rows[10]) != strip_accents(past3):
        return None, pres3, past3
    tenses = {}
    for t, tense in enumerate(TENSES):
        block = rows[t * 8:(t + 1) * 8]
        tenses[tense] = [block[i] if block[i] != "-" else None
                         for i in PERSON_IDX]
    return tenses, pres3, past3


_MUT = {"t": "č", "d": "dž"}  # matė → mačiau, maudė → maudžiausi


def conj_generate(inf, pres3, past3):
    """Спряжение по трём основным формам (стандартные правила, без ударений).

    Возвращает None для случаев, где правила ненадёжны (-ia в наст. вр.).
    """
    inf, p3, b3 = (strip_accents(x).lower() for x in (inf, pres3, past3))
    refl = inf.endswith("tis")
    if refl:  # maudosi → maudo, maudėsi → maudė
        if p3.endswith("si"):
            p3 = p3[:-2]
        if b3.endswith("si"):
            b3 = b3[:-2]
    if p3.endswith("ia"):
        return None  # 2 л. требует чередования основы (audžia→audi)
    stem_p, v = p3[:-1], p3[-1]
    if v == "a":
        pres = [stem_p + "u", stem_p + "i", p3, p3 + "me", p3 + "te", p3]
    elif v == "i":
        pres = [p3 + "u", p3, p3, p3 + "me", p3 + "te", p3]
    elif v == "o":
        pres = [stem_p + "au", stem_p + "ai", p3, p3 + "me", p3 + "te", p3]
    else:
        return None
    if b3.endswith("o"):
        sb = b3[:-1]
        past = [sb + "au", sb + "ai", b3, b3 + "me", b3 + "te", b3]
    elif b3.endswith("ė"):
        sb = b3[:-1]
        m = sb[:-1] + _MUT.get(sb[-1], sb[-1])
        past = [m + "iau", sb + "ei", b3, b3 + "me", b3 + "te", b3]
    else:
        return None
    stem_f = inf[:-3] if refl else inf[:-2]
    c = stem_f[-1:]
    if c in "sš":
        f3 = stem_f
    elif c == "z":
        f3 = stem_f[:-1] + "s"
    elif c == "ž":
        f3 = stem_f[:-1] + "š"
    else:
        f3 = stem_f + "s"
    fut = [f3 + "iu", f3 + "i", f3, f3 + "ime", f3 + "ite", f3]
    if refl:
        pres = _reflexivize_pres(pres, v)
        past = _reflexivize_past(past)
        fut = [f3 + "iuosi", f3 + "iesi", f3 + "is",
               f3 + "imės", f3 + "itės", f3 + "is"]
    return {"pres": pres, "past": past, "fut": fut}


def _reflexivize_pres(pres, v):
    stem = pres[2][:-1]
    if v == "o":  # maudo → maudausi, maudaisi, maudosi
        return [stem + "ausi", stem + "aisi", pres[2] + "si",
                pres[2] + "mės", pres[2] + "tės", pres[2] + "si"]
    # kelia/tiki → keliuosi/tikiuosi
    return [stem + "iuosi", stem + "iesi", pres[2] + "si",
            pres[2] + "mės", pres[2] + "tės", pres[2] + "si"]


def _reflexivize_past(past):
    # maudžiau→maudžiausi, maudei→maudeisi, maudėme→maudėmės
    return [past[0] + "si", past[1] + "si", past[2] + "si",
            past[3][:-1] + "ės", past[4][:-1] + "ės", past[5] + "si"]


def verb_group(pres3):
    """Группа спряжения по 3-му лицу наст. времени: -a → 1, -i → 2, -o → 3."""
    if not pres3:
        return None
    p = strip_accents(pres3).lower()
    if p.endswith(("asi", "isi", "osi")):
        p = p[:-2]  # maudosi → maudo
    return {"a": 1, "i": 2, "o": 3}.get(p[-1])


def gender(entry):
    can = next((f for f in entry.get("forms", [])
                if "canonical" in f.get("tags", [])), None)
    tags = set(can.get("tags", [])) if can else set()
    if "masculine" in tags:
        return "m"
    if "feminine" in tags:
        return "f"
    # по head_templates: {"name": "lt-noun", "args": {"g": "m"}}
    for h in entry.get("head_templates", []) or []:
        g = (h.get("args") or {}).get("g", "")
        if g.startswith("m"):
            return "m"
        if g.startswith("f"):
            return "f"
    return None


def main() -> None:
    lemmas = load_json(BUILD / "02_lemmas.json")
    entries = load_kaikki_entries()
    ru = load_ru_glosses()
    print(f"kaikki-статей: {len(entries)}, ru-глоссов: {len(ru)}")

    enriched = {}
    gaps = []
    stats = defaultdict(int)
    for key, rec in lemmas.items():
        lemma, pos = rec["lemma"], rec["pos"]
        e = entries.get(key)
        out = {
            "lemma": lemma, "pos": pos,
            "attested": rec["attested"], "source": rec.get("source"),
        }
        if e:
            out["display"] = canonical(e) or lemma
            out["ipa"] = get_ipa(e)
            out["ipa_source"] = "wikt" if out["ipa"] else None
            out["en"] = en_gloss(e)
            if pos == "noun":
                out["gender"] = gender(e)
                out["cases"] = noun_paradigm(e)
                stats["noun_table" if out["cases"] else "noun_no_table"] += 1
            elif pos == "verb":
                tenses, pres3, past3 = verb_paradigm(e)
                if tenses:
                    out["tenses_source"] = "wikt"
                elif pres3 and past3:
                    tenses = conj_generate(out["display"], pres3, past3)
                    if tenses:
                        out["tenses_source"] = "rules"
                out["tenses"] = tenses
                out["parts"] = [out["display"], pres3, past3]
                out["group"] = verb_group(pres3)
                stats["verb_table" if tenses else "verb_no_table"] += 1
            elif pos == "adj":
                out["adj_forms"] = adj_paradigm(e)
        else:
            out["display"] = lemma
            out["partial"] = True
            stats["no_kaikki_entry"] += 1
        if lemma in ru:
            out["ru"] = ru[lemma]
            out["ru_source"] = "ruwikt"
            stats["ru_ok"] += 1
        else:
            out["ru"] = None
            gaps.append((lemma, pos, out.get("en") or ""))
            stats["ru_gap"] += 1
        enriched[key] = out

    dump_json(enriched, BUILD / "03_enriched.json")
    with open(BUILD / "gaps_ru.csv", "w", newline="", encoding="utf-8") as fh:
        wr = csv.writer(fh)
        wr.writerow(["lemma", "pos", "en", "ru"])
        wr.writerows([(l, p, e, "") for l, p, e in gaps])

    for k in sorted(stats):
        print(f"{k:18s} {stats[k]}")


if __name__ == "__main__":
    main()
