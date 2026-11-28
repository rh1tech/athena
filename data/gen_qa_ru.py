#!/usr/bin/env python3
"""The Russian chat (SFT) set and its held-out eval sets (ATHENA-RU).

  .venv/bin/python data/gen_qa_ru.py --out data/sft_ru --seed 1

gen_qa.py's design in Russian: the same well-known subjects (the English
facts' QIDs with data/fetch_ru_labels.py's Russian names), the same splits:
  - wording held out: ~20% of every relation's question templates are asked
    only in eval;
  - combination held out: ~5% of the facts are never asked in training.
Russian needs its grammar in the templates: {xg} is the subject in the
genitive ("столица Франции"), {xw} with its preposition ("во Франции", "на
Кубе"), {xi} instrumental ("граничит с Китаем"); data/ru_morph.py inflects.
People's names stay in the nominative ("когда родился Лев Толстой"), and the
verb agrees with them ("родилась"). An eval key is matched as a word in the
answer, so a key lists the forms the answers use (Франция, Франции...).

User text is lowercased (ё kept), here and at runtime (ath_chat_begin);
answers keep normal case. Everything is what textnorm.norm_ru lets through:
the board's ASCII plus the Russian alphabet.
"""
import argparse
import collections
import json
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FACTS = os.path.join(HERE, "facts")
sys.path.insert(0, HERE)
from ru_morph import about, cap, case, count, join, past, where  # noqa: E402
from textnorm import norm_ru  # noqa: E402


def load(*p):
    path = os.path.join(FACTS, *p)
    return json.load(open(path)) if os.path.exists(path) else None


# ---------------------------------------------------------------------------
# noise: how people type
# ---------------------------------------------------------------------------
PREFIX = ["", "", "", "", "", "", "афина, ", "привет, ", "скажи, ", "подскажи, ", "а ", "слушай, ",
          "скажи пожалуйста, ", "ты знаешь, ", "хочу узнать, ", "вопрос: ", "здравствуй! ", "ну и "]
SUFFIX = ["", "", "", "?", "?", "?", " пожалуйста", "??", "!", " спасибо", ".", " ?"]
RU_VOWELS = "аеиоуыя"


def typo(w, rng):
    if len(w) < 4 or not w.isalpha():
        return w
    i = rng.randrange(1, len(w) - 1)
    op = rng.randrange(4)
    if op == 0:
        return w[:i] + w[i + 1:]
    if op == 1:
        return w[:i] + w[i] + w[i:]
    if op == 2:
        return w[:i - 1] + w[i] + w[i - 1] + w[i + 1:]
    return w[:i] + rng.choice(RU_VOWELS) + w[i + 1:]


# people do not type the quotes round a title ("кто написал войну и мир"): round 2 answered
# those with nonsense. Its own rng, so the eval split, drawn from rng, does not move.
QRNG = random.Random(4242)


def noisy(q, rng, p_typo=0.04):
    q = q.strip().rstrip("?")
    pre = rng.choice(PREFIX)
    if pre.strip() and q.split()[0] in ("скажи", "подскажи", "назови", "расскажи", "пожалуйста"):
        pre = ""
    words = [typo(w, rng) if rng.random() < p_typo else w for w in q.split()]
    q = (pre + " ".join(words) + rng.choice(SUFFIX)).lower()
    if rng.random() < 0.5:              # most people type е for ё
        q = q.replace("ё", "е")
    if '"' in q and QRNG.random() < 0.6:   # last: rng above draws exactly as before
        q = q.replace('"', "")
    return q


def low(q):
    return q.lower()


def forms(phrase):
    """the case forms of a phrase: eval keys that match however the answer declines it"""
    out = []
    for c in ("nomn", "gent", "datv", "accs", "ablt", "loct"):
        f = case(phrase, c)
        if f not in out:
            out.append(f)
    return out


def year_ru(y):
    """'1828', '384 до н. э.' (English facts write '384 BC')"""
    return y.replace(" BC", " до н. э.") if y.endswith(" BC") else y


def in_year(y):
    """'в 1828 году', 'в 384 году до н. э.'"""
    y = year_ru(y)
    if "до н. э." in y:
        return "в " + y.replace(" до н. э.", " году до н. э.")
    return f"в {y} году"


# ---------------------------------------------------------------------------
# relation templates: (name, questions, answers)
# ---------------------------------------------------------------------------
class Rel:
    def __init__(self, name, qs, ans):
        self.name, self.qs, self.ans = name, qs, ans


COUNTRY_RELS = [
    Rel("capital",
        ["какая столица {xg}", "столица {xg}", "какой город является столицей {xg}", "назови столицу {xg}",
         "как называется столица {xg}", "какая столица у {xg}", "{x} столица", "скажи столицу {xg}",
         "что является столицей {xg}", "главный город {xg}", "какой город столица {xg}", "где столица {xg}"],
        ["Столица {xg} - {a}.", "{A}.", "{A} - столица {xg}.", "Столица {xg} - город {a}."]),
    Rel("capital_of",
        ["{y} - столица какой страны", "столицей какой страны является {y}", "в какой стране находится город {y}",
         "чья столица {y}", "{y} столица какой страны", "где находится {y}", "какая страна со столицей {y}",
         "в какой стране город {y}", "{y} - это столица чего"],
        ["{Y} - столица {xg}.", "{X}.", "{Y} находится {xw}. Это столица."]),
    Rel("continent",
        ["на каком континенте находится {x}", "в какой части света находится {x}", "{x} находится на каком континенте",
         "где находится {x}", "на каком материке {x}", "в какой части мира {x}", "{x} - это какой континент",
         "на каком континенте {x}", "к какой части света относится {x}"],
        ["{X} находится {aw}.", "{A}.", "{X} - страна {aw}."]),
    Rel("neighbours",
        ["с какими странами граничит {x}", "какие страны граничат с {xi}", "соседи {xg}", "какие соседи у {xg}",
         "с кем граничит {x}", "какие страны рядом с {xi}", "назови соседей {xg}", "кто соседи {xg}",
         "какие страны соседствуют с {xi}", "с какими странами у {xg} общая граница"],
        ["{X} граничит с {ai}.", "Соседи {xg}: {a}.", "{A}."]),
    Rel("language",
        ["на каком языке говорят {xw}", "какой язык {xw}", "какой официальный язык {xw}", "язык {xg}",
         "какой государственный язык {xw}", "на каком языке разговаривают {xw}", "какие языки {xw}",
         "что за язык {xw}", "на каком языке говорят люди {xw}", "какой язык у {xg}"],
        ["{XW} говорят на {aw}.", "{A}.", "Язык {xg} - {a}."]),
    Rel("currency",
        ["какая валюта {xw}", "какие деньги {xw}", "валюта {xg}", "чем платят {xw}", "какая валюта у {xg}",
         "как называются деньги {xw}", "какими деньгами пользуются {xw}", "какая денежная единица {xg}",
         "какая национальная валюта {xg}", "какие деньги в ходу {xw}"],
        ["Валюта {xg} - {a}.", "{XW} платят: {a}.", "{A}."]),
    Rel("tld",
        ["какой интернет-домен у {xg}", "домен {xg}", "какой домен у сайтов {xg}", "какой национальный домен {xg}",
         "какой адрес у сайтов {xg} в конце", "интернет-домен {xg}", "какая доменная зона у {xg}"],
        ["Интернет-домен {xg} - {a}.", "{a}."]),
    Rel("landlocked",
        ["есть ли у {xg} выход к морю", "у {xg} есть море", "{x} выходит к морю", "есть ли море {xw}",
         "у {xg} нет выхода к морю", "{x} - страна без выхода к морю", "омывается ли {x} морем"],
        ["{a}"]),
]
# wording -> True when "да" means landlocked
LANDLOCKED_Q = {"есть ли у {xg} выход к морю": False, "у {xg} есть море": False, "{x} выходит к морю": False,
                "есть ли море {xw}": False, "у {xg} нет выхода к морю": True, "{x} - страна без выхода к морю": True,
                "омывается ли {x} морем": False}

CONTINENT = {"Africa": "Африка", "Asia": "Азия", "Europe": "Европа", "North America": "Северная Америка",
             "South America": "Южная Америка", "Oceania": "Океания", "Antarctica": "Антарктида"}
CURRENCY = {"Euro": "евро", "United States dollar": "доллар США", "West African CFA franc": "франк КФА BCEAO",
            "Central African CFA franc": "франк КФА BEAC", "Eastern Caribbean dollar": "восточнокарибский доллар",
            "Swiss franc": "швейцарский франк", "Australian dollar": "австралийский доллар",
            "Indian rupee": "индийская рупия", "South African rand": "южноафриканский рэнд",
            "New Zealand dollar": "новозеландский доллар", "Russian ruble": "российский рубль"}
# languages Wikidata has under other English names
LANG_FIX = {"Greek": "греческий язык", "Bengali": "бенгальский язык", "Persian (Farsi)": "персидский язык",
            "Maori": "маори", "Norwegian Bokmal": "норвежский язык", "Norwegian Nynorsk": "норвежский язык",
            "Moldavian": "молдавский язык", "Aramaic": "арамейский язык", "Berber": "берберский язык",
            "Comorian": "коморский язык", "Sotho": "сесото", "Sami": "саамский язык", "Nauru": "науруанский язык",
            "Kikongo": "киконго", "Chibarwe": "чибарве", "Austro-Bavarian German": "немецкий язык",
            "Upper Guinea Creole": "креольский язык"}
ISO_FIX = {"Czech Republic": "CZ", "Democratic Republic of the Congo": "CD", "Republic of the Congo": "CG",
           "Sao Tome and Principe": "ST", "Turkey": "TR"}


def countries_ru():
    """data/facts/countries.json (English) + Russian names -> Russian country facts"""
    en = load("countries.json") or []
    raw = json.load(open(os.path.join(HERE, "raw", "countries.json")))
    ru = load("ru", "countries.json") or {}
    lang_ru = dict(load("ru", "languages.json") or {}, **LANG_FIX)
    iso, ru_name = {}, {}
    for r in raw:
        for n in [r["name"]["common"], r["name"]["official"]] + r.get("altSpellings", []):
            iso.setdefault(n, r["cca2"])
        ru_name[r["cca2"]] = r["translations"].get("rus", {}).get("common") or ru.get(r["cca2"], {}).get("name")
    iso.update(ISO_FIX)
    out = []
    for c in en:
        code = iso.get(c["name"])
        w = ru.get(code)
        if not code or not w or not ru_name.get(code):
            continue
        name = norm_ru(ru_name[code])                 # "Папуа - Новая Гвинея"
        cur = CURRENCY.get(c["currency"][0]) if c["currency"] else None
        if not cur:
            cands = [x for x in w["currency"] if x not in CURRENCY.values()] or w["currency"]
            cur = cands[0] if cands else None
        langs = []
        for x in c["languages"]:
            if lang_ru.get(x) and lang_ru[x] not in langs:
                langs.append(lang_ru[x])
        langs = langs[:3]
        nb = [ru_name.get(iso.get(n)) for n in c["neighbours"]]
        out.append({"name": name, "en": c["name"], "capital": w["capital"][:1], "continent": [CONTINENT[x] for x in c["continent"]],
                    "neighbours": [x for x in nb if x], "languages": langs, "currency": cur, "tld": c["tld"][:1],
                    "landlocked": c["landlocked"]})
    return out


def country_items(countries):
    """(cat, entity, rel, question kwargs, answers kwargs, keys)"""
    for c in countries:
        x = c["name"]
        base = {"x": x, "X": cap(x), "xg": case(x, "gent"), "xw": where(x), "XW": cap(where(x)), "xi": case(x, "ablt")}
        for r in COUNTRY_RELS:
            if r.name == "landlocked":
                yield "country", x, r, base, c, None
                continue
            if r.name == "capital":
                if not c["capital"]:
                    continue
                a = c["capital"][0]
                yield "country", x, r, base, dict(base, a=a, A=cap(a)), forms(a)
            elif r.name == "capital_of":
                if not c["capital"]:
                    continue
                y = c["capital"][0]
                kw = dict(base, y=y, Y=cap(y))
                yield "country", x, r, kw, kw, forms(x)
            elif r.name == "continent":
                a = join(c["continent"])
                aw = where(c["continent"][0]) if len(c["continent"]) == 1 else join(where(k) for k in c["continent"])
                yield "country", x, r, base, dict(base, a=a, A=cap(a), aw=aw), forms(c["continent"][0])
            elif r.name == "neighbours":
                if c["neighbours"]:
                    nb = c["neighbours"]
                    kw = dict(base, a=join(nb), A=cap(join(nb)), ai=join(case(n, "ablt") for n in nb))
                    yield "country", x, r, base, kw, forms(nb[0])
                else:
                    kw = dict(base, none=True)
                    yield "country", x, r, base, kw, ["нет"]
            elif r.name == "language":
                if not c["languages"]:
                    continue
                ls = c["languages"]
                kw = dict(base, a=join(ls), A=cap(join(ls)), aw=join(case(v, "loct") for v in ls))
                yield "country", x, r, base, kw, forms(ls[0])
            elif r.name == "currency":
                if not c["currency"]:
                    continue
                a = c["currency"]
                yield "country", x, r, base, dict(base, a=a, A=cap(a)), forms(a)
            elif r.name == "tld":
                if not c["tld"]:
                    continue
                yield "country", x, r, base, dict(base, a=c["tld"][0]), [c["tld"][0]]


ELEMENT_RELS = [
    Rel("symbol",
        ["какой символ у {xg}", "химический знак {xg}", "как обозначается {x}", "символ {xg}", "какое обозначение у {xg}",
         "как пишется {x} в химии", "{x} символ", "какой химический символ у {xg}", "какой знак у {xg} в таблице менделеева"],
        ["Символ {xg} - {a}.", "{a}.", "{X} обозначается {a}."]),
    Rel("from_symbol",
        ["какой элемент обозначается {y}", "что за элемент {y}", "{y} - это какой элемент", "что означает {y} в химии",
         "элемент {y}", "какой химический элемент {y}", "{y} в таблице менделеева это что"],
        ["{y} - это {x}.", "{X}.", "Символ {y} обозначает {x}."]),
    Rel("number",
        ["какой атомный номер у {xg}", "атомный номер {xg}", "какой порядковый номер у {xg}", "сколько протонов у {xg}",
         "какой номер у {xg} в таблице менделеева", "под каким номером {x} в таблице менделеева", "номер {xg}"],
        ["Атомный номер {xg} - {a}.", "{a}.", "У {xg} {protons}."]),
    Rel("from_number",
        ["какой элемент имеет атомный номер {n}", "какой элемент под номером {n}", "элемент номер {n}",
         "у какого элемента {protons}", "какой элемент стоит под номером {n} в таблице менделеева"],
        ["Элемент номер {n} - {x}.", "{X}."]),
    Rel("phase",
        ["{x} - твёрдое вещество, жидкость или газ", "в каком состоянии {x} при комнатной температуре",
         "{x} твёрдый или жидкий", "при комнатной температуре {x} газ или твёрдое вещество",
         "какое агрегатное состояние у {xg}"],
        ["При комнатной температуре {x} - {a}.", "{A}."]),
    Rel("kind",
        ["{x} - металл", "{x} металл или неметалл", "к каким элементам относится {x}", "какой это элемент {x}",
         "{x} - это металл или нет", "к какому типу элементов относится {x}"],
        ["{X} - {a}.", "Это {a}."]),
]
PHASE = {"solid": "твёрдое вещество", "liquid": "жидкость", "gas": "газ"}
KIND = {"metal": "металл", "nonmetal": "неметалл", "metalloid": "полуметалл", "noble gas": "благородный газ"}


def element_items():
    en = load("elements.json") or []
    ru = load("ru", "elements.json") or {}
    for e in en:
        x = ru.get(e["symbol"])
        if not x:
            continue
        x = x.lower()
        n = e["number"]
        base = {"x": x, "X": cap(x), "xg": case(x, "gent"), "y": e["symbol"], "n": str(n),
                "protons": count(n, "протон")}
        for r in ELEMENT_RELS:
            if r.name == "symbol":
                yield "element", x, r, base, dict(base, a=e["symbol"]), [e["symbol"]]
            elif r.name == "from_symbol":
                yield "element", x, r, base, base, forms(x)
            elif r.name == "number":
                yield "element", x, r, base, dict(base, a=str(n)), [str(n)]
            elif r.name == "from_number":
                yield "element", x, r, base, base, forms(x)
            elif r.name == "phase" and e.get("phase") in PHASE:
                a = PHASE[e["phase"]]
                yield "element", x, r, base, dict(base, a=a, A=cap(a)), [a.split()[-1]]
            elif r.name == "kind":
                a = KIND[e["kind"]]
                yield "element", x, r, base, dict(base, a=a), forms(a)


def split_templates(rels, rng, frac=0.2):
    out = {}
    for r in rels:
        qs = r.qs[:]
        rng.shuffle(qs)
        k = max(1, int(round(len(qs) * frac)))
        out[r.name] = (qs[k:], qs[:k])
    return out


def landlocked_answer(t, kw, c):
    yes = LANDLOCKED_Q[t] == c["landlocked"]
    has = f"У {kw['xg']} нет выхода к морю." if c["landlocked"] else f"У {kw['xg']} есть выход к морю."
    return f"{'Да' if yes else 'Нет'}. {has}", "да" if yes else "нет"


def neighbours_none(kw):
    return [f"У {kw['xg']} нет сухопутных границ.", f"Ни с кем. У {kw['xg']} нет сухопутных границ."]


# ---------------------------------------------------------------------------
# procedural: sums, numbers, letters
# ---------------------------------------------------------------------------
def words_ru(n):
    from num2words import num2words
    w = num2words(n, lang="ru")
    return re.sub(r"^одна тысяча", "тысяча", w)


def roman(n):
    out = ""
    for v, s in [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"),
                 (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]:
        while n >= v:
            out += s
            n -= v
    return out


MATH = {
    "add": (["сколько будет {a} плюс {b}", "{a} + {b}", "{a} плюс {b}", "сложи {a} и {b}", "сколько будет {a} + {b}",
             "чему равно {a} плюс {b}", "сумма {a} и {b}", "{a}+{b}", "прибавь {b} к {a}",
             "сколько получится, если сложить {a} и {b}"],
            ["{a} плюс {b} равно {r}.", "{r}.", "{a} + {b} = {r}."]),
    "sub": (["сколько будет {a} минус {b}", "{a} - {b}", "{a} минус {b}", "вычти {b} из {a}", "чему равно {a} минус {b}",
             "{a}-{b}", "отними {b} от {a}", "сколько будет {a} - {b}", "разность {a} и {b}"],
            ["{a} минус {b} равно {r}.", "{r}.", "{a} - {b} = {r}."]),
    "mul": (["сколько будет {a} умножить на {b}", "{a} x {b}", "{a} * {b}", "{a} умножить на {b}", "умножь {a} на {b}",
             "сколько будет {a} на {b}", "{a}*{b}", "произведение {a} и {b}", "чему равно {a} умножить на {b}"],
            ["{a} умножить на {b} равно {r}.", "{r}.", "{a} x {b} = {r}."]),
    "div": (["сколько будет {a} разделить на {b}", "{a} / {b}", "раздели {a} на {b}", "{a} разделить на {b}", "{a}/{b}",
             "чему равно {a} делить на {b}", "сколько раз {b} помещается в {a}"],
            ["{a} разделить на {b} равно {r}.", "{r}.", "{a} / {b} = {r}."]),
    "bigger": (["что больше, {a} или {b}", "какое число больше, {a} или {b}", "{a} или {b}, что больше",
                "что больше: {a} или {b}", "какое из чисел больше, {a} или {b}", "{a} больше {b}?"],
               ["{r} больше.", "{r}.", "Больше {r}."]),
    "smaller": (["что меньше, {a} или {b}", "какое число меньше, {a} или {b}", "{a} или {b}, что меньше",
                 "какое из чисел меньше, {a} или {b}"],
                ["{r} меньше.", "{r}."]),
    "after": (["какое число идёт после {a}", "что идёт после {a}", "какое число следует за {a}", "что будет после {a}",
               "{a} плюс один", "какое число на один больше, чем {a}"],
              ["После {a} идёт {r}.", "{r}."]),
    "before": (["какое число идёт перед {a}", "что идёт перед {a}", "какое число на один меньше, чем {a}",
                "что стоит перед {a}", "какое число перед {a}"],
               ["Перед {a} идёт {r}.", "{r}."]),
    "parity": (["{a} чётное или нечётное", "число {a} чётное или нечётное", "{a} - чётное число", "{a} нечётное",
                "чётное или нечётное: {a}", "{a} - чётное?"],
               ["{a} - {r} число.", "{R}."]),
    "words": (["напиши {a} словами", "как написать {a} словами", "{a} словами", "как пишется число {a}",
               "запиши число {a} прописью", "{a} прописью"],
              ["{a} - это {r}.", "{R}."]),
    "roman": (["как написать {a} римскими цифрами", "{a} римскими цифрами", "запиши {a} римскими цифрами",
               "какое римское число {a}", "как будет {a} римскими цифрами"],
              ["{a} римскими цифрами - {r}.", "{r}."]),
    "from_roman": (["что означает римское число {a}", "римское число {a} это сколько", "{a} арабскими цифрами",
                    "какое число записано римскими цифрами {a}"],
                   ["{a} - это {r}.", "{r}."]),
}
YES_PARITY = {"{a} - чётное число": "чётное", "{a} нечётное": "нечётное", "{a} - чётное?": "чётное"}


def fill(t, **kw):
    for k, v in list(kw.items()):
        if isinstance(v, str) and k.islower():
            kw.setdefault(k.upper(), cap(v))
    return t.format(**kw)


def gen_math(rng, n):
    out = []
    for _ in range(n):
        k = rng.choice(list(MATH))
        b = ""
        if k == "add":
            a, b = rng.randint(0, 50), rng.randint(0, 50); r = a + b
        elif k == "sub":
            a = rng.randint(0, 100); b = rng.randint(0, a); r = a - b
        elif k == "mul":
            a, b = rng.randint(0, 12), rng.randint(0, 12); r = a * b
        elif k == "div":
            b, r = rng.randint(1, 12), rng.randint(0, 12); a = b * r
        elif k in ("bigger", "smaller"):
            a, b = rng.sample(range(0, 1000 if rng.random() < .7 else 100), 2)
            r = max(a, b) if k == "bigger" else min(a, b)
        elif k == "after":
            a = rng.randint(0, 999); r = a + 1
        elif k == "before":
            a = rng.randint(1, 1000); r = a - 1
        elif k == "parity":
            a = rng.randint(0, 1000); r = "чётное" if a % 2 == 0 else "нечётное"
        elif k == "words":
            a = rng.randint(0, 9999 if rng.random() < .3 else 100); r = words_ru(a)
        elif k == "roman":
            a = rng.randint(1, 100 if rng.random() < .7 else 2100); r = roman(a)
        else:
            n_ = rng.randint(1, 100 if rng.random() < .7 else 2100); a, r = roman(n_), n_
        qs, ans = MATH[k]
        t = rng.choice(qs)
        q = t.format(a=a, b=b)
        if k == "parity" and t in YES_PARITY:
            yes = r == YES_PARITY[t]
            reply = f"{'Да' if yes else 'Нет'}, {a} - {r} число."
        else:
            reply = fill(rng.choice(ans), a=str(a), b=str(b), r=str(r))
        out.append((f"math_{k}", q, reply, [str(r)]))
    return out


def gen_muldiv(rng, n):
    """the multiplication table in full, and divisions up to 100 (round 2: 6 x 7 = 49, 100 / 4 = 16;
    gen_math's quotients stopped at 12), plus comparisons of close numbers"""
    out = []
    for i in range(n):
        k = ("mul", "div", "div", "bigger")[i % 4]
        if k == "mul":
            a, b = rng.randint(1, 12), rng.randint(1, 12)
            if rng.random() < 0.2:
                a = rng.randint(10, 30)
            r = a * b
        elif k == "div":
            b = rng.choice([2, 3, 4, 5, 6, 7, 8, 9, 10, 20, 25, 50])
            r = rng.randint(1, 100 // b if b > 9 else 25)
            a = b * r
        else:
            a = rng.randint(1, 999)
            b = a + rng.choice([-2, -1, 1, 2, 10, -10])
            if b < 0:
                b = a + 1
            r = max(a, b)
        qs, ans = MATH[k]
        out.append((f"math_{k}", rng.choice(qs).format(a=a, b=b), fill(rng.choice(ans), a=str(a), b=str(b), r=str(r)),
                    [str(r)]))
    return out


def gen_arith(rng, n, wide_sums=False):
    """extra sums and differences: carrying needs many examples (gen_qa.gen_arith)"""
    out = []
    for i in range(n):
        k = "add" if i % 2 == 0 else "sub"
        lim = 20 if rng.random() < 0.5 else 100
        if k == "add":
            # both up to 100 when lim is 100: round 3 had b <= 50 there and got 34 + 58 wrong
            a, b = rng.randint(0, lim), rng.randint(0, lim if lim == 20 or not wide_sums else 100 - lim // 2)
            r = a + b
        else:
            a = rng.randint(0, lim); b = rng.randint(0, a); r = a - b
        qs, ans = MATH[k]
        out.append((f"math_{k}", rng.choice(qs).format(a=a, b=b), fill(rng.choice(ans), a=str(a), b=str(b), r=str(r)),
                    [str(r)]))
    return out


ABC = "абвгдеёжзийклмнопрстуфхцчшщъыьэюя"


def gen_letters(rng, vocab, n):
    out = []
    for _ in range(n):
        k = rng.randrange(7)
        w = rng.choice(vocab)
        W = cap(w)
        if k == 0:
            q = rng.choice(["как пишется {w} по буквам", "продиктуй по буквам {w}", "{w} по буквам",
                            "назови буквы в слове {w}", "из каких букв состоит слово {w}",
                            "произнеси по буквам слово {w}"]).format(w=w)
            r = "-".join(w.upper())
            out.append(("spell", q, rng.choice([f"{W} по буквам: {r}.", f"{r}."]), [r]))
        elif k == 1:
            q = rng.choice(["как будет {w} наоборот", "напиши {w} задом наперёд", "{w} наоборот",
                            "переверни слово {w}", "прочитай {w} справа налево"]).format(w=w)
            r = w[::-1]
            out.append(("reverse", q, rng.choice([f"{W} наоборот - {r}.", f"{r}."]), [r]))
        elif k == 2:
            q = rng.choice(["сколько букв в слове {w}", "посчитай буквы в слове {w}",
                            "из скольких букв состоит слово {w}", "какой длины слово {w}"]).format(w=w)
            out.append(("count", q, rng.choice([f"В слове {w} {count(len(w), 'буква')}.", f"{len(w)}."]), [str(len(w))]))
        elif k == 3:
            i = rng.randrange(len(ABC) - 1)
            q = rng.choice(["какая буква идёт после {l}", "какая буква после {l}", "что идёт после буквы {l} в алфавите",
                            "следующая буква после {l}"]).format(l=ABC[i])
            L, L2 = ABC[i].upper(), ABC[i + 1].upper()
            out.append(("letter_after", q, rng.choice([f"После {L} идёт {L2}.", f"{L2}."]), [ABC[i + 1]]))
        elif k == 4:
            i = rng.randrange(1, len(ABC))
            q = rng.choice(["какая буква идёт перед {l}", "какая буква перед {l}", "что стоит перед буквой {l} в алфавите",
                            "какая буква в алфавите перед {l}"]).format(l=ABC[i])
            L, L0 = ABC[i].upper(), ABC[i - 1].upper()
            out.append(("letter_before", q, rng.choice([f"Перед {L} идёт {L0}.", f"{L0}."]), [ABC[i - 1]]))
        elif k == 5:
            last = rng.random() < 0.5
            q = rng.choice(["на какую букву заканчивается слово {w}", "какая последняя буква в слове {w}"] if last else
                           ["на какую букву начинается слово {w}", "какая первая буква в слове {w}",
                            "с какой буквы начинается слово {w}"]).format(w=w)
            L = (w[-1] if last else w[0]).upper()
            ans = f"Слово {w} {'заканчивается' if last else 'начинается'} на {L}."
            out.append(("letter_of", q, rng.choice([ans, f"{L}."]), [L.lower()]))
        else:
            i = rng.randrange(len(ABC))
            q = rng.choice(["какая по счёту буква {l} в алфавите", "каким номером идёт буква {l} в алфавите",
                            "какой номер у буквы {l} в алфавите"]).format(l=ABC[i])
            out.append(("letter_pos", q, rng.choice([f"{ABC[i].upper()} - {i + 1}-я буква алфавита.", f"{i + 1}."]),
                        [str(i + 1)]))
    return out


# ---------------------------------------------------------------------------
# made-up names: the honest "я не знаю"
# ---------------------------------------------------------------------------
SYL = ("ба бе бо да де до ка ке ко ла ле ло ма ме мо на не но ра ре ро са се со та те то ва ве во за зе зо "
       "тру бла гор вин дал мур пек кво стан жу шу цы ми ку").split()
FAKE_Q = [
    ("какая столица страны {F}", "Я не знаю страну {F}."),
    ("на каком языке говорят в стране {F}", "Я не знаю страну {F}."),
    ("с какими странами граничит {F}", "Я не знаю страну {F}."),
    ("какой символ у элемента {f}", "Я не знаю элемент {f}."),
    ("кто изобрёл {f}", "Я не знаю, что такое {f}."),
    ("какие звуки издаёт животное {f}", "Я не знаю животное {f}."),
    ("сколько ног у животного {f}", "Я не знаю животное {f}."),
    ("что такое {f}", "Я не знаю, что такое {f}."),
    ("кто такой {F}", "Я не знаю, кто такой {F}."),
    ("где находится {F}", "Я не знаю место {F}."),
    ("что значит слово {f}", "Я не знаю слово {f}."),
    ("какая столица страны {F}ия", "Я не знаю страну {F}ия."),
    ("кто написал книгу \"{F}\"", "Я не знаю книгу \"{F}\"."),
]


def fake_name(rng, real):
    while True:
        n = "".join(rng.choice(SYL) for _ in range(rng.randint(2, 3)))
        if n not in real and len(n) >= 4:
            return n


def gen_unknown(rng, real, n):
    out = []
    for _ in range(n):
        f = fake_name(rng, real)
        q, a = rng.choice(FAKE_Q)
        out.append(("unknown", q.format(f=f, F=cap(f)), a.format(f=f, F=cap(f)), ["не знаю"]))
    return out


# ---------------------------------------------------------------------------
# stories: titled tales from the public-domain children's books
# (books_ru.py stories) and the translated TinyStories
# ---------------------------------------------------------------------------
STORY_Q = ["расскажи сказку", "расскажи историю", "расскажи сказку про {t}", "расскажи историю про {t}",
           "придумай сказку про {t}", "хочу сказку про {t}", "сказку про {t}, пожалуйста", "история про {t}",
           "расскажи сказку на ночь", "расскажи короткую историю", "расскажи мне сказку про {t}",
           "а есть сказка про {t}", "расскажи что-нибудь про {t}", "сочини историю про {t}"]
TITLE_Q = ["расскажи сказку \"{T}\"", "расскажи \"{T}\"", "ты знаешь сказку \"{T}\"", "сказка \"{T}\"",
           "можешь рассказать \"{T}\""]
HERO = ("кот кошка котёнок котик собака щенок пёс лиса лисица лисичка волк заяц зайчик зайка медведь мишка "
        "ёж ёжик мышь мышка мышонок птица птичка воробей ворона сорока петух петушок курица курочка утка утёнок "
        "гусь лягушка белка бельчонок конь лошадь корова коза козлик баран свинья поросёнок слон лев тигр "
        "обезьяна черепаха рыбка рыба жук муравей пчела бабочка комар журавль цапля аист сова филин орёл "
        "дракон змей робот принцесса принц царь царевна царевич король королева мальчик девочка дед бабка "
        "старик старуха солдат кузнец мельник мужик охотник рыбак дятел снегурочка колобок теремок репка").split()
HERO_RE = re.compile(r"(?<![А-Яа-яЁё])(" + "|".join(sorted(HERO, key=len, reverse=True)) + r")(?![А-Яа-яЁё])", re.I)


def topic_of(text, rng):
    """the hero, in the accusative after "про": "про лису", "про кота" """
    m = HERO_RE.search(text[:300])
    if not m:
        return None
    w = m.group(1).lower()
    return case(w, "accs")


LONG = {"story", "book_qa"}             # long answers: a conversation of their own
TALE_GENRES = {"child_tale", "folk_tale", "child_prose", "children", "child_adv", "child_classical", "folklore"}


def gen_stories(rng, tales, ts_ru, n, topic_share=0.0, topic_reps=1):
    out = []
    pool = [(t["title"], t["text"]) for t in tales if set(t["genres"]) & TALE_GENRES and not t["title"].endswith("?")]
    pool += [(None, s) for s in ts_ru]
    rng.shuffle(pool)
    for title, text in pool[:n]:
        if len(text) > 1500:
            continue
        t = topic_of((title or "") + " " + text, rng)
        if title and rng.random() < 0.35:
            q = rng.choice(TITLE_Q).format(T=title.rstrip("."))
            ans = text
        else:
            # round 1 asked "про кота" for a quarter of stories with a hero, and the model wandered off
            # topic: a story with a hero is asked by it
            qs = [x for x in STORY_Q if "{t}" in x] if t and rng.random() < topic_share else STORY_Q
            q = rng.choice(qs)
            if "{t}" in q and not t:
                q = "расскажи сказку"
            q = q.format(t=t)
            ans = (f"{title.rstrip('.')}.\n" if title else "") + text
        out.append(("story", q, ans, None))
        if t and topic_reps > 1:
            for _ in range(topic_reps - 1):
                out.append(("story", rng.choice([x for x in STORY_Q if "{t}" in x]).format(t=t), ans, None))
    return out


def gen_book_qa(tales):
    """popular science for children asks in its titles: "Почему поёт самовар?" -> the section"""
    out = []
    for t in tales:
        if t["title"].endswith("?") and len(t["text"]) <= 1500 and len(t["title"]) >= 12:
            out.append(("book_qa", t["title"].rstrip("?").lower(), t["text"], None))
    return out


def load_tales(path):
    import gzip
    from books_ru import russian_author
    if not os.path.exists(path):
        return []
    out = []
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            t = json.loads(line)
            if not russian_author(t["author"]):
                continue
            title = re.sub(r"^\d+\.?\s+", "", t["title"]).strip()     # "115. Квадратный метр"
            # "Глава 3", "II", "Часть первая", "* * *": not a tale's name
            if (re.match(r"^(глава|часть|книга|действие|[IVXLC]+\b)", title, re.I) or len(title) > 60
                    or not re.search(r"[А-Яа-яЁё]{3}", title)):
                continue
            if title.isupper():
                title = cap(title.lower())
            out.append(dict(t, title=title))
    return out


def load_tinystories_ru(path):
    if not os.path.exists(path):
        return []
    out = []
    for item in json.load(open(path)):
        s = " ".join(x["translation"].strip() for x in item["passage_in_russian"])
        s = norm_ru(s)
        if 200 <= len(s) <= 1500:
            out.append(s)
    return out


# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "sft_ru"))
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--reps", type=int, default=30, help="training wordings per (entity, relation)")
    ap.add_argument("--math", type=int, default=120000)
    ap.add_argument("--letters", type=int, default=60000)
    ap.add_argument("--unknown", type=int, default=12000)
    ap.add_argument("--arith", type=int, default=200000)
    ap.add_argument("--release", action="store_true", help="teach what the splits hold out too (eval files unchanged)")
    ap.add_argument("--wide-sums", action="store_true", help="sums of two numbers up to 100 each (round 4)")
    ap.add_argument("--more", type=int, default=0, help="round 4: people, works, more wordings (gen_extra_ru), reps")
    ap.add_argument("--muldiv", type=int, default=0, help="multiplication table, divisions, close comparisons (round 3)")
    ap.add_argument("--surnames", type=int, default=0, help="training turns per famous person asked by surname (round 3)")
    ap.add_argument("--contrast", type=int, default=60000)
    ap.add_argument("--stories", type=int, default=60000)
    ap.add_argument("--story-topic", type=float, default=0.0, help="share of stories with a hero asked by it (round 2)")
    ap.add_argument("--story-reps", type=int, default=1, help="wordings per story with a hero (round 2)")
    ap.add_argument("--extra", type=json.loads, default={}, help='per-category reps multiplier, JSON: {"animal": 3}')
    ap.add_argument("--tales", default=os.path.join(HERE, "raw", "ru", "stories_ru.jsonl.gz"))
    ap.add_argument("--tinystories", default=os.path.join(HERE, "raw", "ru", "TinyStories_valid_russian.json"))
    ap.add_argument("--kb", action="store_true", help="Wikidata Q/A in Russian (data/gen_kb_ru.py)")
    ap.add_argument("--kb-reps", type=int, default=6)
    ap.add_argument("--wiki-defs", default=os.path.join(HERE, "wiki", "definitions_ru.jsonl"))
    ap.add_argument("--wiki-qa", type=int, default=300000)
    ap.add_argument("--tables", action="store_true", help="the curated Russian tables (data/gen_tables_ru.py)")
    ap.add_argument("--frank", type=int, default=1)
    ap.add_argument("--frank-reps", type=int, default=32)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    os.makedirs(a.out, exist_ok=True)

    countries = countries_ru()
    train, evals = [], []
    rels = COUNTRY_RELS + ELEMENT_RELS
    extra_items = []
    if a.tables:
        import gen_tables_ru
        t_rels, extra_items = gen_tables_ru.table_facts()
        rels = rels + t_rels
    splits = split_templates(rels, rng)
    by_ent = {}
    src, csrc = [], []        # what --extra repeats: (cat, kwargs, wordings, answers), (topic, wordings, answer)
    everything, cur_all = [], []   # --release: every fact and wording, the held-out ones too
    for cat, ent, r, qkw, akw, keys in list(country_items(countries)) + list(element_items()) + extra_items:
        tr_qs, ev_qs = splits[r.name]
        held = rng.random() < 0.05
        everything.append((cat, r, qkw, akw, tr_qs + ev_qs, held))
        if r.name == "landlocked":
            c = akw
            for t in ([] if held else rng.sample(tr_qs, min(len(tr_qs), a.reps))):
                train.append((cat, noisy(fill(t, **qkw), rng), landlocked_answer(t, qkw, c)[0]))
            for t in ev_qs:
                evals.append((cat, low(fill(t, **qkw)), [landlocked_answer(t, qkw, c)[1]], "wording"))
            if held:
                t = rng.choice(tr_qs)
                evals.append((cat, low(fill(t, **qkw)), [landlocked_answer(t, qkw, c)[1]], "combo"))
            continue
        ans = neighbours_none(akw) if akw.get("none") else [fill(t, **akw) for t in r.ans]
        if held:
            evals.append((cat, low(fill(rng.choice(tr_qs), **qkw)), keys, "combo"))
            continue
        for _ in range(a.reps):
            train.append((cat, noisy(fill(rng.choice(tr_qs), **qkw), rng), rng.choice(ans)))
            by_ent.setdefault((cat, ent), {}).setdefault(r.name, []).append(train[-1][1:])
        src.append((cat, qkw, tr_qs, ans))
        for t in ev_qs:
            evals.append((cat, low(fill(t, **qkw)), keys, "wording"))
        evals.append((cat, low(fill(rng.choice(tr_qs), **qkw)), keys, "taught"))

    # curated {q, a} items: several wordings each; one paraphrase of 1 in 10 held out (gen_qa's rule)
    if a.tables:
        import gen_tables_ru
        for cat, qs, ans, keys in gen_tables_ru.curated_qa():
            cur_all.append((cat, qs, ans))
            if len(qs) > 2 and rng.random() < 0.1:
                evals.append((cat, qs[-1], keys, "wording"))
                qs = qs[:-1]
            for _ in range(max(4, a.reps // 2)):
                train.append((cat, noisy(rng.choice(qs), rng), ans))
            evals.append((cat, qs[0], keys, "taught"))
            csrc.append((cat, qs, ans))

    vocab = sorted({w.lower() for c in countries for w in c["name"].split() if w.isalpha() and len(w) <= 10} |
                   {w for w in HERO if "ё" not in w} |
                   set("дом мама папа солнце луна звезда дерево цветок книга школа вода молоко хлеб окно стол стул "
                       "машина город река море лес гора небо дождь снег зима весна лето осень друг игрушка мяч".split()))
    for cat, q, r, keys in gen_math(rng, a.math) + gen_letters(rng, vocab, a.letters):
        train.append((cat, noisy(q, rng, p_typo=0.0), r))
    arng = random.Random(a.seed + 6)
    for cat, q, r, keys in gen_arith(random.Random(a.seed + 5), a.arith, a.wide_sums):
        train.append((cat, noisy(q, arng, p_typo=0.0), r))
    mrng = random.Random(a.seed + 13)
    for cat, q, r, keys in gen_muldiv(random.Random(a.seed + 14), a.muldiv):
        train.append((cat, noisy(q, mrng, p_typo=0.0), r))
    for cat, q, r, keys in gen_math(random.Random(a.seed + 99), 2000) + gen_letters(random.Random(a.seed + 98), vocab, 1000):
        evals.append((cat, low(q), keys, "procedural"))
    real = {w.lower() for c in countries for w in c["name"].split()} | set(vocab)
    for cat, q, r, keys in gen_unknown(rng, real, a.unknown):
        train.append((cat, noisy(q, rng), r))
    for cat, q, r, keys in gen_unknown(random.Random(a.seed + 97), real, 500):
        evals.append((cat, low(q), keys, "unknown"))
    tales = load_tales(a.tales)
    ts_ru = load_tinystories_ru(a.tinystories)
    srng = random.Random(a.seed + 12)
    for cat, q, s, _ in gen_stories(random.Random(a.seed + 11), tales, ts_ru, a.stories, a.story_topic, a.story_reps):
        train.append((cat, noisy(q, srng, p_typo=0.0), s))
    # extra wordings for the categories that need more (their own rng: the eval split above must not move)
    xrng = random.Random(a.seed + 8)
    for cat, qkw, tr_qs, ans in src:
        for _ in range(int(a.reps * (a.extra.get(cat, 1.0) - 1))):
            train.append((cat, noisy(fill(xrng.choice(tr_qs), **qkw), xrng), xrng.choice(ans)))
    for cat, qs, ans in csrc:
        for _ in range(int(max(4, a.reps // 2) * (a.extra.get(cat, 1.0) - 1))):
            train.append((cat, noisy(xrng.choice(qs), xrng), ans))
    # --release: what the splits keep for eval is taught too. A held-out fact is a real
    # fact ("столица Казахстана" was one): the release must know it. The eval files are
    # written as before; their numbers then measure taught material.
    if a.release:
        rrng = random.Random(a.seed + 60)
        for cat, r, qkw, akw, qs, held in everything:
            n = a.reps if held else max(2, a.reps // 5)
            for _ in range(n):
                t = rrng.choice(qs)
                if r.name == "landlocked":
                    train.append((cat, noisy(fill(t, **qkw), rrng), landlocked_answer(t, qkw, akw)[0]))
                else:
                    ans = neighbours_none(akw) if akw.get("none") else [fill(x, **akw) for x in r.ans]
                    train.append((cat, noisy(fill(t, **qkw), rrng), rrng.choice(ans)))
        for cat, qs, ans in cur_all:
            for _ in range(max(2, a.reps // 5)):
                train.append((cat, noisy(rrng.choice(qs), rrng), ans))
    for cat, q, s, _ in gen_book_qa(tales):
        for _ in range(3):
            train.append((cat, noisy(q, rng, p_typo=0.0), s))

    # conversations of 1-4 turns (stories alone: long)
    rng.shuffle(train)
    convs, i = [], 0
    while i < len(train):
        k = 1 if train[i][0] in LONG else rng.choice([1, 1, 2, 2, 3, 4])
        turns = []
        while i < len(train) and len(turns) < k and (not turns or train[i][0] not in LONG):
            turns.append([train[i][1], train[i][2]])
            i += 1
        convs.append({"cat": train[i - 1][0], "turns": turns})
    crng = random.Random(a.seed + 7)
    ents = [v for v in by_ent.values() if len(v) >= 2]
    for _ in range(a.contrast if ents else 0):
        rs = crng.choice(ents)
        pick = crng.sample(list(rs), min(len(rs), crng.choice([2, 3, 3, 4])))
        convs.append({"cat": "contrast", "turns": [list(crng.choice(rs[r])) for r in pick]})
    if a.tables:
        import gen_tables_ru
        for cat, turns in gen_tables_ru.chat_items(rng):
            for _ in range(30 if cat == "smalltalk" else 4):
                convs.append({"cat": cat, "turns": [[noisy(u, rng, p_typo=0.02), b] for u, b in turns]})

    extra_evals = {}
    if a.wiki_defs and os.path.exists(a.wiki_defs):
        import gen_wikiqa_ru
        wtrain, wevals = gen_wikiqa_ru.wiki_qa(a.wiki_defs, a.seed, a.wiki_qa, surnames=a.surnames, release=a.release)
        wrng = random.Random(a.seed + 22)
        k = 0
        while k < len(wtrain):
            n = wrng.choice([1, 1, 2])
            convs.append({"cat": wtrain[k][0], "turns": [[noisy(u, wrng), b] for _, u, b in wtrain[k:k + n]]})
            k += n
        extra_evals["eval_wiki.jsonl"] = wevals
    if a.kb:
        import gen_kb_ru
        ktrain, kevals = gen_kb_ru.kb_qa(a.seed, a.kb_reps, surnames=a.surnames, release=a.release)
        krng = random.Random(a.seed + 32)
        krng.shuffle(ktrain)
        cut = len(ktrain) * 3 // 10
        by_s = {}
        for cat, subj, u, b in ktrain[:cut]:
            by_s.setdefault(subj, []).append((cat, u, b))
        for turns in by_s.values():
            for j in range(0, len(turns), 3):
                convs.append({"cat": "kb_contrast", "turns": [[noisy(u, krng), b] for _, u, b in turns[j:j + 3]]})
        k = cut
        while k < len(ktrain):
            n = krng.choice([1, 1, 2, 3])
            convs.append({"cat": ktrain[k][0], "turns": [[noisy(u, krng), b] for _, _, u, b in ktrain[k:k + n]]})
            k += n
        extra_evals["eval_kb.jsonl"] = kevals
    if a.more:
        import gen_extra_ru
        mtrain, mevals = gen_extra_ru.extra_qa(a.seed, a.more, release=a.release)
        mrng = random.Random(a.seed + 50)
        mrng.shuffle(mtrain)
        k = 0
        while k < len(mtrain):
            n = mrng.choice([1, 1, 2])
            convs.append({"cat": mtrain[k][0], "turns": [[noisy(u, mrng), b] for _, u, b in mtrain[k:k + n]]})
            k += n
        extra_evals["eval_more.jsonl"] = mevals
        for cat, turns in gen_extra_ru.conversations(a.seed, a.release):
            convs.append({"cat": cat, "turns": [[noisy(u, mrng), b] for u, b in turns]})
    if a.frank:
        import gen_frank_ru
        if gen_frank_ru.available():
            fconvs, fevals = gen_frank_ru.frank_qa(a.seed, a.frank_reps, release=a.release)
            frng = random.Random(a.seed + 43)
            for cat, turns in fconvs:
                convs.append({"cat": cat, "turns": [[noisy(u, frng), b] for u, b in turns]})
            extra_evals["eval_frank.jsonl"] = fevals
    rng.shuffle(convs)

    bad = 0
    with open(os.path.join(a.out, "sft_train.jsonl"), "w") as f:
        for c in convs:
            # the board prints what norm_ru keeps; a turn with anything else is dropped
            turns = [[u, b] for u, b in c["turns"] if norm_ru(u) and all(norm_ru(p) or not p.strip() for p in b.split("\n"))]
            bad += len(c["turns"]) - len(turns)
            if turns:
                f.write(json.dumps({"cat": c["cat"], "turns": turns}, ensure_ascii=False) + "\n")
    for name, ev in extra_evals.items():
        with open(os.path.join(a.out, name), "w") as f:
            for e in ev:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
    with open(os.path.join(a.out, "eval.jsonl"), "w") as f:
        for cat, q, keys, kind in evals:
            f.write(json.dumps({"cat": cat, "kind": kind, "q": q, "keys": keys}, ensure_ascii=False) + "\n")

    print(f"{len(train)} training turns in {len(convs)} conversations, {len(evals)} eval questions, "
          f"{bad} turns dropped (characters the board can't show); {len(tales)} tales, {len(ts_ru)} TinyStories")
    print("train by cat:", dict(collections.Counter(t[0] for t in train).most_common()))
    print("conversations by cat:", dict(collections.Counter(c["cat"] for c in convs).most_common()))
    print("eval by kind:", dict(collections.Counter(e[3] for e in evals)))


if __name__ == "__main__":
    main()
