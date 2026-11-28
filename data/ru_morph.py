"""Russian grammar for the generated Q/A (ATHENA-RU), on pymorphy3.

  case("Соединённые Штаты Америки", "gent")  -> "Соединённых Штатов Америки"
  where("Франция")  -> "во Франции";  where("Куба") -> "на Кубе"
  about("Испания")  -> "об Испании"
  count(5, "игрок") -> "5 игроков"
  past("родился", "female") -> "родилась"

Person names are not inflected: the templates keep them in the nominative
("когда родился Лев Толстой"). A phrase inflects up to and including its head noun: adjectives and
participles before it agree with it, what follows (a genitive, a name in
quotes) stays. Indeclinable words (Перу, Мали, кечуа) stay as they are.
Capitalisation and ё are kept from the input.
"""
import functools
import re

import pymorphy3

M = pymorphy3.MorphAnalyzer()

# countries and places one is "на", not "в" (на Кубе, на Филиппинах)
NA = {"куба", "кипр", "мальта", "ямайка", "гаити", "филиппины", "мадагаскар", "шри-ланка", "багамы",
      "багамские острова", "мальдивы", "маврикий", "сейшельские острова", "фиджи", "тайвань", "гренада",
      "барбадос", "доминика", "сент-люсия", "тринидад и тобаго", "соломоновы острова", "маршалловы острова",
      "науру", "тувалу", "кирибати", "тонга", "самоа", "коморы", "кабо-верде", "антигуа и барбуда",
      "сент-китс и невис", "сент-винсент и гренадины", "сан-томе и принсипи", "гренландия", "сицилия",
      "сахалин", "камчатка", "урал", "кавказ", "аляска", "ява", "суматра", "борнео", "крит", "корсика",
      "сардиния"}
VOWELS = set("аеёиоуыэюяaeiou")


def _keep_case(src, dst):
    """dst spelled with src's capitalisation (pymorphy3 returns lowercase)"""
    if src.isupper() and len(src) > 1:
        return dst.upper()
    if src[:1].isupper():
        dst = dst[:1].upper() + dst[1:]
    return dst


def _parse(w):
    ps = M.parse(w)
    # prefer the nominative reading, a noun over other parts of speech
    ps = sorted(ps, key=lambda p: (("nomn" not in p.tag), (p.tag.POS not in ("NOUN", "ADJF", "PRTF")), -p.score))
    return ps[0]


# words pymorphy3 does not know (мейтнерий, оганесон) decline as a known word with their ending
ANALOG = [("ий", "гелий"), ("он", "неон")]


def _by_analogy(w, case):
    for end, model in ANALOG:
        if w.lower().endswith(end):
            f = _parse(model).inflect({case})
            if f:
                return _keep_case(w, w[:-len(end)].lower() + f.word[len(model) - len(end):])
    return w


def _infl_word(w, case, number=None, anim=None):
    if not M.word_is_known(w.lower()) and "-" not in w and w[:1].islower():
        return _by_analogy(w, case)
    if "-" in w and not w.startswith("-"):
        # Шри-Ланка -> Шри-Ланки, Улан-Батор -> Улан-Батора: the last part inflects
        head, _, last = w.rpartition("-")
        return head + "-" + _infl_word(last, case, number, anim)
    p = _parse(w)
    if "nomn" not in p.tag and w[:1].islower():   # a guess that is not even nominative
        return _by_analogy(w, case)
    if "Fixd" in p.tag or p.tag.POS not in ("NOUN", "ADJF", "PRTF", "NUMR"):
        return w
    want = {case}
    if number:
        want.add(number)
    # an adjective's accusative follows its noun's animacy: "в Западно-Корейский залив"
    keep = {p.tag.gender} if p.tag.gender and "plur" not in want else set()
    f = p.inflect(want | keep | {anim}) if anim and p.tag.POS in ("ADJF", "PRTF") and case == "accs" else None
    f = f or p.inflect(want)
    if f is None:
        return w
    out = f.word
    if "ё" not in w.lower():
        out = out.replace("ё", "е")
    return _keep_case(w, out)


@functools.lru_cache(maxsize=200000)
def case(phrase, c):
    """the phrase in case c (gent, datv, accs, ablt, loct)"""
    if c == "nomn" or not phrase:
        return phrase
    words = phrase.split(" ")
    out = []
    head_done = False
    anim = None
    for i, w in enumerate(words):          # the head noun's animacy, for adjectives in the accusative
        ps = M.parse(w.split("-")[-1])
        if i + 1 < len(words) and any(x.tag.POS in ("ADJF", "PRTF") and "nomn" in x.tag for x in ps):
            continue                       # "Гданьский залив": an adjective, not the surname
        q = [x for x in ps if x.tag.POS == "NOUN" and "nomn" in x.tag]
        if q:
            anim = q[0].tag.animacy
            break
    for i, w in enumerate(words):
        if head_done or not re.fullmatch(r"[А-Яа-яЁё-]+", w):
            out.append(w)
            head_done = head_done or w != "и"
            continue
        p = _parse(w)
        nxt_noun = i + 1 < len(words) and any(q.tag.POS == "NOUN" for q in M.parse(words[i + 1]))
        adj = [q for q in M.parse(w) if q.tag.POS in ("ADJF", "PRTF") and "nomn" in q.tag]
        if adj and nxt_noun:               # "македонский язык": not the surname Македонский
            p = adj[0]
        if p.tag.POS in ("ADJF", "PRTF", "NUMR") and "nomn" in p.tag:
            out.append(_infl_word(w, c, "plur" if "plur" in p.tag else None, anim))
            continue
        if p.tag.POS == "NOUN" and ("nomn" in p.tag or w[:1].islower()):
            out.append(_infl_word(w, c, "plur" if "plur" in p.tag else None))
            # "Тринидад и Тобаго": both nouns of a coordination inflect
            nxt = words[i + 1] if i + 1 < len(words) else ""
            head_done = nxt != "и"
            continue
        out.append(w)
        head_done = True
    return " ".join(out)


def _prep_v(word_loct):
    w = word_loct.lower()
    # во Франции, во Вьетнаме, во Владивостоке; в Вене (в + vowel after в)
    if len(w) > 1 and w[0] in "вф" and w[1] not in VOWELS:
        return "во"
    if w.startswith(("мне", "все", "вся", "всё")):
        return "во"
    return "в"


def where(place):
    """в/во/на + the prepositional: 'во Франции', 'на Кубе', 'в Перу'"""
    loc = case(place, "loct")
    if place.lower() in NA:
        return "на " + loc
    return _prep_v(loc) + " " + loc


def about(x):
    """о/об + the prepositional: 'об Испании', 'о Франции'"""
    loc = case(x, "loct")
    return ("об " if loc[:1].lower() in "аиоуэ" else "о ") + loc


def count(n, noun):
    """'1 игрок', '3 игрока', '5 игроков'"""
    p = _parse(noun)
    f = p.make_agree_with_number(n)
    return f"{n} {_keep_case(noun, f.word) if f else noun}"


def past(verb_masc, gender):
    """a past-tense verb for the subject: родился -> родилась for a woman"""
    if gender != "female":
        return verb_masc
    for p in M.parse(verb_masc):
        if p.tag.POS == "VERB" and "past" in p.tag:
            f = p.inflect({"femn", "sing"})
            if f:
                return f.word
    return verb_masc


def be_past(gender, plural=False):
    return "были" if plural else "была" if gender == "female" else "был"


def gender_of(phrase):
    """grammatical gender of a phrase's head noun: masc, femn, neut, plur"""
    for w in phrase.split():
        p = _parse(w.split("-")[-1])
        if p.tag.POS == "NOUN":
            if "plur" in p.tag:
                return "plur"
            return p.tag.gender or "masc"
    return "masc"


def cap(s):
    return s[:1].upper() + s[1:]


def join(xs, conj="и"):
    xs = list(xs)
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + f" {conj} " + xs[-1]


if __name__ == "__main__":
    for x in ["Франция", "Перу", "Соединённые Штаты Америки", "Нидерланды", "Новая Зеландия", "Шри-Ланка",
              "Куба", "Вьетнам", "Тринидад и Тобаго", "Южная Корея", "Объединённые Арабские Эмираты",
              "Центральноафриканская Республика", "Улан-Батор", "Мексика", "Великобритания", "Россия"]:
        print(f"{x:36s} | {case(x, 'gent'):38s} | {where(x):38s} | {about(x)}")
    for n in (1, 2, 5, 11, 21, 22, 25):
        print(count(n, "игрок"), count(n, "протон"), count(n, "буква"))
    print(past("родился", "female"), past("умер", "female"), past("написал", "female"))
