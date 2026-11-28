"""Knowledge Q/A from Wikidata, ConceptNet and WordNet (v3 SFT).

  kb_qa(seed, reps) -> (train turns [(cat, subject, user, bot)], eval items)

Facts come from data/fetch_wikidata.py (data/facts/wikidata/*.json) and
data/build_commonsense.py (data/facts/conceptnet.json, wordnet.json). Each
relation has several question wordings and answer forms; the split follows
gen_qa.py's: ~20% of every relation's wordings are asked only in eval, and
~5% of the facts are never asked in training (combo: the model can only
know them from pretraining, if at all). Its own random.Random(seed + 31):
nothing here moves gen_qa's eval.jsonl or eval_wiki.jsonl.
"""
import json
import os
import random
import re

HERE = os.path.dirname(os.path.abspath(__file__))
FACTS = os.path.join(HERE, "facts")

# long official names Wikidata uses -> what people say
SHORT = {
    "United States of America": "the United States", "United States": "the United States",
    "People's Republic of China": "China", "Kingdom of the Netherlands": "the Netherlands",
    "United Kingdom of Great Britain and Ireland": "the United Kingdom", "United Kingdom": "the United Kingdom",
    "Kingdom of Great Britain": "Great Britain", "Kingdom of England": "England", "Russian Empire": "Russia",
    "Soviet Union": "the Soviet Union", "Republic of Ireland": "Ireland", "Kingdom of Italy": "Italy",
    "Kingdom of France": "France", "Kingdom of Prussia": "Prussia", "Czech Republic": "the Czech Republic",
    "Philippines": "the Philippines", "Netherlands": "the Netherlands", "German Empire": "Germany",
    "Weimar Republic": "Germany", "West Germany": "West Germany", "Kingdom of Spain": "Spain",
}


# occupations as people say them; the film/TV/stage kinds fold into one
JOB = {"association football player": "footballer", "association football coach": "football coach",
       "association football manager": "football manager", "american football player": "American football player",
       "film actor": "actor", "television actor": "actor", "stage actor": "actor", "voice actor": "actor",
       "film director": "film director", "television presenter": "TV presenter", "businessperson": "businessperson",
       "basketball player": "basketball player", "ice hockey player": "ice hockey player",
       "singer-songwriter": "singer and songwriter", "military personnel": "soldier", "military officer": "army officer"}


_defs = None


def wiki_first_sentence(title):
    """data/gen_wiki.py's definition of an article, lowercased ('' if none)"""
    global _defs
    if _defs is None:
        p = os.path.join(HERE, "wiki", "definitions.jsonl")
        _defs = {}
        if os.path.exists(p):
            for line in open(p):
                d = json.loads(line)
                _defs[d["title"].lower()] = d["a"].lower()
    return _defs.get(title.lower(), "")


def jobs(vs, title=""):
    """two occupations: first those the person's own article names
    ("Albert Einstein was a German-born theoretical physicist"), so the
    answer is what they are known as, not the 12th entry ("pedagogue")"""
    d = wiki_first_sentence(title)
    vs = sorted(vs, key=lambda v: 0 if v.lower() in d else 1)
    out = []
    for v in vs:
        v = JOB.get(v.lower(), v if v[:1].isupper() and v.lower() != v else v.lower())
        if v not in out:
            out.append(v)
    return out[:2]


def place(v):
    return SHORT.get(v, v)


def join(xs):
    xs = list(xs)
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def cap(s):
    return s[:1].upper() + s[1:]


def an(w):
    return ("an " if w[:1].lower() in "aeiou" else "a ") + w


# relation -> (category, questions, answers). {s} subject, {v} value(s), {S} capitalised,
# {be} "is"/"was", {an_v} the value with an article
W = {
    "occupation": ("person", ["what was {s}'s job", "what did {s} do for a living", "what is {s}'s occupation",
                              "what job did {s} have", "what kind of work did {s} do", "{s} was famous as what",
                              "what profession did {s} have"],
                   ["{S} {be} {an_v}.", "{S} worked as {an_v}.", "{Cv}."]),
    "citizenship": ("person", ["what country was {s} from", "where was {s} from", "what nationality was {s}",
                               "which country did {s} come from", "{s} was a citizen of which country",
                               "where did {s} come from"],
                    ["{S} was from {v}.", "{Cv}.", "{S} came from {v}."]),
    "born": ("person", ["when was {s} born", "what year was {s} born", "in what year was {s} born",
                        "{s} was born when", "what is {s}'s year of birth", "when is {s}'s birth year"],
             ["{S} was born in {v}.", "In {v}."]),
    "died": ("person", ["when did {s} die", "what year did {s} die", "in what year did {s} die",
                        "when was {s}'s death", "{s} died in what year"],
             ["{S} died in {v}.", "In {v}."]),
    "notable_work": ("person", ["what is {s} known for", "what is {s} famous for", "what did {s} make",
                                "name a famous work of {s}", "what is {s}'s best known work"],
                     ["{S} is known for {v}.", "{Cv}."]),
    "field": ("person", ["what field did {s} work in", "what did {s} study", "what area did {s} work in",
                         "{s} worked in which field", "what subject did {s} work on"],
              ["{S} worked in {v}.", "{Cv}."]),
    "city_country": ("place", ["what country is {s} in", "which country is {s} in", "{s} is in which country",
                               "in which country is the city of {s}", "where is the city of {s}",
                               "what country is the city {s} in"],
                     ["{S} is a city in {v}.", "{Cv}.", "{S} is in {v}."]),
    "city_region": ("place", ["what region is {s} in", "{s} is in which state", "which province is {s} in",
                              "what part of the country is {s} in", "in which region is {s}"],
                    ["{S} is in {v}.", "{Cv}."]),
    "capital_of": ("place", ["what is {s} the capital of", "{s} is the capital of what", "{s} is the capital of which place",
                             "which place has {s} as its capital", "{s} is the main city of what"],
                   ["{S} is the capital of {v}.", "{Cv}."]),
    "river_country": ("place", ["which country does the {s} flow through", "where is the {s}", "in which country is the {s}",
                                "what countries does the {s} go through", "where does the {s} flow"],
                      ["The {s} flows through {v}.", "{Cv}."]),
    "river_mouth": ("place", ["where does the {s} flow into", "where does the {s} end", "what does the {s} flow into",
                              "the {s} ends in what", "into what does the {s} flow"],
                    ["The {s} flows into {v}.", "{Cv}."]),
    "river_length": ("place", ["how long is the {s}", "what is the length of the {s}", "how many kilometres long is the {s}",
                               "the {s} is how long"],
                     ["The {s} is about {v} long.", "About {v}."]),
    "mountain_country": ("place", ["where is {s}", "which country is {s} in", "in which country is the mountain {s}",
                                   "{s} is a mountain in which country", "where is the mountain {s}"],
                         ["{S} is a mountain in {v}.", "{Cv}."]),
    "mountain_height": ("place", ["how high is {s}", "how tall is {s}", "what is the height of {s}",
                                  "how many metres high is {s}", "{s} is how high"],
                        ["{S} is about {v} high.", "About {v}."]),
    "lake_country": ("place", ["which country is {s} in", "where is {s}", "{s} is a lake in which country",
                               "in what country is {s}"],
                     ["{S} is a lake in {v}.", "{Cv}."]),
    "island_country": ("place", ["which country is {s} part of", "where is {s}", "{s} is an island of which country",
                                 "which country does {s} belong to"],
                       ["{S} is an island of {v}.", "{Cv}."]),
    "architect": ("thing", ["who designed {s}", "who was the architect of {s}", "who built {s}",
                            "which architect made {s}", "who drew the plans for {s}"],
                  ["{S} was designed by {v}.", "{Cv}."]),
    "landmark_city": ("thing", ["where is {s}", "in which city is {s}", "{s} is in which city",
                                "what city is {s} in", "where can you find {s}"],
                      ["{S} is in {v}.", "{Cv}."]),
    "opened": ("thing", ["when did {s} open", "when was {s} opened", "what year did {s} open", "{s} opened in what year"],
               ["{S} opened in {v}.", "In {v}."]),
    "inventor": ("thing", ["who invented {s}", "who discovered {s}", "who first found {s}", "who came up with {s}",
                           "{s} was invented by whom"],
                 ["{S} was discovered or invented by {v}.", "{Cv}."]),
    "invented_year": ("thing", ["when was {s} invented", "when was {s} discovered", "what year was {s} first made",
                                "in what year was {s} found"],
                      ["{S} was first found or made in {v}.", "In {v}."]),
    "book_author": ("work", ["who wrote {s}", "who is the author of {s}", "who wrote the book {s}",
                             "{s} was written by whom", "the author of {s} is who"],
                    ["{S} was written by {v}.", "{Cv}."]),
    "book_year": ("work", ["when was {s} written", "when was {s} published", "what year did {s} come out",
                           "when did the book {s} come out"],
                  ["{S} came out in {v}.", "In {v}."]),
    "film_director": ("work", ["who directed {s}", "who made the film {s}", "who is the director of {s}",
                               "{s} was directed by whom", "who directed the movie {s}"],
                      ["{S} was directed by {v}.", "{Cv}."]),
    "film_year": ("work", ["when did {s} come out", "when was the film {s} made", "what year is the movie {s} from",
                           "when was {s} released"],
                  ["{S} came out in {v}.", "In {v}."]),
    "painter": ("work", ["who painted {s}", "who made the painting {s}", "{s} was painted by whom",
                         "which artist painted {s}", "who is the artist of {s}"],
                ["{S} was painted by {v}.", "{Cv}."]),
    "composer": ("work", ["who wrote the music for {s}", "who composed {s}", "who made the music of {s}",
                          "{s} was composed by whom"],
                 ["The music of {S} was written by {v}.", "{Cv}."]),
    "band_genre": ("work", ["what kind of music does {s} play", "what genre is {s}", "what type of music is {s}",
                            "{s} plays what music", "what style of music does {s} make"],
                   ["{S} plays {v}.", "{Cv}."]),
    "language_country": ("thing", ["where is {s} spoken", "which country speaks {s}", "in what country do people speak {s}",
                                   "who speaks {s}", "{s} is spoken where"],
                         ["{S} is spoken in {v}.", "{Cv}."]),
    "sport_players": ("thing", ["how many players are on a {s} team", "how many people play {s} on one side",
                                "how many players does a {s} team have", "a {s} team has how many players"],
                      ["A {s} team has {v} players.", "{v}."]),
    "moon_of": ("thing", ["what planet does {s} go around", "{s} is a moon of which planet", "what does {s} orbit",
                          "which planet is {s} a moon of", "where is the moon {s}"],
                ["{S} is a moon of {v}.", "{Cv}."]),
    "part_of_body": ("thing", ["what is the {s} part of", "the {s} is part of what", "where in the body is the {s}",
                               "what body part is the {s} in"],
                     ["The {s} is part of the {v}.", "The {v}."]),
}

# ConceptNet: {s} the subject with its article if it takes one ({as}), the
# answer the contributor's own sentence where there is one
CN = {
    "UsedFor": ["what is {as} used for", "what do you use {as} for", "what can you do with {as}",
                "why do people use {as}", "{as} is used for what", "what is the use of {as}"],
    "CapableOf": ["what can {as} do", "what is {as} able to do", "name something {as} can do", "what does {as} do"],
    "AtLocation": ["where do you find {as}", "where would you see {as}", "where is {as} usually",
                   "where can you find {as}", "where might you see {as}", "where does {as} go"],
    "IsA": ["what kind of thing is {as}", "{as} is a type of what", "what is {as} a kind of", "what sort of thing is {as}"],
    "HasProperty": ["what is {as} like", "describe {as}", "tell me something about {as}", "what are {pl} like"],
    "HasA": ["what does {as} have", "what is on {as}", "what parts does {as} have", "{as} has what"],
    "MadeOf": ["what is {as} made of", "what is {as} made from", "{as} is made of what", "what makes {as}"],
    "Desires": ["what does {as} want", "what does {as} like", "what would {as} like", "{as} wants what"],
}
WN = {
    "synonym": ["what is another word for {s}", "synonym for {s}", "what word means the same as {s}",
                "another word for {s}", "give me a word like {s}"],
    "antonym": ["what is the opposite of {s}", "opposite of {s}", "what word means the opposite of {s}",
                "{s} opposite", "what is the antonym of {s}"],
}


# county seats and the like: thousands of them, worth little to a child
LOCAL = re.compile(r"\b(County|Borough|Parish|District|Municipality|Census Area|Township|Raion|Rayon)\b")
# how often a relation is asked, against kb_reps: everyday knowledge more
# (few facts, widely useful), long lists of film data less
REPS = {"composer": 0.5, "film_year": 0.5, "band_genre": 0.5, "city_region": 0.5, "capital_of": 0.75}


def reps_of(rel, base):
    if rel.startswith("cn_"):
        return base * 2
    if rel.startswith("wn_"):
        return base * 3
    return max(1, round(base * REPS.get(rel, 1.0)))


def load_wikidata():
    d = os.path.join(FACTS, "wikidata")
    out = {}
    if not os.path.isdir(d):
        return out
    for fn in sorted(os.listdir(d)):
        if fn.endswith(".json") and fn[:-5] in W:
            out[fn[:-5]] = json.load(open(os.path.join(d, fn)))
    return out


# --kb-focus (v4): v3 taught 137 K facts ~25 times each, too thin for 33 M
# parameters: the long tail (minor footballers, film scores) crowded out the
# well-known ("Isaac Newton was an American movie director"). Focus keeps
# well-known subjects only (an early Wikidata id, below FOCUS_QID), drops
# relations whose data proved wrong (capital_of: "New York City is the
# capital of the United States"; river_length: metres read as km) or junk,
# and citizenship that is not one of today's countries.
FOCUS = False
FOCUS_QID = {"default": 30000, "book_author": 100000, "book_year": 100000, "film_director": 100000,
             "film_year": 100000, "painter": 1000000, "architect": 100000, "landmark_city": 100000,
             "opened": 100000, "inventor": 100000, "invented_year": 100000, "island_country": 100000,
             "lake_country": 100000, "mountain_country": 100000, "mountain_height": 100000,
             "river_country": 100000, "river_mouth": 100000, "moon_of": 100000, "language_country": 100000}
FOCUS_DROP = {"capital_of", "city_region", "composer", "band_genre", "river_length", "part_of_body"}


def _countries():
    p = os.path.join(FACTS, "countries.json")
    return {c["name"] for c in json.load(open(p))} if os.path.exists(p) else set()


def facts_wikidata():
    """(rel, subject, question kwargs, answer kwargs, keys)"""
    wd = load_wikidata()
    if FOCUS:
        known = _countries()
        for rel in list(wd):
            if rel in FOCUS_DROP:
                del wd[rel]
                continue
            cut = FOCUS_QID.get(rel, FOCUS_QID["default"])
            wd[rel] = [f for f in wd[rel] if int(f["qid"][1:]) < cut]
            if rel == "citizenship":
                wd[rel] = [dict(f, v=[v for v in f["v"] if place(v) in known]) for f in wd[rel]]
    dead = {f["qid"] for f in wd.get("died", [])}
    items = []
    for rel, fs in wd.items():
        # a label with two subjects ("Paris": the city, and Paris, Ontario) would
        # teach two answers to one question: neither is asked
        n = {}
        for f in fs:
            n[f["s"].lower()] = n.get(f["s"].lower(), 0) + 1
        for f in fs:
            if n[f["s"].lower()] > 1:
                continue
            s = f["s"]
            vs = [place(v) if rel.endswith(("country", "citizenship", "_of", "city", "region")) else v for v in f["v"]]
            if rel in ("born", "died", "opened", "book_year", "film_year", "invented_year", "river_length",
                       "mountain_height", "sport_players"):
                vs = vs[:1]
            if rel == "occupation":
                vs = jobs(vs, s)
            elif rel == "field":
                vs = [v.lower() if v.lower() == v or not v[:1].isupper() else v for v in vs][:2]
            if rel == "river_country" and not re.search(r"\b(river|creek)\b", s, re.I):
                pass
            if rel in ("part_of_body",):
                s, vs = s.lower(), [v.lower() for v in vs]
            if rel in ("capital_of", "city_region"):
                vs = [v for v in vs if not LOCAL.search(v)]
            if rel == "band_genre":
                vs = vs[:2]
            if not vs:
                continue
            v = join(vs)
            kw = {"s": s, "S": cap(s), "v": v, "Cv": cap(v), "be": "was" if f["qid"] in dead else "is",
                  "an_v": join(an(x) for x in vs) if rel == "occupation" else v}
            keys = [vs[0]] if rel != "occupation" else vs[:1]
            items.append((rel, s, kw, keys))
    return items


# nothing unkind or grim for a children's terminal ("people can be stupid")
UNKIND = {"stupid", "dumb", "ugly", "fat", "kill", "killed", "die", "dead", "evil", "hate", "hurt", "bad",
          "weapon", "gun", "guns", "war", "steal", "lie", "lies", "fight", "crazy", "boring", "smell", "stink"}


def facts_conceptnet():
    p = os.path.join(FACTS, "conceptnet.json")
    if not os.path.exists(p):
        return []
    items = []
    for rel, fs in json.load(open(p)).items():
        if rel not in CN:
            continue
        for f in fs:
            s, v, text = f["s"], f["v"], f.get("text", "")
            low = text.lower()
            if UNKIND & set(re.findall(r"[a-z]+", low + " " + v + " " + s)):
                continue
            if re.search(rf"\ban? {re.escape(s)}\b", low):
                as_ = an(s)                                 # "a hammer"
            else:
                as_ = s                                     # "water", "cats"
            pl = s if s.endswith("s") else s + "s"
            if text and s in low and v in low and not text.startswith("*"):
                ans = cap(text.rstrip(".")) + "."
            else:
                ans = {"UsedFor": f"{cap(as_)} is used for {v}.", "CapableOf": f"{cap(as_)} can {v}.",
                       "AtLocation": f"You find {as_} in {an(v) if ' ' not in v else v}.",
                       "IsA": f"{cap(as_)} is {an(v)}.", "HasProperty": f"{cap(as_)} is {v}.",
                       "HasA": f"{cap(as_)} has {v}.",
                       "MadeOf": f"{cap(as_)} is made of {v}.", "Desires": f"{cap(as_)} wants {v}."}[rel]
            plural = as_ == s and s.endswith("s") and not s.endswith("ss")
            items.append(("cn_" + rel, s, {"as": as_, "pl": pl, "ans": ans, "plural": plural}, [v.split()[-1]]))
    return items


def facts_wordnet():
    p = os.path.join(FACTS, "wordnet.json")
    if not os.path.exists(p):
        return []
    items = []
    for rel, fs in json.load(open(p)).items():
        for f in fs:
            v = f["v"][0]
            ans = f"Another word for {f['s']} is {v}." if rel == "synonym" else f"The opposite of {f['s']} is {v}."
            items.append(("wn_" + rel, f["s"], {"s": f["s"], "ans": ans}, f["v"]))
    return items


def ask(t, kw):
    """a question; for a plural subject the verb agrees ("what do ducks have")"""
    if kw.get("plural"):
        t = (t.replace("does {as}", "do {as}").replace("is {as}", "are {as}").replace("{as} has", "{as} have")
             .replace("{as} is", "{as} are").replace("{as} wants", "{as} want"))
    return t.format(**kw)


def templates(rel):
    if rel in W:
        return W[rel][1], W[rel][2]
    if rel.startswith("cn_"):
        return CN[rel[3:]], ["{ans}"]
    return WN[rel[3:]], ["{ans}"]


def kb_qa(seed, reps, eval_wording=3000, eval_taught=2000, eval_combo=1500):
    rng = random.Random(seed + 31)
    items = facts_wikidata() + facts_conceptnet() + facts_wordnet()
    split = {}
    for rel in sorted({it[0] for it in items}):
        qs = templates(rel)[0][:]
        rng.shuffle(qs)
        k = max(1, round(len(qs) * 0.2))
        split[rel] = (qs[k:], qs[:k])
    train, evals, taught, held = [], [], [], []
    for rel, s, kw, keys in items:
        tr, ev = split[rel]
        ans = templates(rel)[1]
        if rng.random() < 0.05:
            held.append((rel, s, kw, keys))
            continue
        for _ in range(reps_of(rel, reps)):
            train.append((cat_of(rel), s, ask(rng.choice(tr), kw), rng.choice(ans).format(**kw)))
        taught.append((rel, s, kw, keys, tr, ev))
    rng.shuffle(taught)
    for rel, s, kw, keys, tr, ev in taught[:eval_wording]:
        evals.append({"cat": cat_of(rel), "rel": rel, "kind": "wording", "q": ask(rng.choice(ev), kw), "keys": keys})
    for rel, s, kw, keys, tr, ev in taught[eval_wording:eval_wording + eval_taught]:
        evals.append({"cat": cat_of(rel), "rel": rel, "kind": "taught", "q": ask(rng.choice(tr), kw), "keys": keys})
    rng.shuffle(held)
    for rel, s, kw, keys in held[:eval_combo]:
        evals.append({"cat": cat_of(rel), "rel": rel, "kind": "combo",
                      "q": ask(rng.choice(split[rel][0]), kw), "keys": keys})
    for e in evals:
        e["q"] = e["q"].lower()
    return train, evals


def cat_of(rel):
    if rel in W:
        return "kb_" + W[rel][0]
    return "kb_" + rel[:2]                                  # kb_cn, kb_wn


def stats():
    from collections import Counter
    items = facts_wikidata() + facts_conceptnet() + facts_wordnet()
    return Counter(it[0] for it in items)


if __name__ == "__main__":
    c = stats()
    print(sum(c.values()), "facts")
    for rel, n in sorted(c.items()):
        print(f"  {rel:18s} {n}")
    tr, ev = kb_qa(1, 1)
    rng = random.Random(0)
    for t in rng.sample(tr, min(25, len(tr))):
        print(t[2], "->", t[3])
