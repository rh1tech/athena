"""Question templates for the structured curated tables (data/facts/curated).

table_facts() returns (rels, items) in gen_qa's shape:
  rels   [Rel]                                   templates, split train/eval by gen_qa
  items  (cat, entity, rel, qfn, answers, keys)  one per fact
plus chat_items() for jokes and small talk, which are taught verbatim.
"""
import json
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
CUR = os.path.join(HERE, "facts", "curated")


def _load(name):
    p = os.path.join(CUR, name)
    return json.load(open(p)) if os.path.exists(p) else None


def _cap(s):
    return s[:1].upper() + s[1:]


def _an(w):
    return ("an " if w[:1].lower() in "aeiou" else "a ") + w


def _list(xs):
    xs = list(xs)
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


# name -> (questions, answers). {x} subject, {a} answer, {X}/{A} capitalised.
T = {
    # US states
    "state_capital": (["what is the capital of {x}", "capital of {x}", "what's the capital of {x}", "which city is the capital of {x}",
                       "what is the state capital of {x}", "{x} capital", "name the capital of {x}", "tell me the capital of {x}"],
                      ["The capital of {x} is {a}.", "{a}.", "{a} is the capital of {x}."]),
    "state_largest": (["what is the largest city in {x}", "biggest city in {x}", "what is the biggest city of {x}",
                       "which city in {x} is the largest", "largest city of {x}"],
                      ["The largest city in {x} is {a}.", "{a}."]),
    "state_abbr": (["what is the abbreviation for {x}", "what are the postal letters for {x}", "{x} abbreviation",
                    "how do you abbreviate {x}", "what is the two letter code for {x}"],
                   ["The abbreviation for {x} is {a}.", "{a}."]),
    "state_nick": (["what is the nickname of {x}", "what is {x} called", "{x} nickname", "what is {x}'s nickname"],
                   ["{x} is called the {a}.", "The {a}.", "The nickname of {x} is the {a}."]),
    # animals
    "baby": (["what is a baby {x} called", "what do you call a baby {x}", "baby {x}", "what is the name of a baby {x}",
              "a baby {x} is called what", "what's a young {x} called", "what is a young {x} called"],
             ["A baby {x} is called {an}.", "{An}.", "A young {x} is {an}."]),
    "group": (["what is a group of {p} called", "what do you call a group of {p}", "a group of {p} is called what",
               "group of {p}", "what is the name for a group of {p}", "what's a bunch of {p} called"],
              ["A group of {p} is called {an}.", "{An}.", "{An} of {p}."]),
    "sound": (["what sound does a {x} make", "what noise does a {x} make", "what does a {x} say", "how does a {x} sound",
               "{x} sound", "which sound does a {x} make"],
              ["A {x} makes the sound {a}.", "It goes {a}.", "{A}."]),
    "sound_of": (["which animal says {a}", "what animal says {a}", "what animal goes {a}", "who says {a}", "which animal makes the sound {a}"],
                 ["A {x} says {a}.", "A {x}."]),
    "legs": (["how many legs does a {x} have", "how many legs has a {x}", "number of legs of a {x}", "how many feet does a {x} have",
              "a {x} has how many legs", "count the legs of a {x}"],
             ["A {x} has {a} legs.", "{a}."]),
    "class": (["what kind of animal is a {x}", "is a {x} a mammal", "what class of animal is a {x}", "is a {x} a fish",
               "what type of animal is a {x}", "is a {x} a bird or a mammal", "is a {x} a reptile"],
             ["A {x} is {an}.", "It is {an}."]),
    "diet": (["what does a {x} eat", "is a {x} a carnivore", "is a {x} a herbivore", "what kind of food does a {x} eat",
              "does a {x} eat meat", "is a {x} a meat eater", "what do {p} eat"],
             ["A {x} is {an}.", "{An}."]),
    "home": (["where does a {x} live", "what is the home of a {x} called", "where do {p} live", "what is a {x}'s home",
              "a {x} lives where", "where is a {x}'s home"],
             ["A {x} lives in {an}.", "{An}.", "The home of a {x} is {an}."]),
    "fly": (["can a {x} fly", "does a {x} fly", "is a {x} able to fly", "do {p} fly", "can {p} fly"], ["{a}"]),
    "eggs": (["does a {x} lay eggs", "do {p} lay eggs", "is a {x} born from an egg", "does a {x} lay an egg"], ["{a}"]),
    "male": (["what is a male {x} called", "what do you call a male {x}", "male {x}", "a boy {x} is called what"],
             ["A male {x} is called {an}.", "{An}."]),
    "female": (["what is a female {x} called", "what do you call a female {x}", "female {x}", "a girl {x} is called what"],
               ["A female {x} is called {an}.", "{An}."]),
    "animal_desc": (["what is a {x}", "tell me about a {x}", "describe a {x}", "what is {an}", "what kind of thing is a {x}"],
                    ["{a}"]),
    "animal_plural": (["what is the plural of {x}", "plural of {x}", "more than one {x} is called", "what do you call more than one {x}"],
                      ["The plural of {x} is {a}.", "{A}."]),
    # words
    "opposite": (["what is the opposite of {x}", "opposite of {x}", "what's the opposite of {x}", "what is the antonym of {x}",
                  "give me the opposite of {x}", "{x} opposite", "what word means the opposite of {x}"],
                 ["The opposite of {x} is {a}.", "{A}."]),
    "synonym": (["what is another word for {x}", "synonym for {x}", "what is a synonym of {x}", "another word for {x}",
                 "what word means the same as {x}", "give me a word that means {x}", "what's a different word for {x}"],
                ["Another word for {x} is {a}.", "{A}.", "You can say {a}."]),
    "plural": (["what is the plural of {x}", "plural of {x}", "what's the plural of {x}", "more than one {x} is called",
                "what do you call more than one {x}", "{x} plural", "how do you say {x} for many"],
               ["The plural of {x} is {a}.", "{A}."]),
    "past": (["what is the past tense of {x}", "past tense of {x}", "what's the past of {x}", "{x} in the past tense",
              "how do you say {x} in the past", "yesterday i ... ({x})", "what is the past form of {x}"],
             ["The past tense of {x} is {a}.", "{A}."]),
    "participle": (["what is the past participle of {x}", "past participle of {x}", "have ... ({x})", "{x} past participle"],
                   ["The past participle of {x} is {a}.", "{A}."]),
    "comparative": (["what is the comparative of {x}", "comparative of {x}", "how do you compare {x}",
                     "more {x} is what word"],
                    ["The comparative of {x} is {a}.", "{A}."]),
    "superlative": (["what is the superlative of {x}", "superlative of {x}", "what is the most {x} word",
                     "how do you say the most {x}"],
                    ["The superlative of {x} is {a}.", "{A}."]),
    "rhyme": (["what rhymes with {x}", "give me a word that rhymes with {x}", "a rhyme for {x}", "which word rhymes with {x}",
               "words that rhyme with {x}", "rhyme with {x}"],
              ["{A} rhymes with {x}.", "{A}.", "Words that rhyme with {x}: {a}."]),
    "meaning": (["what does {x} mean", "what is the meaning of {x}", "define {x}", "meaning of {x}",
                 "what is the definition of {x}", "explain the word {x}"],
                ["{X} means {a}.", "{A}."]),
    # translations
    "translate": (["how do you say {x} in {L}", "what is {x} in {L}", "{x} in {L}", "translate {x} to {L}",
                   "how do you say {x} in {L} please", "what is the {L} word for {x}", "say {x} in {L}"],
                  ["In {L}, {x} is {a}.", "{A}.", "{X} in {L} is {a}."]),
}
LANG = {"fr": "French", "de": "German", "es": "Spanish", "it": "Italian"}


def table_facts():
    from gen_qa import Rel, fill  # late import: gen_qa imports us
    rels = [Rel(k, qs, ans, None) for k, (qs, ans) in T.items()]
    items = []

    def add(cat, ent, rel, kw, keys):
        qs, ans = T[rel]
        kw = dict(kw)
        a = kw.get("a", "")
        kw.setdefault("an", _an(a) if a else "")
        kw.setdefault("p", kw.get("x", "") + "s")
        kw.setdefault("L", "")
        for k in list(kw):
            kw[k.upper() if k != "an" else "An"] = _cap(kw[k]) if isinstance(kw[k], str) else kw[k]
        answers = [t.format(**kw) for t in ans]
        items.append((cat, ent, rel, lambda t, kw=kw: t.format(**kw), answers, keys))

    for s in _load("us_states.json") or []:
        x = s["name"]
        add("state", x, "state_capital", {"x": x, "a": s["capital"]}, [s["capital"]])
        if s.get("largest_city"):
            add("state", x, "state_largest", {"x": x, "a": s["largest_city"]}, [s["largest_city"]])
        add("state", x, "state_abbr", {"x": x, "a": s["abbreviation"]}, [s["abbreviation"]])
        if s.get("nickname"):
            nick = s["nickname"][4:] if s["nickname"].startswith("The ") else s["nickname"]
            add("state", x, "state_nick", {"x": x, "a": nick}, [nick])

    for an in _load("animals.json") or []:
        x, p = an["name"], an["plural"]
        base = {"x": x, "p": p}
        if an.get("baby"):
            add("animal", x, "baby", {**base, "a": an["baby"]}, [an["baby"]])
        if an.get("group"):
            add("animal", x, "group", {**base, "a": an["group"]}, [an["group"]])
        if an.get("sound"):
            add("animal", x, "sound", {**base, "a": an["sound"]}, [an["sound"]])
            add("animal", x, "sound_of", {**base, "a": an["sound"]}, [x])
        if "legs" in an:
            add("animal", x, "legs", {**base, "a": str(an["legs"])}, [str(an["legs"])])
        add("animal", x, "class", {**base, "a": an["class"]}, [an["class"]])
        if an.get("diet"):
            add("animal", x, "diet", {**base, "a": an["diet"]}, [an["diet"]])
        add("animal", x, "home", {**base, "a": an["home"]}, [an["home"]])
        if "can_fly" in an:
            yes = an["can_fly"]
            add("animal", x, "fly", {**base, "a": f"{'Yes' if yes else 'No'}, {p} {'can' if yes else 'cannot'} fly."}, ["yes" if yes else "no"])
        if "lays_eggs" in an:
            yes = an["lays_eggs"]
            add("animal", x, "eggs", {**base, "a": f"{'Yes' if yes else 'No'}, {p} {'lay eggs' if yes else 'do not lay eggs'}."}, ["yes" if yes else "no"])
        for sex in ("male", "female"):
            if an.get(sex):
                add("animal", x, sex, {**base, "a": an[sex]}, [an[sex]])
        add("animal", x, "animal_desc", {**base, "a": an["description"]}, [an["class"]])
        add("animal", x, "animal_plural", {**base, "a": p}, [p])

    w = _load("words.json") or {}
    for o in w.get("opposites", []):
        add("words", o["word"], "opposite", {"x": o["word"], "a": o["opposite"]}, [o["opposite"]])
    for o in w.get("synonyms", []):
        add("words", o["word"], "synonym", {"x": o["word"], "a": o["synonyms"][0]}, o["synonyms"])
    for o in w.get("plurals", []):
        add("words", o["singular"], "plural", {"x": o["singular"], "a": o["plural"]}, [o["plural"]])
    for o in w.get("verbs", []):
        past = o["past"] if isinstance(o["past"], list) else [o["past"]]
        add("words", o["base"], "past", {"x": o["base"], "a": " or ".join(past)}, past)
        add("words", o["base"], "participle", {"x": o["base"], "a": o["past_participle"]}, [o["past_participle"]])
    for o in w.get("adjectives", []):
        add("words", o["word"], "comparative", {"x": o["word"], "a": o["comparative"]}, [o["comparative"]])
        add("words", o["word"], "superlative", {"x": o["word"], "a": o["superlative"]}, [o["superlative"]])
    for o in w.get("rhymes", []):
        add("words", o["word"], "rhyme", {"x": o["word"], "a": _list(o["rhymes"])}, o["rhymes"])
    for o in w.get("describe", []):
        add("words", o["word"], "meaning", {"x": o["word"], "a": o["meaning"], "an": _an(o["word"])}, [o["meaning"].split()[-1]])

    for t in _load("translations.json") or []:
        for code, L in LANG.items():
            if t.get(code):
                add("translate", f"{t['en']}/{code}", "translate", {"x": t["en"], "a": t[code], "L": L.lower()}, [t[code]])
    return rels, items


def chat_items(rng):
    """(cat, turns) conversations taught as written: jokes, small talk."""
    out = []
    for j in _load("jokes.json") or []:
        q = rng.choice(["tell me a joke", "do you know a joke", "say something funny", "tell me a funny joke",
                        "make me laugh", "joke please", "i want a joke", "another joke", "tell me a riddle"])
        out.append(("joke", [[q, f"{j['setup']} {j['punchline']}"]]))
        out.append(("joke", [[q, j["setup"]], [rng.choice(["i don't know", "what", "why", "tell me", "no idea"]), j["punchline"]]]))
    st = _load("smalltalk.json") or {}
    for e in st.get("exchanges", []):
        out.append(("smalltalk", [[e["user"], e["bot"]]]))
    for d in st.get("dialogs", []):
        out.append(("smalltalk", [[t["user"], t["bot"]] for t in d]))
    return out
