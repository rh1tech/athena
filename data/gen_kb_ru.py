"""Knowledge Q/A from Wikidata in Russian (ATHENA-RU's gen_kb.py).

  kb_qa(seed, reps) -> (train turns [(cat, subject, user, bot)], eval items)

The English facts (data/fetch_wikidata.py, data/facts/wikidata/*.json),
filtered as gen_kb's --kb-focus does (well-known subjects, broken relations
dropped), with every subject and value renamed through its QID
(data/fetch_ru_labels.py: labels.json, genders.json). A fact whose subject
or value has no Russian label is dropped, not guessed.

Grammar: a person's name stays in the nominative and the verb agrees with
their gender ("Мария Кюри родилась"); places decline ("в Германии", "через
Германию"); titles of books, films and paintings sit in quotes after a
noun that declines instead ("книгу \"Война и мир\"").
Its own random.Random(seed + 31), as gen_kb's.
"""
import json
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_kb  # noqa: E402
from ru_morph import cap, case, count, join, past, where  # noqa: E402
from textnorm import norm_ru  # noqa: E402

FACTS = os.path.join(HERE, "facts")


def load(*p):
    path = os.path.join(FACTS, *p)
    return json.load(open(path)) if os.path.exists(path) else {}


def forms(phrase):
    out = []
    for c in ("nomn", "gent", "datv", "accs", "ablt", "loct"):
        f = case(phrase, c)
        if f not in out:
            out.append(f)
    return out


def in_year(y):
    if y.endswith(" BC"):
        return f"в {y[:-3]} году до н. э."
    return f"в {y} году"


# relation -> (category, questions, answers). Fields: {s} subject, {v} value,
# {S}/{V} capitalised; verbs agree: {born} родился/родилась, {died}, {was} был/была,
# {known} известен/известна, {worked} работал/работала, {did} занимался/занималась
W = {
    "occupation": ("person", ["кем был {s}", "кем работал {s}", "кто такой {s}", "кем по профессии был {s}",
                              "чем по профессии занимался {s}", "{s} - это кто", "кем {was} {s}"],
                   ["{S} - {v}.", "{S} {was} {v_ablt}.", "{V}."]),
    "citizenship": ("person", ["из какой страны {s}", "откуда родом {s}", "гражданином какой страны {was} {s}",
                               "из какой страны {was} {s}", "какой страны {s}", "откуда {s}"],
                    ["{S} {was} из {v_gent}.", "{V}.", "{S} - из {v_gent}."]),
    "born": ("person", ["когда {born} {s}", "в каком году {born} {s}", "{s} {born} в каком году",
                        "в каком году на свет {appeared} {s}", "год рождения: {s}"],
             ["{S} {born} {v_year}.", "{V_year}."]),
    "died": ("person", ["когда {died} {s}", "в каком году {died} {s}", "{s} {died} в каком году",
                        "когда не стало: {s}", "год смерти: {s}"],
             ["{S} {died} {v_year}.", "{V_year}."]),
    "notable_work": ("person", ["чем {known} {s}", "чем знаменит {s}", "что создал {s}", "назови известную работу: {s}",
                                "самая известная работа: {s}"],
                     ["{S} {known} работой \"{v}\".", "\"{V}\".", "Самая известная работа - \"{v}\"."]),
    "field": ("person", ["в какой области {worked} {s}", "в какой сфере {worked} {s}", "{s} {worked} в какой области",
                         "какая область работы у: {s}", "в какой области {known} {s}"],
              ["{S} {did} {v_ablt}.", "{V}."]),
    "city_country": ("place", ["в какой стране находится {s}", "{s} находится в какой стране", "в какой стране город {s}",
                               "где находится город {s}", "город {s} в какой стране", "{s} - город какой страны"],
                     ["{S} - город {v_where}.", "{V}.", "{S} находится {v_where}."]),
    "river_country": ("place", ["через какие страны течёт {s}", "где течёт {s}", "в какой стране река {s}",
                                "где протекает река {s}", "по каким странам течёт {s}"],
                      ["{S} течёт через {v_accs}.", "{V}."]),
    "river_mouth": ("place", ["куда впадает {s}", "во что впадает река {s}", "где заканчивается река {s}",
                              "куда течёт {s}", "в какое море впадает {s}"],
                    ["{S} впадает в {v_accs}.", "В {v_accs}."]),
    "mountain_country": ("place", ["где находится {s}", "в какой стране находится гора {s}", "{s} - гора в какой стране",
                                   "где находится гора {s}", "в какой стране гора {s}"],
                         ["{S} - гора {v_where}.", "{V}."]),
    "mountain_height": ("place", ["какой высоты гора {s}", "какая высота горы {s}", "насколько высока гора {s}",
                                  "сколько метров в высоту гора {s}", "высота горы {s}"],
                        ["Высота горы {s} - около {v_m}.", "Около {v_m}."]),
    "lake_country": ("place", ["в какой стране находится озеро {s}", "где находится {s}", "{s} - озеро в какой стране",
                               "где озеро {s}"],
                     ["{S} - озеро {v_where}.", "{V}."]),
    "island_country": ("place", ["какой стране принадлежит {s}", "чей остров {s}", "в какой стране остров {s}",
                                 "остров {s} - часть какой страны"],
                       ["{S} - остров, который принадлежит {v_datv}.", "{V}."]),
    "architect": ("thing", ["кто архитектор: {s}", "кто спроектировал {s_accs}", "кто построил {s_accs}",
                            "какой архитектор создал {s_accs}", "по чьему проекту построен {s}"],
                  ["Архитектор - {v}.", "{V}.", "{S}: архитектор {v}."]),
    "landmark_city": ("thing", ["где находится {s}", "в каком городе находится {s}", "{s} находится в каком городе",
                                "в каком городе {s}", "где можно увидеть {s_accs}"],
                      ["{S} находится {v_where}.", "{V}."]),
    "opened": ("thing", ["в каком году открыли {s_accs}", "когда открыли {s_accs}", "когда построили {s_accs}",
                         "в каком году построили {s_accs}"],
               ["{S_accs} открыли {v_year}.", "{V_year}."]),
    "inventor": ("thing", ["кто изобрёл {s_accs}", "кто открыл {s_accs}", "кто придумал {s_accs}",
                           "кто создал {s_accs}", "чьё изобретение {s}"],
                 ["{V} {invented} {s_accs}.", "{V}."]),
    "invented_year": ("thing", ["когда изобрели {s_accs}", "в каком году изобрели {s_accs}", "когда открыли {s_accs}",
                                "в каком году придумали {s_accs}"],
                      ["{S_accs} изобрели {v_year}.", "{V_year}."]),
    "book_author": ("work", ["кто написал книгу \"{s}\"", "кто автор книги \"{s}\"", "чья книга \"{s}\"",
                             "кто написал \"{s}\"", "кто автор \"{s}\"", "\"{s}\" - кто автор"],
                    ["Книгу \"{s}\" {wrote} {v}.", "{V}.", "Автор книги \"{s}\" - {v}."]),
    "book_year": ("work", ["когда вышла книга \"{s}\"", "в каком году написана книга \"{s}\"", "когда написали \"{s}\"",
                           "в каком году вышла книга \"{s}\""],
                  ["Книга \"{s}\" вышла {v_year}.", "{V_year}."]),
    "film_director": ("work", ["кто снял фильм \"{s}\"", "кто режиссёр фильма \"{s}\"", "кто режиссёр \"{s}\"",
                               "чей фильм \"{s}\"", "кто поставил фильм \"{s}\""],
                      ["Фильм \"{s}\" {shot} {v}.", "{V}.", "Режиссёр фильма \"{s}\" - {v}."]),
    "film_year": ("work", ["когда вышел фильм \"{s}\"", "в каком году вышел фильм \"{s}\"", "когда сняли фильм \"{s}\"",
                           "в каком году сняли \"{s}\""],
                  ["Фильм \"{s}\" вышел {v_year}.", "{V_year}."]),
    "painter": ("work", ["кто написал картину \"{s}\"", "кто автор картины \"{s}\"", "чья картина \"{s}\"",
                         "какой художник написал \"{s}\"", "кто нарисовал \"{s}\""],
                ["Картину \"{s}\" {wrote} {v}.", "{V}."]),
    "language_country": ("thing", ["где говорят на {s_loct}", "в какой стране говорят на {s_loct}",
                                   "кто говорит на {s_loct}", "где распространён {s}", "{s} - язык какой страны"],
                         ["На {s_loct} говорят {v_where}.", "{V}."]),
    "sport_players": ("thing", ["сколько игроков в команде по {s_datv}", "сколько человек в команде по {s_datv}",
                                "сколько игроков на поле в {s_loct} у одной команды", "из скольких игроков состоит команда по {s_datv}"],
                      ["В команде по {s_datv} {v_players}.", "{v}."]),
    "moon_of": ("thing", ["вокруг какой планеты вращается {s}", "{s} - спутник какой планеты", "чей спутник {s}",
                          "вокруг чего вращается {s}", "спутником какой планеты является {s}"],
                ["{S} - спутник {v_gent}.", "{V}."]),
}
# a woman's occupation: Wikidata's Russian labels are the masculine forms
FEM = {"певец": "певица", "актёр": "актриса", "писатель": "писательница", "поэт": "поэтесса",
       "художник": "художница", "учитель": "учительница", "спортсмен": "спортсменка", "теннисист": "теннисистка",
       "пианист": "пианистка", "журналист": "журналистка", "танцор": "танцовщица", "гимнаст": "гимнастка",
       "фигурист": "фигуристка", "телеведущий": "телеведущая", "модельер": "модельер", "фотограф": "фотограф",
       "автор песен": "автор песен", "автор-исполнитель": "автор-исполнительница", "композитор": "композитор",
       "скульптор": "скульптор", "балерина": "балерина", "манекенщица": "манекенщица", "лётчик": "лётчица",
       "переводчик": "переводчица", "драматург": "драматург", "сценарист": "сценаристка", "продюсер": "продюсер",
       "киноактёр": "киноактриса", "телеактёр": "телеактриса", "актёр озвучивания": "актриса озвучивания",
       "театральный актёр": "театральная актриса", "спортсменка": "спортсменка", "пловец": "пловчиха",
       "бегун": "бегунья", "легкоатлет": "легкоатлетка", "философ": "философ", "монарх": "монарх",
       "активист": "активистка", "общественный деятель": "общественный деятель", "правозащитник": "правозащитница"}
PLACE_RELS = ("country", "citizenship")
# inventions: only the best known (later ids are obscure, or discoveries such as dwarf planets)
INVENT_QID = 20000


def clean(s):
    """a Russian label the board can print, or None"""
    if not s or re.match(r"^Q\d+$", s):
        return None
    s = norm_ru(s)
    if not s or not re.search(r"[А-Яа-яЁё]", s) or len(s) > 60:
        return None
    return s


def facts():
    """(rel, subject, kwargs, keys) from the English facts, renamed"""
    import gen_qa_ru
    # a country by today's name, as gen_kb.place does in English ("Kingdom of France": France)
    country_ru = {c["en"]: c["name"] for c in gen_qa_ru.countries_ru()}
    labels = load("ru", "labels.json")
    genders = load("ru", "genders.json")
    gen_kb.FOCUS = True
    wd = gen_kb.load_wikidata()
    known = gen_kb._countries()
    for rel in list(wd):
        if rel in gen_kb.FOCUS_DROP or rel not in W:
            del wd[rel]
            continue
        cut = gen_kb.FOCUS_QID.get(rel, gen_kb.FOCUS_QID["default"])
        if rel in ("inventor", "invented_year"):
            cut = INVENT_QID
        wd[rel] = [f for f in wd[rel] if int(f["qid"][1:]) < cut]
        if rel == "citizenship":
            wd[rel] = [dict(f, v=[v for v, q in zip(f["v"], f["vq"]) if gen_kb.place(v) in known],
                            vq=[q for v, q in zip(f["v"], f["vq"]) if gen_kb.place(v) in known]) for f in wd[rel]]
    dead = {f["qid"] for f in wd.get("died", [])}
    items = []
    for rel, fs in wd.items():
        n = {}
        for f in fs:
            s = clean(labels.get(f["qid"]))
            if s:
                n[s.lower()] = n.get(s.lower(), 0) + 1
        for f in fs:
            s = clean(labels.get(f["qid"]))
            if not s or n[s.lower()] > 1:           # two subjects, one name: neither is asked
                continue
            if f["vq"] and f["vq"][0]:
                pairs = list(zip(f["v"], f["vq"]))
                if rel == "occupation":             # the jobs the person's own article names first
                    first = gen_kb.wiki_first_sentence(f["s"])
                    pairs.sort(key=lambda p: 0 if p[0].lower() in first else 1)
                vs = []
                for en, q in pairs:
                    v = country_ru.get(gen_kb.place(en).replace("the ", "")) if rel.endswith(PLACE_RELS) else None
                    v = v or clean(labels.get(q))
                    if v and v not in vs:
                        vs.append(v.lower() if rel in ("occupation", "field") else v)
                vs = vs[:2] if rel in ("occupation", "field") else vs[:3]
                vq0 = pairs[0][1]
            else:
                vs, vq0 = f["v"][:1], None
            if not vs:
                continue
            g = genders.get(f["qid"], "male")
            fem = g == "female"
            if rel == "occupation" and fem:
                vs = [FEM.get(x, x) for x in vs]
            v = join(vs)
            kw = {"s": s, "S": cap(s), "v": v, "V": cap(v),
                  "was": "была" if fem else "был", "born": past("родился", g), "died": past("умер", g),
                  "known": "известна" if fem else "известен", "worked": past("работал", g),
                  "did": past("занимался", g), "appeared": past("появился", g)}
            if rel in ("born", "died", "opened", "book_year", "film_year", "invented_year"):
                kw["v_year"] = in_year(vs[0])
                kw["V_year"] = cap(kw["v_year"])
                keys = [vs[0].replace(" BC", "")]
            elif rel == "mountain_height":
                m = int(re.sub(r"[^\d]", "", vs[0]) or 0)
                if not m:
                    continue
                kw["v_m"] = count(m, "метр")
                keys = [str(m)]
            elif rel == "sport_players":
                kw["v_players"] = count(int(vs[0]), "игрок")
                keys = [vs[0]]
            else:
                keys = forms(vs[0])
            kw["v_gent"] = join(case(x, "gent") for x in vs)
            kw["v_accs"] = join(case(x, "accs") for x in vs)
            kw["v_datv"] = join(case(x, "datv") for x in vs)
            kw["v_ablt"] = join(case(x, "ablt") for x in vs)
            kw["v_where"] = join(where(x) for x in vs)
            kw["V_where"] = cap(kw["v_where"])
            kw["s_accs"], kw["s_loct"], kw["s_datv"] = case(s, "accs"), case(s, "loct"), case(s, "datv")
            kw["S_accs"] = cap(kw["s_accs"])
            if rel in ("book_author", "painter", "film_director", "inventor", "architect"):
                vg = genders.get(vq0, "male") if vq0 else "male"
                kw["wrote"], kw["shot"], kw["invented"] = past("написал", vg), past("снял", vg), past("изобрёл", vg)
            items.append((rel, s, kw, keys, f["qid"] in dead))
    return items


def ask(t, kw):
    return t.format(**kw)


# round 3: how people ask about a work: "кто написал войну и мир" (no quotes, the accusative)
BARE = {"book_author": ["кто написал {s_accs}", "кто автор {s_gent}"], "painter": ["кто нарисовал {s_accs}",
        "кто написал картину {s}"], "film_director": ["кто снял {s_accs}", "кто режиссёр фильма {s}"]}


def kb_qa(seed, reps, eval_wording=3000, eval_taught=2000, eval_combo=1500, surnames=0, release=False):
    rng = random.Random(seed + 31)
    items = facts()
    split = {}
    for rel in sorted({it[0] for it in items}):
        qs = W[rel][1][:]
        rng.shuffle(qs)
        k = max(1, round(len(qs) * 0.2))
        split[rel] = (qs[k:], qs[:k])
    train, evals, taught, held = [], [], [], []
    for rel, s, kw, keys, is_dead in items:
        tr, ev = split[rel]
        ans = W[rel][2]
        if rel == "occupation" and not is_dead:
            ans = [a for a in ans if "{was}" not in a]      # the living: "X - физик"
        if rng.random() < 0.05:
            held.append((rel, s, kw, keys))
            continue
        for _ in range(gen_kb.reps_of(rel, reps)):
            train.append(("kb_" + W[rel][0], s, ask(rng.choice(tr), kw), rng.choice(ans).format(**kw)))
        taught.append((rel, s, kw, keys, tr, ev))
    rng.shuffle(taught)
    for rel, s, kw, keys, tr, ev in taught[:eval_wording]:
        evals.append({"cat": "kb_" + W[rel][0], "rel": rel, "kind": "wording", "q": ask(rng.choice(ev), kw), "keys": keys})
    for rel, s, kw, keys, tr, ev in taught[eval_wording:eval_wording + eval_taught]:
        evals.append({"cat": "kb_" + W[rel][0], "rel": rel, "kind": "taught", "q": ask(rng.choice(tr), kw), "keys": keys})
    rng.shuffle(held)
    for rel, s, kw, keys in held[:eval_combo]:
        evals.append({"cat": "kb_" + W[rel][0], "rel": rel, "kind": "combo", "q": ask(rng.choice(split[rel][0]), kw),
                      "keys": keys})
    for e in evals:
        e["q"] = e["q"].lower()
    if release:                         # the held-out facts and wordings taught too (eval_kb.jsonl unchanged)
        rrng = random.Random(seed + 34)
        for rel, s, kw, keys in held:
            for _ in range(gen_kb.reps_of(rel, reps)):
                train.append(("kb_" + W[rel][0], s, ask(rrng.choice(W[rel][1]), kw), rrng.choice(W[rel][2]).format(**kw)))
        for rel, s, kw, keys, tr, ev in taught:
            for _ in range(max(1, reps // 5)):
                train.append(("kb_" + W[rel][0], s, ask(rrng.choice(ev), kw), rrng.choice(W[rel][2]).format(**kw)))
    if surnames:                        # after the eval draw, on their own rng: eval_kb.jsonl does not move
        srng = random.Random(seed + 33)
        people = {}
        for rel, s, kw, keys, tr, ev in taught:
            w = s.split()
            if W[rel][0] == "person" and len(w) >= 2 and all(t[:1].isupper() for t in w):
                people.setdefault(w[-1], set()).add(s)
        for rel, s, kw, keys, tr, ev in taught:
            if rel in BARE:
                kw2 = dict(kw, s_gent=case(kw["s"], "gent"))
                for _ in range(max(2, reps // 3)):
                    train.append(("kb_" + W[rel][0], s, srng.choice(BARE[rel]).format(**kw2),
                                  srng.choice(W[rel][2]).format(**kw)))
            w = s.split()
            if W[rel][0] == "person" and len(people.get(w[-1], ())) == 1 and rel in ("occupation", "born", "died"):
                kw2 = dict(kw, s=w[-1])
                ans = [a for a in W[rel][2] if not (rel == "occupation" and "{was}" in a)]
                for _ in range(surnames):
                    train.append(("kb_person", s, srng.choice(tr).format(**kw2), srng.choice(ans).format(**kw)))
    return train, evals


if __name__ == "__main__":
    from collections import Counter
    items = facts()
    c = Counter(it[0] for it in items)
    print(sum(c.values()), "facts")
    for rel, n in sorted(c.items()):
        print(f"  {rel:18s} {n}")
    tr, ev = kb_qa(1, 1)
    rng = random.Random(0)
    for t in rng.sample(tr, min(40, len(tr))):
        print(t[2], "->", t[3])
