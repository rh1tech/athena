"""Round 4 of ATHENA-RU's chat set: the basic questions, asked every way people ask them.

extra_qa(seed) -> (train turns [(cat, user, bot)], eval items for eval_more.jsonl)

Round 3 answered 98% of the questions it had been fixed against and 76% of a
fresh set: a fact seen in one wording was not found under another ("какая
планета красная" against "какую планету называют красной"), well-known
people asked by surname got nonsense, works without quotes or in another
case were not recognised, and "США" or "Белоруссия" were not countries.
So, from data/facts/curated_ru:
  people.json  ~110 famous people: who they are, asked by full name and by
               surname, in a dozen wordings
  works.json   ~90 famous works: who wrote, painted or composed them, the
               title in the nominative, accusative and genitive, with and
               without quotes
  also.json    more wordings for the most basic curated questions
plus the well-known countries again under the names people use (США,
Белоруссия...), synonyms (round 3 answered them with antonyms) and made-up
surnames ("кто такой шмурдыбрык": I don't know). Every group keeps ~20% of
its wordings for eval only (eval_more.jsonl). Its own random.Random(seed +
51..): nothing here moves the other eval files.
"""
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CUR = os.path.join(HERE, "facts", "curated_ru")
sys.path.insert(0, HERE)
from ru_morph import cap, case  # noqa: E402


def _load(name):
    return json.load(open(os.path.join(CUR, name)))


RELEASE = False


def split(qs, rng, frac=0.2):
    qs = qs[:]
    rng.shuffle(qs)
    k = max(1, round(len(qs) * frac))
    # release: every wording is taught; the eval ones still exist for eval_more.jsonl
    return (qs if RELEASE else qs[k:]), qs[:k]


# ---- people ------------------------------------------------------------------
PQ = {"m": ["кто такой {x}", "кто был {x}", "{x} - кто это", "кто это - {x}", "чем знаменит {x}", "кем был {x}",
            "расскажи, кто такой {x}", "скажи, кто такой {x}", "{x} - это кто", "ты знаешь, кто такой {x}",
            "чем известен {x}", "кто он - {x}"],
      "f": ["кто такая {x}", "кто была {x}", "{x} - кто это", "кто это - {x}", "чем знаменита {x}", "кем была {x}",
            "расскажи, кто такая {x}", "скажи, кто такая {x}", "{x} - это кто", "ты знаешь, кто такая {x}",
            "чем известна {x}", "кто она - {x}"],
      "p": ["кто такие {x}", "кто были {x}", "{x} - кто это", "кто это - {x}", "чем знамениты {x}", "кем были {x}",
            "расскажи, кто такие {x}", "скажи, кто такие {x}", "{x} - это кто", "ты знаешь, кто такие {x}",
            "чем известны {x}", "кто они - {x}"]}
# epithets and numerals are not surnames: "Пётр Первый" is not asked as "первый"
NOT_SURNAME = {"Первый", "Вторая", "Грозный", "Невский", "Донской", "Македонский", "Цезарь", "Райт", "Мефодий",
               "Бонапарт"}


def surname(name):
    w = name.split()
    if len(w) < 2 or w[-1] in NOT_SURNAME:
        return "Наполеон" if name == "Наполеон Бонапарт" else None
    if w[-2] in ("ван", "да", "де", "Конан"):          # ван Гог, да Винчи, Конан Дойл
        return " ".join(w[-2:]) if w[-2] == "Конан" else (w[0] if w[-2] == "да" else cap(" ".join(w[-2:])))
    return w[-1]


def people_qa(rng, reps):
    rows = _load("people.json")
    count = {}
    for name, g, desc in rows:
        s = surname(name)
        if s:
            count[s] = count.get(s, 0) + 1
    tr_q, ev_q = {}, {}
    for g in PQ:
        tr_q[g], ev_q[g] = split(PQ[g], rng)
    train, evals = [], []
    for name, g, desc in rows:
        ans = f"{name} - {desc}."
        names = [name] + ([surname(name)] if surname(name) and count[surname(name)] == 1 else [])
        key = desc.split(",")[0].split()[-1]        # "поэт", "композитор": the head of the description
        for _ in range(reps):
            x = rng.choice(names)
            train.append(("people", rng.choice(tr_q[g]).format(x=x), ans))
        for x in names:
            evals.append({"cat": "people", "kind": "wording", "q": rng.choice(ev_q[g]).format(x=x).lower(), "keys": [key]})
    return train, evals


# ---- works -------------------------------------------------------------------
WQ = {
    "write": ["кто написал {acc}", "кто автор {gen}", "кто написал {kacc} {nom}", "чья это книга - {nom}",
              "{nom} - кто написал", "кто написал \"{nom}\"", "кто сочинил {acc}", "{nom} - чьё это произведение",
              "назови автора {gen}", "{nom} кто автор", "кто придумал {acc}", "чьё произведение {nom}"],
    "music": ["кто написал {acc}", "кто сочинил {acc}", "кто автор {gen}", "кто композитор {gen}", "{nom} - чья музыка",
              "кто написал музыку {gen}", "{nom} - кто написал", "кто написал {kacc} {nom}", "чей это {kind} - {nom}"],
    "paint": ["кто нарисовал {acc}", "кто написал картину {nom}", "кто автор {gen}", "чья картина {nom}",
              "{nom} - чья картина", "кто художник {gen}", "кто написал {acc}", "{nom} - кто нарисовал",
              "кто создал {acc}"],
    "make": ["кто придумал {acc}", "кто создал {acc}", "кто автор {gen}", "кто изобрёл {acc}", "{nom} - кто придумал"],
}
GROUP = {"балет": "music", "опера": "music", "соната": "music", "концерты": "music", "симфоническая сказка": "music",
         "картина": "paint", "скульптура": "paint", "игра": "make"}
FEMALE = {"Джоан Роулинг", "Астрид Линдгрен", "Лилиан Муур"}
PLURAL = {"Ильф и Петров", "братья Гримм"}


def works_qa(rng, reps):
    rows = _load("works.json")
    tr_q, ev_q = {}, {}
    for g in WQ:
        tr_q[g], ev_q[g] = split(WQ[g], rng)
    train, evals = [], []
    for nom, author, kind, acc, gen in rows:
        g = GROUP.get(kind, "write")
        verb = {"write": "написал", "music": "написал", "paint": "написал", "make": "придумал"}[g]
        verb = verb + ("и" if author in PLURAL else "а" if author in FEMALE else "")
        if g == "paint" and kind == "скульптура":
            verb = "создал"
        kacc = case(kind, "accs")
        kw = {"nom": nom.lower(), "acc": acc.lower(), "gen": gen.lower(), "kacc": kacc, "kind": kind}
        ans = [f"{cap(kind)} \"{nom}\" {verb} {author}.", f"{author}.", f"Автор - {author}."]
        key = author.split()[-1]
        for _ in range(reps):
            train.append(("works", rng.choice(tr_q[g]).format(**kw), rng.choice(ans)))
        evals.append({"cat": "works", "kind": "wording", "q": rng.choice(ev_q[g]).format(**kw), "keys": [key]})
    return train, evals


# ---- more wordings for the basic curated questions ------------------------------
def also_qa(rng, reps):
    import gen_tables_ru
    by_q = {qs[0]: (cat, ans, keys) for cat, qs, ans, keys in gen_tables_ru.curated_qa()}
    train, evals = [], []
    for q, alts in _load("also.json").items():
        if q.startswith("_") or q not in by_q:
            continue
        cat, ans, keys = by_q[q]
        alts = alts[:]
        rng.shuffle(alts)
        held = alts[:1] if len(alts) >= 3 and not RELEASE else []
        for _ in range(reps):
            train.append(("basic_" + cat, rng.choice([a for a in alts if a not in held]), ans))
        for h in held:
            evals.append({"cat": "basic_" + cat, "kind": "wording", "q": h, "keys": keys})
    return train, evals


# ---- countries under the names people use ------------------------------------------
ALIASES = {"United States": ["США", "Америка"], "Belarus": ["Белоруссия"], "United Kingdom": ["Британия", "Англия"],
           "United Arab Emirates": ["ОАЭ", "Эмираты"], "North Korea": ["КНДР"], "South Korea": ["Корея"],
           "Moldova": ["Молдова"], "Kyrgyzstan": ["Кыргызстан"], "Czech Republic": ["Чешская Республика"],
           "Netherlands": ["Голландия"], "Ivory Coast": ["Кот-д'Ивуар"], "Myanmar": ["Бирма"],
           "Democratic Republic of the Congo": ["ДР Конго"], "Central African Republic": ["ЦАР"]}
FAMOUS = ["Russia", "United States", "China", "Germany", "France", "United Kingdom", "Italy", "Spain", "Japan", "India",
          "Brazil", "Canada", "Australia", "Mexico", "Egypt", "Turkey", "Ukraine", "Belarus", "Kazakhstan", "Poland",
          "Finland", "Sweden", "Norway", "Greece", "Portugal", "Argentina", "South Korea", "North Korea", "Israel",
          "Iran", "Iraq", "Saudi Arabia", "South Africa", "Nigeria", "Kenya", "Indonesia", "Thailand", "Vietnam",
          "Mongolia", "Georgia", "Armenia", "Azerbaijan", "Uzbekistan", "Kyrgyzstan", "Tajikistan", "Turkmenistan",
          "Latvia", "Lithuania", "Estonia", "Moldova", "Austria", "Switzerland", "Netherlands", "Belgium",
          "Czech Republic", "Hungary", "Romania", "Bulgaria", "Serbia", "Cuba", "Chile", "Peru", "Colombia",
          "Venezuela", "New Zealand", "Denmark", "Ireland", "Pakistan", "Afghanistan", "United Arab Emirates"]


def countries_qa(rng, reps):
    import gen_qa_ru as Q
    from ru_morph import where
    rels = {r.name: r for r in Q.COUNTRY_RELS}
    train, evals = [], []
    for c in Q.countries_ru():
        if c["en"] not in FAMOUS:
            continue
        names = [c["name"]] + ALIASES.get(c["en"], [])
        items = list(Q.country_items([c]))
        for name in names:
            base = {"x": name, "X": cap(name), "xg": case(name, "gent"), "xw": where(name), "XW": cap(where(name)),
                    "xi": case(name, "ablt")}
            for cat, ent, r, qkw, akw, keys in items:
                if r.name not in ("capital", "language", "currency", "continent", "neighbours"):
                    continue
                n = reps if name == c["name"] else reps * 2      # the names round 3 never saw: more
                for _ in range(n):
                    q = Q.fill(rng.choice(r.qs), **base)
                    a = Q.neighbours_none(akw) if akw.get("none") else [Q.fill(t, **dict(akw, x=c["name"])) for t in r.ans]
                    train.append(("country_more", q, rng.choice(a)))
                if name != c["name"] and r.name == "capital":
                    evals.append({"cat": "country_more", "kind": "wording", "q": Q.fill(rng.choice(r.qs), **base).lower(),
                                  "keys": keys})
    return train, evals


# ---- synonyms (round 3 answered them with antonyms) and made-up surnames ---------------
def synonyms_qa(rng, reps):
    import gen_tables_ru as T
    rels = {r.name: r for r in T.table_facts()[0]}
    train = []
    for x, vs in _load("words.json")["synonyms"]:
        for _ in range(reps):
            q = rng.choice(rels["synonym"].qs).format(x=x)
            train.append(("synonym", q, rng.choice(rels["synonym"].ans).format(x=x, a=vs[0], A=cap(vs[0]))))
    return train, []


# ---- round 5: what round 4 still missed ---------------------------------------------
MONTHS = "январь февраль март апрель май июнь июль август сентябрь октябрь ноябрь декабрь".split()
DAYS = "понедельник вторник среда четверг пятница суббота воскресенье".split()
MONTH_DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]


def calendar_qa(rng, n):
    """the order of months and weekdays ("какой месяц после марта": round 4 said февраль)"""
    train = []
    for _ in range(n):
        k = rng.randrange(6)
        if k < 2:
            i = rng.randrange(12)
            m, nx, pv = MONTHS[i], MONTHS[(i + 1) % 12], MONTHS[i - 1]
            if k == 0:
                q = rng.choice(["какой месяц идёт после {g}", "какой месяц после {g}", "что за месяц после {g}",
                                "какой месяц следует за {i}", "какой месяц наступает после {g}"])
                train.append(("calendar", q.format(g=case(m, "gent"), i=case(m, "ablt")),
                              rng.choice([f"После {case(m, 'gent')} идёт {nx}.", f"{cap(nx)}."])))
            else:
                q = rng.choice(["какой месяц идёт перед {i}", "какой месяц перед {i}", "какой месяц был до {g}"])
                train.append(("calendar", q.format(g=case(m, "gent"), i=case(m, "ablt")),
                              rng.choice([f"Перед {case(m, 'ablt')} идёт {pv}.", f"{cap(pv)}."])))
        elif k == 2:
            i = rng.randrange(12)
            q = rng.choice(["какой по счёту месяц {m}", "каким по счёту идёт {m}", "{m} - какой месяц по счёту",
                            "какой номер у месяца {m}"]).format(m=MONTHS[i])
            train.append(("calendar", q, f"{cap(MONTHS[i])} - {i + 1}-й месяц года."))
        elif k == 3:
            i = rng.randrange(12)
            q = rng.choice(["сколько дней в {l}", "сколько дней в месяце {m}", "сколько дней длится {m}"]).format(
                l=case(MONTHS[i], "loct"), m=MONTHS[i])
            extra = " В високосный год - 29." if i == 1 else ""
            train.append(("calendar", q, f"В {case(MONTHS[i], 'loct')} {MONTH_DAYS[i]} дней.{extra}"
                          .replace("31 дней", "31 день")))
        else:
            i = rng.randrange(7)
            d, nx, pv = DAYS[i], DAYS[(i + 1) % 7], DAYS[i - 1]
            if k == 4:
                q = rng.choice(["какой день недели после {d}", "какой день идёт после {g}", "что будет после {g}",
                                "какой день наступает после {g}"]).format(d=case(d, "gent"), g=case(d, "gent"))
                train.append(("calendar", q, rng.choice([f"После {case(d, 'gent')} идёт {nx}.", f"{cap(nx)}."])))
            else:
                q = rng.choice(["какой день недели перед {i}", "какой день идёт перед {i}", "какой день был до {g}"]
                               ).format(i=case(d, "ablt"), g=case(d, "gent"))
                train.append(("calendar", q, rng.choice([f"Перед {case(d, 'ablt')} идёт {pv}.", f"{cap(pv)}."])))
    return train, []


def parity_qa(rng, n):
    """parity asked as people ask it: "чётное ли число 17" (not in gen_qa_ru's MATH)"""
    train = []
    for _ in range(n):
        a = rng.randint(0, 200)
        even = a % 2 == 0
        t = rng.choice(["чётное ли число {a}", "число {a} чётное", "{a} чётное или нет", "является ли {a} чётным",
                        "нечётное ли число {a}", "{a} - это чётное число", "{a} нечётное число"])
        asks_even = "нечётн" not in t
        yes = even if asks_even else not even
        word = "чётное" if even else "нечётное"
        train.append(("math_parity", t.format(a=a), f"{'Да' if yes else 'Нет'}, {a} - {word} число."))
    return train, []


def carry_qa(rng, n):
    """two-digit sums that carry (round 4: 34 + 58 = 82) and differences that borrow"""
    import gen_qa_ru as Q
    train = []
    for i in range(n):
        if i % 2 == 0:
            a, b = rng.randint(10, 99), rng.randint(10, 99)
            while a % 10 == 0:                  # nothing carries onto a 0
                a = rng.randint(10, 99)
            while (a % 10) + (b % 10) < 10:
                b = rng.randint(10, 99)
            k, r = "add", a + b
        else:
            a = rng.randint(20, 199)
            while a % 10 == 9:                  # nothing borrows from a 9
                a = rng.randint(20, 199)
            b = rng.randint(11, a)
            while (a % 10) >= (b % 10):
                b = rng.randint(11, a)
            k, r = "sub", a - b
        qs, ans = Q.MATH[k]
        train.append((f"math_{k}", rng.choice(qs).format(a=a, b=b), Q.fill(rng.choice(ans), a=str(a), b=str(b), r=str(r))))
    return train, []


def basics_more_qa(rng, reps):
    train = []
    for it in _load("basics_more.json"):
        ans = it.get("full") or cap(it["a"]) + "."
        for _ in range(reps):
            train.append(("basic_more", rng.choice([it["q"]] + it.get("also", [])), ans))
    return train, []


def synant_qa(rng, n):
    """a synonym and an antonym of one word in one conversation, so the two stay apart
    (round 4: "синоним слова смелый" -> "трусливый"); returned as 2-turn items"""
    w = _load("words.json")
    opp = {a: b for a, b in w["opposites"]}
    opp.update({b: a for a, b in w["opposites"]})
    syn = {x: vs for x, vs in w["synonyms"]}
    both = [x for x in syn if x in opp]
    out = []
    for _ in range(n):
        x = rng.choice(both)
        t1 = (rng.choice(["синоним слова {x}", "подбери синоним к слову {x}", "синоним к {x}", "другое слово для {x}"])
              .format(x=x), f"Синоним к слову {x} - {syn[x][0]}.")
        t2 = (rng.choice(["а антоним", "антоним слова {x}", "а противоположное", "какой антоним у слова {x}"]).format(x=x),
              f"Антоним к слову {x} - {opp[x]}.")
        # "а антоним" leans on the turn before; a full question can come first
        out.append(("synonym", [t1, t2] if t2[0].startswith("а ") or rng.random() < 0.5 else [t2, t1]))
    return out


SURNAME_SYL = "шмур ды брык зар кол пин тре вул гор мак сод бер лан тук фер жиз рог плю квар дос нек".split()
SURNAME_END = ["ов", "ин", "ский", "ык", "ер", "енко", "ич", "ман", "ак"]


def fake_people(rng, n):
    train, evals = [], []
    for i in range(n):
        f = cap("".join(rng.choice(SURNAME_SYL) for _ in range(rng.randint(1, 2))) + rng.choice(SURNAME_END))
        q = rng.choice(PQ["m"]).format(x=f)
        item = ("unknown_person", q, f"Я не знаю, кто такой {f}.")
        (evals.append({"cat": "unknown_person", "kind": "unknown", "q": q.lower(), "keys": ["не знаю"]})
         if i % 20 == 0 else train.append(item))
    return train, evals


def extra_qa(seed, reps=16, release=False):
    global RELEASE
    RELEASE = release
    out_train, out_eval = [], []
    # made-up surnames well below the real people: too many and real surnames get "I don't know"
    for k, (fn, n) in enumerate([(people_qa, reps * 3 // 2), (works_qa, reps), (also_qa, max(4, reps // 2)),
                                 (countries_qa, max(2, reps // 4)), (synonyms_qa, reps),
                                 (fake_people, max(1500, reps * 80))]):
        tr, ev = fn(random.Random(seed + 51 + k), n)
        out_train += tr
        out_eval += ev
    if release:                         # round 5's additions (no eval items of their own)
        for k, (fn, n) in enumerate([(calendar_qa, 6000), (parity_qa, 3000), (carry_qa, 40000),
                                     (basics_more_qa, reps * 2)]):
            out_train += fn(random.Random(seed + 61 + k), n)[0]
    return out_train, out_eval


def conversations(seed, release=False):
    """multi-turn items of their own (synonym, then antonym of one word)"""
    return synant_qa(random.Random(seed + 70), 3000) if release else []


if __name__ == "__main__":
    from collections import Counter
    tr, ev = extra_qa(1)
    print(len(tr), "turns,", len(ev), "eval items", Counter(t[0] for t in tr))
    rng = random.Random(2)
    for t in rng.sample(tr, 40):
        print(t[0], "|", t[1], "->", t[2])
    for e in rng.sample(ev, 10):
        print("EVAL", e)
