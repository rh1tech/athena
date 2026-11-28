#!/usr/bin/env python3
"""Pretraining text: a simple encyclopedia written from the fact DB.

  python3 data/gen_corpus.py --variants 40 > data/raw/encyclopedia.txt

Every entity is written up `variants` times with different sentence orders
and phrasings. Facts held out of the QA set (gen_qa.py "combo") are still
here, so the model can only answer those from what it read as prose.
Output is TinyStories-style: documents separated by "<|endoftext|>" lines.
"""
import argparse
import json
import os
import random

HERE = os.path.dirname(os.path.abspath(__file__))
FACTS = os.path.join(HERE, "facts")


def join_list(xs):
    xs = list(xs)
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def a_an(w):
    return ("an " if w[:1].lower() in "aeiou" else "a ") + w


def country_doc(c, rng):
    n = c["name"]
    cap = c["capital"][0]
    cont = join_list(c["continent"])
    s = []
    s.append(rng.choice([f"{n} is a country in {cont}.", f"{n} is in {cont}.", f"The country of {n} lies in {cont}."]))
    if c["region"]:
        s.append(rng.choice([f"It is part of {c['region']}.", f"{n} is in the region called {c['region']}."]))
    s.append(rng.choice([f"The capital of {n} is {cap}.", f"Its capital city is {cap}.", f"{cap} is the capital of {n}."]))
    if len(c["capital"]) > 1:
        s.append(f"{n} also has other capital cities: {join_list(c['capital'][1:])}.")
    if c["neighbours"]:
        s.append(rng.choice([f"{n} borders {join_list(c['neighbours'])}.",
                             f"Its neighbours are {join_list(c['neighbours'])}.",
                             f"The countries next to {n} are {join_list(c['neighbours'])}."]))
    else:
        s.append(rng.choice([f"{n} has no land borders.", f"{n} does not share a land border with any country."]))
    s.append(rng.choice([f"{n} is landlocked, so it has no sea coast." if c["landlocked"] else f"{n} has a coast on the sea.",
                         f"{n} has no coast." if c["landlocked"] else f"{n} is not landlocked."]))
    s.append(rng.choice([f"People in {n} speak {join_list(c['languages'])}.",
                         f"The language of {n} is {join_list(c['languages'])}.",
                         f"In {n}, people speak {join_list(c['languages'])}."]))
    s.append(rng.choice([f"The money used in {n} is the {c['currency'][0]}.",
                         f"The currency of {n} is the {c['currency'][0]}.",
                         f"People in {n} pay with the {c['currency'][0]}."]))
    if c["people"]:
        s.append(rng.choice([f"People from {n} are {c['people']}.", f"Someone from {n} is {a_an(c['people'])}."]))
    if c["tld"]:
        s.append(rng.choice([f"Websites in {n} end with {c['tld'][0]}.", f"The internet domain of {n} is {c['tld'][0]}."]))
    head, rest = s[0], s[1:]
    rng.shuffle(rest)
    return " ".join([head] + rest)


def element_doc(e, rng):
    n = e["name"]
    N = n.capitalize()
    s = [rng.choice([f"{N} is a chemical element.", f"{N} is an element on the periodic table."])]
    s.append(rng.choice([f"Its symbol is {e['symbol']}.", f"The symbol for {n} is {e['symbol']}.", f"{e['symbol']} is the symbol for {n}."]))
    s.append(rng.choice([f"Its atomic number is {e['number']}.", f"{N} has {e['number']} protons.",
                         f"{N} is element number {e['number']}."]))
    kind = "a noble gas" if e["kind"] == "noble gas" else a_an(e["kind"])
    s.append(rng.choice([f"{N} is {kind}.", f"It is {kind}."]))
    if e["phase"]:
        s.append(rng.choice([f"At room temperature {n} is a {e['phase']}.", f"{N} is a {e['phase']} at room temperature."]))
    if e["discovered_by"]:
        s.append(rng.choice([f"{N} was discovered by {e['discovered_by']}.", f"{e['discovered_by']} discovered {n}."]))
    head, rest = s[0], s[1:]
    rng.shuffle(rest)
    return " ".join([head] + rest)


def table_docs(rng):
    """Each table entity's facts as statements (the first, full-sentence answer)."""
    import sys
    sys.path.insert(0, HERE)
    import gen_tables
    by = {}
    for cat, ent, rel, qfn, answers, keys in gen_tables.table_facts()[1]:
        full = max(answers, key=len)
        by.setdefault((cat, ent.split("/")[0]), []).append(full)
    docs = []
    for sents in by.values():
        sents = sents[:]
        rng.shuffle(sents)
        docs.append(" ".join(sents))
    return docs


def curated_docs(rng):
    """Q/A items as short plain statements ("Question ... Answer ...")."""
    d = os.path.join(FACTS, "curated")
    if not os.path.isdir(d):
        return []
    items = []
    for fn in sorted(os.listdir(d)):
        if fn.endswith(".json"):
            data = json.load(open(os.path.join(d, fn)))
            for it in data if isinstance(data, list) else data.get("items", []):
                if isinstance(it, dict) and "q" in it and "a" in it:
                    items.append(it)
    rng.shuffle(items)
    docs = []
    for i in range(0, len(items), 8):
        docs.append(" ".join(f"{it['q'].rstrip('?').capitalize()}? {it['a']}" for it in items[i:i + 8]))
    return docs


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--variants", type=int, default=40)
    ap.add_argument("--seed", type=int, default=2)
    a = ap.parse_args()
    rng = random.Random(a.seed)
    countries = json.load(open(os.path.join(FACTS, "countries.json")))
    elements = json.load(open(os.path.join(FACTS, "elements.json")))
    docs = []
    for _ in range(a.variants):
        docs += [country_doc(c, rng) for c in countries]
        docs += [element_doc(e, rng) for e in elements]
        docs += curated_docs(rng)
        docs += table_docs(rng)
    rng.shuffle(docs)
    for d in docs:
        print(d)
        print("<|endoftext|>")
