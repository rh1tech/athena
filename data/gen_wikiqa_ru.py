"""Definition questions from Russian Wikipedia (data/gen_wiki_ru.py), ATHENA-RU.

wiki_qa(path, seed, n_train) -> (train turns [(cat, user, bot)], eval items)

"что такое вулкан" -> the article's first sentence ("Вулкан - ..."). The
articles are the well-known subjects the English model was asked about:
data/wiki/definitions_top.jsonl (Simple English Wikipedia's top 8,000),
joined through the Simple title; its kind (person / place / thing / other)
picks the wordings. The split is gen_wikiqa.py's: ~20% of the wordings
eval only, ~5% of the articles never asked in training (combo). Eval keys:
the first words after the dash ("английский физик").
Its own random.Random(seed + 21).
"""
import json
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from ru_morph import M, about, case  # noqa: E402

Q = {
    "thing": ["что такое {x}", "что значит {x}", "расскажи про {xa}", "что ты знаешь {xo}", "объясни, что такое {x}",
              "дай определение: {x}", "что означает {x}", "{x} - это что", "ты знаешь, что такое {x}",
              "что это такое - {x}", "расскажи мне про {xa}", "что за штука {x}"],
    "person": ["кто {such} {x}", "кто {was} {x}", "{x} - кто это", "кто это - {x}", "чем {known} {x}",
               "ты знаешь, кто {such} {x}", "расскажи, кто {such} {x}", "кто {such} {x}?", "что известно: {x}",
               "кем {was} {x}"],
    "place": ["где находится {x}", "что такое {x}", "расскажи про {xa}", "что за место {x}", "что ты знаешь {xo}",
              "{x} - это где", "где это - {x}", "что такое {x} и где это", "расскажи мне {xo}"],
    "other": ["что такое {x}", "расскажи про {xa}", "что ты знаешь {xo}", "{x} - это что", "объясни, что такое {x}",
              "что значит {x}"],
}
STOP = {"в", "на", "с", "и", "или", "по", "из", "для", "от", "до", "к", "у", "о", "об", "при", "который",
        "которая", "которое", "которые", "что", "где", "когда", "а", "но"}


def key_phrase(a):
    """the defining words: the first two after " - " ("английский физик")"""
    if " - " not in a:
        return None
    words = []
    for w in a.split(" - ", 1)[1].split():
        core = w.strip(".,;:\"'()").lower()
        if not core or core in STOP:
            break
        words.append(core)
        if w[-1:] in ",.;:" or len(words) >= 2:
            break
    p = " ".join(words)
    return p if len(p) >= 5 else None


def display(title, kind):
    """'Ньютон, Исаак' -> 'Исаак Ньютон' for a person"""
    if kind == "person" and ", " in title:
        sur, rest = title.split(", ", 1)
        return f"{rest} {sur}"
    return title


def is_female(name, a, genders, qid):
    if qid in genders:
        return genders[qid] == "female"
    for p in M.parse(name.split()[0]):
        if "Name" in p.tag:
            return p.tag.gender == "femn"
    return bool(re.search(r" - [а-я ]*(актриса|певица|писательница|поэтесса|художница|королева|императрица|княгиня)", a))


def load_defs(path):
    top = {}
    p = os.path.join(HERE, "wiki", "definitions_top.jsonl")
    if os.path.exists(p):
        for line in open(p):
            d = json.loads(line)
            top[d["title"]] = d["kind"]
    genders = {}
    gp = os.path.join(HERE, "facts", "ru", "genders.json")
    if os.path.exists(gp):
        genders = json.load(open(gp))
    out = []
    for line in open(path):
        d = json.loads(line)
        kind = top.get(d["simple"])
        if not kind:
            continue
        x = display(d["title"], kind)
        a = d["a"]
        fem = kind == "person" and is_female(x, a, genders, d["qid"])
        out.append({"x": x, "kind": kind, "a": a, "fem": fem})
    return out


def ask(d, t):
    x = d["x"].lower() if d["kind"] != "person" else d["x"]
    kw = {"x": x, "xa": case(x, "accs") if d["kind"] != "person" else x, "xo": about(x) if d["kind"] != "person" else "о " + x,
          "such": "такая" if d["fem"] else "такой", "was": "была" if d["fem"] else "был",
          "known": "известна" if d["fem"] else "известен"}
    return t.format(**kw)


def surname_of(x):
    """the surname of "Исаак Ньютон" ("Ньютон"); None for a one-word name or a title"""
    w = x.split()
    return w[-1] if len(w) >= 2 and all(t[:1].isupper() for t in w) and not w[-1][-1].isdigit() else None


def wiki_qa(path, seed, n_train, eval_wording=3000, eval_taught=2000, eval_combo=2000, surnames=0, release=False):
    if not path or not os.path.exists(path):
        return [], []
    rng = random.Random(seed + 21)
    defs = load_defs(path)
    split = {}
    for k, qs in Q.items():
        qs = qs[:]
        rng.shuffle(qs)
        n = max(1, round(len(qs) * 0.2))
        split[k] = (qs[n:], qs[:n])
    # "что ты знаешь о Исаак Ньютон" doesn't decline the name: people are asked without {xo}/{xa}
    split["person"] = tuple([t for t in ts if "{xo}" not in t and "{xa}" not in t] for ts in split["person"])
    train_defs, combo = [], []
    for d in defs:
        (combo if rng.random() < 0.05 else train_defs).append(d)
    train, asked = [], {}
    for _ in range(n_train if train_defs else 0):
        i = rng.randrange(len(train_defs))
        d = train_defs[i]
        q = ask(d, rng.choice(split[d["kind"]][0]))
        train.append(("wiki_" + d["kind"], q, d["a"]))
        asked.setdefault(i, q)
    evals = []
    keyed = sorted(i for i in asked if key_phrase(train_defs[i]["a"]))
    for i in rng.sample(keyed, min(eval_wording, len(keyed))):
        d = train_defs[i]
        evals.append({"cat": "wiki_" + d["kind"], "kind": "wording", "q": ask(d, rng.choice(split[d["kind"]][1])).lower(),
                      "keys": [key_phrase(d["a"])]})
    for i in rng.sample(keyed, min(eval_taught, len(keyed))):
        d = train_defs[i]
        evals.append({"cat": "wiki_" + d["kind"], "kind": "taught", "q": asked[i].lower(), "keys": [key_phrase(d["a"])]})
    ck = [d for d in combo if key_phrase(d["a"])]
    for d in rng.sample(ck, min(eval_combo, len(ck))):
        evals.append({"cat": "wiki_" + d["kind"], "kind": "combo", "q": ask(d, rng.choice(split[d["kind"]][0])).lower(),
                      "keys": [key_phrase(d["a"])]})
    if release:                         # the never-asked articles and the eval wordings taught too
        rrng = random.Random(seed + 24)
        for d in combo:
            for _ in range(4):
                train.append(("wiki_" + d["kind"], ask(d, rrng.choice(split[d["kind"]][0] + split[d["kind"]][1])), d["a"]))
        for d in train_defs:
            if split[d["kind"]][1]:
                train.append(("wiki_" + d["kind"], ask(d, rrng.choice(split[d["kind"]][1])), d["a"]))
    # round 3: "кто такой ньютон" - the famous by surname alone, where only one has it
    if surnames:
        srng = random.Random(seed + 23)
        people = [d for d in train_defs if d["kind"] == "person" and surname_of(d["x"])]
        n = {}
        for d in people:
            n[surname_of(d["x"]).lower()] = n.get(surname_of(d["x"]).lower(), 0) + 1
        for d in people:
            sur = surname_of(d["x"])
            if n[sur.lower()] == 1:
                for _ in range(surnames):
                    train.append(("wiki_person", ask(dict(d, x=sur), srng.choice(split["person"][0])), d["a"]))
    return train, evals
