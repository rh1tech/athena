"""Definition questions from Simple English Wikipedia (data/gen_wiki.py).

wiki_qa(path, seed, n_train) -> (train turns [(cat, user, bot)], eval items)

"what is a volcano" -> the article's first sentence. The split follows
gen_qa.py's: every kind keeps ~20% of its wordings for eval only, and ~5%
of the articles are never asked in training at all (combo: answerable only
from the wiki prose in pretraining). Eval keys are the phrase the first
sentence defines the subject by ("a constellation", "the capital of
Poland"): an answer is right when it contains it.
Its own random.Random(seed + 21): nothing here moves gen_qa's eval.jsonl.
"""
import json
import os
import random
import re

Q = {
    "thing": ["what is {x}", "what is {ax}", "what are {x}", "tell me about {x}", "what does {x} mean",
              "explain {x}", "what is {x}?", "do you know what {x} is", "describe {x}", "what's {x}",
              "define {x}", "can you tell me what {x} is"],
    "person": ["who was {x}", "who is {x}", "tell me about {x}", "who was {x}?", "what is {x} known for",
               "do you know who {x} was", "who is {x}?", "what did {x} do", "describe {x}", "what was {x}"],
    "place": ["where is {x}", "what is {x}", "tell me about {x}", "what kind of place is {x}", "where is {x}?",
              "what can you tell me about {x}", "describe {x}", "what's {x}", "where can i find {x}"],
    "other": ["what is {x}", "tell me about {x}", "what do you know about {x}", "explain {x}", "what's {x}",
              "describe {x}"],
}
STOP = {"in", "on", "at", "that", "which", "who", "whom", "from", "by", "for", "with", "and", "or", "to",
        "where", "when", "made", "used", "known", "found", "located", "born", "based", "as", "but",
        "whose", "than", "such", "about", "into", "during", "after", "before", "since", "between"}
GENERIC = {"name", "type", "kind", "part", "group", "word", "term", "form", "member", "series", "list",
           "first", "first try", "person", "thing", "place", "number", "way", "set", "example", "piece"}
COP = re.compile(r"\b(is|are|was|were)\s+(?:(?:one of|an?|the|some)\s+)*", re.I)


def key_phrase(a):
    """The defining phrase: up to 3 words after the first "is a/the", through one "of"."""
    m = COP.search(a)
    if not m:
        return None
    words, seen_of = [], False
    for w in re.split(r"\s+", a[m.end():]):
        core = w.strip(".,;:\"'()").lower()
        if not core or core in STOP or (core == "of" and seen_of):
            break
        seen_of |= core == "of"
        words.append(core)
        if w[-1:] in ",.;:" or len([x for x in words if x != "of"]) >= 3:
            break
    while words and words[-1] == "of":
        words.pop()
    p = " ".join(words)
    # a key must say something: not "a name", "a type", "the first"
    if len(p) < 4 or p in GENERIC or (len(words) == 1 and len(p) < 6):
        return None
    return p


def a_an(x):
    return ("an " if x[:1] in "aeiou" else "a ") + x


def wiki_qa(path, seed, n_train, eval_wording=3000, eval_taught=2000, eval_combo=2000):
    if not path or not os.path.exists(path):
        return [], []
    rng = random.Random(seed + 21)
    defs = [json.loads(l) for l in open(path)]
    split = {}
    for k, qs in Q.items():
        qs = qs[:]
        rng.shuffle(qs)
        n = max(1, round(len(qs) * 0.2))
        split[k] = (qs[n:], qs[:n])                     # train, eval wordings

    def ask(d, t):
        x = d["title"].lower()
        # "what is a volcano" only for common nouns: their definition starts "A ..."
        ax = a_an(x) if re.match(r"(A|An) ", d["a"]) else x
        return t.format(x=x, ax=ax)

    train_defs, combo = [], []
    for d in defs:
        (combo if rng.random() < 0.05 else train_defs).append(d)
    train, asked = [], {}                               # article index -> a question trained
    for _ in range(n_train):
        i = rng.randrange(len(train_defs))
        d = train_defs[i]
        t = rng.choice(split[d["kind"]][0])
        if "{ax}" in t and not re.match(r"(A|An) ", d["a"]):
            t = "what is {x}"
        q = ask(d, t)
        train.append(("wiki_" + d["kind"], q, d["a"]))
        asked.setdefault(i, q)

    # taught / wording: only articles that were asked in training (not every
    # one is drawn); taught repeats a question trained, wording a held-out one
    evals = []
    keyed = sorted(i for i in asked if key_phrase(train_defs[i]["a"]))
    for i in rng.sample(keyed, min(eval_wording, len(keyed))):
        d = train_defs[i]
        evals.append({"cat": "wiki_" + d["kind"], "kind": "wording", "q": ask(d, rng.choice(split[d["kind"]][1])),
                      "keys": [key_phrase(d["a"])]})
    for i in rng.sample(keyed, min(eval_taught, len(keyed))):
        d = train_defs[i]
        evals.append({"cat": "wiki_" + d["kind"], "kind": "taught", "q": asked[i], "keys": [key_phrase(d["a"])]})
    ck = [d for d in combo if key_phrase(d["a"])]
    for d in rng.sample(ck, min(eval_combo, len(ck))):
        evals.append({"cat": "wiki_" + d["kind"], "kind": "combo", "q": ask(d, rng.choice(split[d["kind"]][0])),
                      "keys": [key_phrase(d["a"])]})
    return train, evals
