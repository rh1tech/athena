"""Question templates for the curated Russian tables (data/facts/curated_ru), ATHENA-RU.

table_facts() -> (rels, items) in gen_qa_ru's shape:
  rels   [Rel]                                               split train/eval there
  items  (cat, entity, rel, question kwargs, answer kwargs, keys)
chat_items(rng) -> jokes and small talk, taught as written.
Generic {q, a, alt} files (everyday.json and the like) become questions with
a few light rewordings each (REPHRASE), as gen_qa's curated items do.
"""
import json
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CUR = os.path.join(HERE, "facts", "curated_ru")
sys.path.insert(0, HERE)
from ru_morph import cap, case, count, join  # noqa: E402


def _load(name):
    p = os.path.join(CUR, name)
    return json.load(open(p)) if os.path.exists(p) else None


# name -> (questions, answers). {x} the subject, {xg} its genitive, {a} the answer
T = {
    "baby": (["как называется детёныш {xg}", "детёныш {xg}", "как зовут детёныша {xg}", "кто детёныш у {xg}",
              "как называют маленького детёныша {xg}", "кто рождается у {xg}", "у {xg} детёныш - это кто"],
             ["Детёныш {xg} - {a}.", "{A}.", "У {xg} рождается {a}."]),
    "sound": (["как говорит {x}", "какой звук издаёт {x}", "что говорит {x}", "как кричит {x}", "{x} говорит как",
               "какие звуки у {xg}"],
              ["{X} говорит \"{a}\".", "\"{A}\"!", "{X} {verb}: \"{a}\"."]),
    "sound_of": (["кто говорит \"{a}\"", "какое животное говорит \"{a}\"", "кто делает \"{a}\"", "чей это звук: \"{a}\"",
                  "кто кричит \"{a}\""],
                 ["\"{A}\" говорит {x}.", "{X}."]),
    "verb": (["что делает {x}", "как подаёт голос {x}", "{x} лает или мычит", "что умеет делать {x} голосом"],
             ["{X} {verb}.", "{Verb}."]),
    "legs": (["сколько ног у {xg}", "сколько лап у {xg}", "у {xg} сколько ног", "сколько у {xg} ног",
              "посчитай ноги у {xg}", "на скольких ногах ходит {x}"],
             ["У {xg} {legs}.", "{a}."]),
    "class": (["{x} - это кто", "к какому классу относится {x}", "{x} - млекопитающее", "{x} - это птица или зверь",
               "кто такой {x} по классу", "{x} - рыба или нет", "какое это животное: {x}"],
              ["{X} - {a}.", "Это {a}."]),
    "diet": (["что ест {x}", "{x} - хищник", "{x} травоядное или хищник", "чем питается {x}", "{x} ест мясо",
              "{x} хищник или нет"],
             ["{X} - {a}.", "{A}."]),
    "home": (["где живёт {x}", "как называется дом {xg}", "где дом у {xg}", "где обитает {x}", "{x} живёт где",
              "какой дом у {xg}"],
             ["{X} живёт {where}.", "{A}.", "Дом {xg} - {a}."]),
    "fly": (["умеет ли {x} летать", "{x} летает", "может ли {x} летать", "летает ли {x}"], ["{a}"]),
    "eggs": (["несёт ли {x} яйца", "{x} откладывает яйца", "{x} вылупляется из яйца", "откладывает ли {x} яйца"], ["{a}"]),
    "male": (["как называется самец {xg}", "как зовут папу {xg}", "самец {xg}", "муж {xg} - это кто"],
             ["Самец {xg} - {a}.", "{A}."]),
    "female": (["как называется самка {xg}", "как зовут маму {xg}", "самка {xg}", "жена {xg} - это кто"],
               ["Самка {xg} - {a}.", "{A}."]),
    "animal_desc": (["кто такой {x}", "расскажи про {xa}", "что за зверь {x}", "что ты знаешь про {xa}", "опиши {xa}"],
                    ["{a}"]),
    "animal_plural": (["как будет {x} во множественном числе", "{x} во множественном числе", "много - это как: {x}",
                       "множественное число слова {x}"],
                      ["Много - это {a}.", "{A}."]),
    "opposite": (["какое слово противоположно слову {x}", "противоположность слова {x}", "антоним к слову {x}",
                  "какой антоним у слова {x}", "противоположное слову {x}", "{x} - наоборот", "скажи наоборот: {x}",
                  "антоним {x}"],
                 ["Противоположность слова {x} - {a}.", "{A}.", "Антоним к слову {x} - {a}."]),
    "synonym": (["подбери синоним к слову {x}", "синоним слова {x}", "как сказать {x} по-другому", "другое слово для {x}",
                 "какое слово значит то же, что {x}", "синоним к {x}", "похожее слово на {x}"],
                ["Синоним к слову {x} - {a}.", "{A}.", "Можно сказать: {a}."]),
    "translate": (["как будет {x} по-{L}", "как сказать {x} по-{L}", "переведи слово {x} на {Lacc} язык", "{x} по-{L}",
                   "как по-{L} {x}", "переведи на {Lacc}: {x}", "как перевести слово {x} на {Lacc}"],
                  ["По-{L} {x} - {a}.", "{A}.", "{X} по-{L} будет {a}."]),
    "translate_from": (["что значит {a} по-{L}", "как переводится {a}", "что означает слово {a}",
                        "переведи с {Lgen}: {a}", "{a} - это что по-русски"],
                       ["{A} по-русски - {x}.", "{X}."]),
}
LANG = {"en": ("английски", "английский", "английского"), "de": ("немецки", "немецкий", "немецкого"),
        "fr": ("французски", "французский", "французского"), "es": ("испански", "испанский", "испанского")}
WHERE = {"нора": "в норе", "берлога": "в берлоге", "гнездо": "в гнезде", "дупло": "в дупле", "конура": "в конуре",
         "улей": "в улье", "муравейник": "в муравейнике", "логово": "в логове", "хатка": "в хатке", "пещера": "в пещере",
         "паутина": "в паутине", "раковина": "в раковине", "панцирь": "в панцире", "льдина": "на льдине",
         "трава": "в траве", "луг": "на лугу", "лес": "в лесу", "саванна": "в саванне", "джунгли": "в джунглях",
         "пустыня": "в пустыне", "океан": "в океане", "море": "в море", "река": "в реке", "озеро": "на озере",
         "пруд": "в пруду", "болото": "на болоте", "вода": "в воде", "камни": "среди камней", "дом": "в доме",
         "коровник": "в коровнике", "конюшня": "в конюшне", "свинарник": "в свинарнике", "овчарня": "в овчарне",
         "сарай": "в сарае", "курятник": "в курятнике", "Австралия": "в Австралии", "Антарктида": "в Антарктиде",
         "Арктика": "в Арктике", "бамбуковый лес": "в бамбуковом лесу", "тропический лес": "в тропическом лесу"}


EN_CAPS = {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "january", "february",
           "march", "april", "may", "june", "july", "august", "september", "october", "november", "december",
           "merry christmas"}


class Rel:
    def __init__(self, name, qs, ans):
        self.name, self.qs, self.ans = name, qs, ans


def table_facts():
    rels = [Rel(k, qs, ans) for k, (qs, ans) in T.items()]
    rmap = {r.name: r for r in rels}
    items = []

    def add(cat, ent, rel, kw, keys):
        kw = dict(kw)
        for k in list(kw):
            if isinstance(kw[k], str) and k.islower():
                kw.setdefault(k[:1].upper() + k[1:], cap(kw[k]))
        items.append((cat, ent, rmap[rel], kw, kw, keys))

    for an in _load("animals.json") or []:
        x = an["name"]
        base = {"x": x, "xg": case(x, "gent"), "xa": case(x, "accs")}
        add("animal", x, "baby", {**base, "a": an["baby"]}, [an["baby"]])
        if an.get("sound"):
            add("animal", x, "sound", {**base, "a": an["sound"], "verb": an.get("verb", "говорит")}, [an["sound"]])
            add("animal", x, "sound_of", {**base, "a": an["sound"]}, [x, case(x, "nomn")])
        if an.get("verb"):
            add("animal", x, "verb", {**base, "verb": an["verb"]}, [an["verb"]])
        add("animal", x, "legs", {**base, "a": str(an["legs"]), "legs": count(an["legs"], "нога") if an["legs"] else "нет ног"},
            [str(an["legs"])] if an["legs"] else ["нет"])
        add("animal", x, "class", {**base, "a": an["class"]}, [an["class"].split()[0][:6]])
        add("animal", x, "diet", {**base, "a": an["diet"]}, [an["diet"][:6]])
        add("animal", x, "home", {**base, "a": an["home"], "where": WHERE.get(an["home"], "в " + case(an["home"], "loct"))},
            [an["home"][:5]])
        p = an["plural"]
        add("animal", x, "fly", {**base, "a": f"Да, {p} умеют летать." if an["fly"] else f"Нет, {p} не умеют летать."},
            ["да" if an["fly"] else "нет"])
        add("animal", x, "eggs", {**base, "a": f"Да, {p} откладывают яйца." if an["eggs"] else f"Нет, {p} не откладывают яйца."},
            ["да" if an["eggs"] else "нет"])
        for sex in ("male", "female"):
            if an.get(sex):
                add("animal", x, sex, {**base, "a": an[sex]}, [an[sex]])
        add("animal", x, "animal_desc", {**base, "a": an["description"]}, [an["class"].split()[0][:6]])
        if p != x:
            add("animal", x, "animal_plural", {**base, "a": p}, [p])

    w = _load("words.json") or {}
    opp = {}
    for a, b in w.get("opposites", []):
        opp.setdefault(a, []).append(b)
        opp.setdefault(b, []).append(a)
    for x, vs in opp.items():
        add("words", x, "opposite", {"x": x, "a": join(vs, "или")}, vs)
    for x, vs in w.get("synonyms", []):
        add("words", x, "synonym", {"x": x, "a": vs[0]}, vs)

    tr = _load("translations.json") or {}
    en = json.load(open(os.path.join(HERE, "facts", "curated", "translations.json")))
    for t in en:
        ru = tr.get("ru", {}).get(t["en"])
        if not ru:
            continue
        for code, (L, Lacc, Lgen) in LANG.items():
            a = t["en"] if code == "en" else t.get(code)
            if not a:
                continue
            if code == "en" and (a in EN_CAPS or a == "i"):      # May, Monday, I
                a = a.upper() if a == "i" else cap(a)
            kw = {"x": ru, "a": a, "L": L, "Lacc": Lacc, "Lgen": Lgen}
            add("translate", f"{ru}/{code}", "translate", kw, [a])
            if code == "en":
                add("translate", f"{ru}/from_{code}", "translate_from", kw, [ru])
    return rels, items


# generic Q/A: a few rewordings of a canonical question
REPHRASE = [
    (r"^что такое (.*)$", ["что значит {0}", "объясни, что такое {0}", "ты знаешь, что такое {0}"]),
    (r"^кто (.*)$", ["ты знаешь, кто {0}", "скажи, кто {0}"]),
    (r"^сколько (.*)$", ["скажи, сколько {0}", "ты знаешь, сколько {0}"]),
    (r"^где (.*)$", ["ты знаешь, где {0}", "скажи, где {0}"]),
    (r"^какой (.*)$|^какая (.*)$|^какое (.*)$|^какие (.*)$", None),
    (r"^почему (.*)$", ["объясни, почему {0}", "а почему {0}"]),
    (r"^как (.*)$", ["скажи, как {0}", "ты знаешь, как {0}"]),
]


def rephrase(q):
    q = q.lower().strip().rstrip("?")
    out = [q]
    for pat, fs in REPHRASE:
        m = re.match(pat, q)
        if m:
            if fs is None:
                out += ["скажи, " + q, "ты знаешь, " + q]
            else:
                out += [f.format(m.group(1)) for f in fs]
            break
    return out


def curated_qa():
    """(topic, wordings, answer, keys) from every generic {q, a, alt} file"""
    out = []
    if not os.path.isdir(CUR):
        return out
    for fn in sorted(os.listdir(CUR)):
        if not fn.endswith(".json") or fn in ("animals.json", "words.json", "translations.json", "jokes.json",
                                               "smalltalk.json", "basics_more.json"):   # round 5's: gen_extra_ru
            continue
        data = json.load(open(os.path.join(CUR, fn)))
        for it in data if isinstance(data, list) else data.get("items", []):
            if isinstance(it, dict) and "q" in it and "a" in it:
                ans = it.get("full") or cap(it["a"].strip())
                if ans[-1] not in ".!?":
                    ans += "."
                qs = [rephrase(q) for q in ([it["q"]] + it.get("also", []))]
                out.append((it.get("topic", fn[:-5]), [w for ws in qs for w in ws], ans, [it["a"]] + it.get("alt", [])))
    return out


JOKE_Q = ["расскажи шутку", "пошути", "расскажи анекдот", "скажи что-нибудь смешное", "рассмеши меня", "шутку, пожалуйста",
          "хочу шутку", "ещё шутку", "загадай загадку", "давай загадку", "знаешь шутку"]
GUESS = ["не знаю", "что", "почему", "скажи", "сдаюсь", "понятия не имею", "и что"]


def chat_items(rng):
    out = []
    for j in _load("jokes.json") or []:
        q = rng.choice(JOKE_Q)
        out.append(("joke", [[q, f"{j['setup']} {j['punchline']}"]]))
        out.append(("joke", [[q, j["setup"]], [rng.choice(GUESS), j["punchline"]]]))
    st = _load("smalltalk.json") or {}
    for e in st.get("exchanges", []):
        out.append(("smalltalk", [[e["user"], e["bot"]]]))
    for d in st.get("dialogs", []):
        out.append(("smalltalk", [[t["user"], t["bot"]] for t in d]))
    return out


if __name__ == "__main__":
    rels, items = table_facts()
    rng = random.Random(0)
    from collections import Counter
    print(len(items), Counter(i[2].name for i in items))
    for cat, ent, r, qkw, akw, keys in rng.sample(items, 30):
        print(rng.choice(r.qs).format(**qkw), "->", rng.choice(r.ans).format(**akw), keys)
    print(len(curated_qa()), "generic")
