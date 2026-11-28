#!/usr/bin/env python3
"""Everyday knowledge for the knowledge Q/A (data/gen_kb.py).

  python3 data/build_commonsense.py   -> data/facts/conceptnet.json, data/facts/wordnet.json

ConceptNet 5.7 (CC BY-SA 4.0): English-English assertions of a few clear
relations ("a hammer is used for hitting nails", "a pillow is on a bed"),
kept when they are well supported (weight) and both ends are short phrases
of words a child's story uses (TinyStories' validation set as the word
list): the model knows those words, and they are the facts worth asking.

WordNet (Princeton, via nltk, if installed): synonyms and antonyms of
common words in their base form that data/facts/curated/words.json does
not have yet. Not its definitions: a word's first WordNet sense is often not
the child's one ("woof": the yarn across the warp), and the wording is
adult ("accumulated knowledge or erudition").
"""
import collections
import csv
import gzip
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FACTS = os.path.join(HERE, "facts")
RAW = os.path.join(HERE, "raw")
sys.path.insert(0, HERE)
from textnorm import stories  # noqa: E402

# Antonym and CreatedBy were dropped after a look at them ("dog / cat",
# "the universe is created by god"); WordNet gives the antonyms instead.
# PartOf too: mostly the wrong sense ("a tongue is part of a boot", "a tail of a coin").
RELS = {"UsedFor", "CapableOf", "IsA", "AtLocation", "HasA", "MadeOf", "HasProperty", "Desires"}
# weight 1 is one contributor's say-so, and read badly ("a floor is at a
# carpet", "sound is a body of water"); 2 means it was confirmed
MIN_WEIGHT = {"IsA": 3.0}
DEFAULT_WEIGHT = 2.0
BAD = {"person", "thing", "something", "someone", "object", "it", "this", "that", "one", "stuff"}


def word_counts():
    c = collections.Counter()
    for s in stories(os.path.join(RAW, "TinyStoriesV2-GPT4-valid.txt")):
        c.update(re.findall(r"[a-z]+", s.lower()))
    return c


def concept(uri):
    """/c/en/hammer/n/... -> 'hammer'"""
    p = uri.split("/")
    if len(p) < 4 or p[2] != "en":
        return None
    return p[3].replace("_", " ")


def nouns():
    """a test: is this word a common noun (WordNet's first sense)? None without WordNet"""
    try:
        from nltk.corpus import wordnet as wn
        wn.synsets("dog")
    except Exception:
        return None

    def is_noun(w):
        ss = wn.synsets(w)
        return bool(ss) and ss[0].pos() == "n"
    return is_noun


def conceptnet(common):
    path = os.path.join(RAW, "conceptnet-5.7.csv.gz")
    best = {}
    is_noun = nouns()
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for row in csv.reader(f, delimiter="\t"):
            rel = row[1].rsplit("/", 1)[-1]
            if rel not in RELS or not row[2].startswith("/c/en/") or not row[3].startswith("/c/en/"):
                continue
            a, b = concept(row[2]), concept(row[3])
            if not a or not b or a == b or a in BAD or b in BAD:
                continue
            wa, wb = a.split(), b.split()
            if len(wa) > 1 or len(wb) > 3 or not all(common.get(w, 0) >= 20 for w in wa + wb):
                continue                       # one-word subjects: "what is a hammer used for"
            if common.get(a, 0) < 50 or (is_noun and not is_noun(a)):
                continue                       # things a child talks about ("wow" has no uses)
            info = json.loads(row[4])
            w = info.get("weight", 1.0)
            if w < MIN_WEIGHT.get(rel, DEFAULT_WEIGHT):
                continue
            # the contributor's own sentence makes the answer: "You are likely to find [[a pillow]] in [[a bed]]"
            text = info.get("surfaceText") or ""
            text = re.sub(r"\[\[|\]\]", "", text).strip()
            if not text.isascii() or len(text) > 90 or not text:
                text = ""
            k = (rel, a, b)
            if w > best.get(k, (0, ""))[0]:
                best[k] = (w, text)
    out = collections.defaultdict(list)
    for (rel, a, b), (w, text) in sorted(best.items(), key=lambda kv: -kv[1][0]):
        out[rel].append({"s": a, "v": b, "w": round(w, 2), "text": text})
    # at most a few answers per subject and relation: the best supported
    for rel in out:
        per = collections.defaultdict(list)
        for f in out[rel]:
            if len(per[f["s"]]) < 3:
                per[f["s"]].append(f)
        out[rel] = [f for fs in per.values() for f in fs]
    return dict(out)


def wordnet(common):
    try:
        from nltk.corpus import wordnet as wn
        wn.synsets("dog")
    except Exception as e:                     # nltk or its data missing: skip, not fail
        print("wordnet: skipped,", e, file=sys.stderr)
        return {}
    words = json.load(open(os.path.join(FACTS, "curated", "words.json")))
    have_syn = {o["word"] for o in words.get("synonyms", [])}
    have_ant = {o["word"] for o in words.get("opposites", [])}
    have_def = {o["word"] for o in words.get("describe", [])}
    out = {"synonym": [], "antonym": []}
    for w, n in common.most_common(6000):
        if len(w) < 3 or n < 30:
            continue
        ss = wn.synsets(w)
        if not ss or ss[0].pos() not in "asr" or wn.morphy(w, ss[0].pos()) != w:
            continue                           # adjectives and adverbs, base forms ("mice" -> "mouse" is no synonym)
        s = ss[0]                              # the commonest sense only
        syn = [l.name().replace("_", " ") for l in s.lemmas() if l.name().lower() != w
               and "_" not in l.name() and common.get(l.name().lower(), 0) >= 20]
        if syn and w not in have_syn:
            out["synonym"].append({"s": w, "v": syn[:3]})
        ant = [a.name() for l in s.lemmas() for a in l.antonyms() if "_" not in a.name()]
        if ant and w not in have_ant and common.get(ant[0], 0) >= 20:
            out["antonym"].append({"s": w, "v": ant[:1]})
    return out


if __name__ == "__main__":
    common = word_counts()
    cn = conceptnet(common)
    json.dump(cn, open(os.path.join(FACTS, "conceptnet.json"), "w"), indent=0)
    print("conceptnet:", {r: len(v) for r, v in cn.items()})
    wnet = wordnet(common)
    json.dump(wnet, open(os.path.join(FACTS, "wordnet.json"), "w"), indent=0)
    print("wordnet:", {r: len(v) for r, v in wnet.items()})
