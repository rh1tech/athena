#!/usr/bin/env python3
"""Validate the hand-curated fact files in this directory (stdlib only).

  python3 data/facts/curated/check.py

Checks each file against its schema, that every string is non-empty ASCII,
that keys and questions are unique (Q/A questions across all topic files),
and prints item counts. Exit 1 on any error: the model memorises these
files verbatim, so a malformed entry is a wrong answer later.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
QA_FILES = ["space", "body", "nature", "science", "history", "inventors", "food",
            "sport", "music", "computers", "geography", "everyday"]
errors = []


def err(where, msg):
    errors.append(f"{where}: {msg}")


def walk_strings(where, x):
    """Every string anywhere must be non-empty, ASCII and trimmed."""
    if isinstance(x, str):
        if not x.strip():
            err(where, "empty string")
        elif not x.isascii():
            err(where, f"non-ascii: {x!r}")
        elif x != x.strip():
            err(where, f"untrimmed: {x!r}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            walk_strings(f"{where}[{i}]", v)
    elif isinstance(x, dict):
        for k, v in x.items():
            walk_strings(f"{where}.{k}", v)


def fields(where, d, required, optional=()):
    """required/optional: {name: type or tuple of types}."""
    if not isinstance(d, dict):
        err(where, "not an object")
        return False
    for k, t in required.items():
        if k not in d:
            err(where, f"missing '{k}'")
        elif not isinstance(d[k], t):
            err(where, f"'{k}' has type {type(d[k]).__name__}")
    for k in d:
        if k not in required and k not in dict(optional):
            err(where, f"unknown field '{k}'")
    for k, t in dict(optional).items():
        if k in d and not isinstance(d[k], t):
            err(where, f"'{k}' has type {type(d[k]).__name__}")
    return True


def unique(where, items, key):
    seen = set()
    for i, it in enumerate(items):
        if not isinstance(it, dict) or key not in it:
            continue
        k = json.dumps(it[key]).lower() if not isinstance(it[key], str) else it[key].lower()
        if k in seen:
            err(f"{where}[{i}]", f"duplicate {key} {it[key]!r}")
        seen.add(k)


def load(name):
    path = os.path.join(HERE, name + ".json")
    if not os.path.exists(path):
        err(name, "file missing")
        return None
    try:
        data = json.load(open(path))
    except ValueError as e:
        err(name, f"bad JSON: {e}")
        return None
    walk_strings(name, data)
    return data


def as_list(name, data):
    if not isinstance(data, list) or not data:
        err(name, "expected a non-empty list")
        return []
    return data


S, L, B, I = str, list, bool, int
counts = {}

d = as_list("us_states", load("us_states"))
for i, x in enumerate(d):
    fields(f"us_states[{i}]", x, {"name": S, "abbreviation": S, "capital": S, "region": S, "nickname": S},
           {"largest_city": S})
unique("us_states", d, "name")
unique("us_states", d, "abbreviation")
if d and len(d) != 50:
    err("us_states", f"{len(d)} states, expected 50")
counts["us_states"] = len(d)

d = as_list("animals", load("animals"))
for i, x in enumerate(d):
    fields(f"animals[{i}]", x, {"name": S, "plural": S, "class": S, "description": S},
           {"legs": (I, S), "baby": S, "group": S, "sound": S, "diet": S, "home": S, "can_fly": B,
            "can_swim": B, "lays_eggs": B, "male": S, "female": S})
unique("animals", d, "name")
counts["animals"] = len(d)

w = load("words")
SECTIONS = {
    "opposites": ({"word": S, "opposite": S}, {}, None),
    "synonyms": ({"word": S, "synonyms": L}, {}, "word"),
    "plurals": ({"singular": S, "plural": S, "irregular": B}, {"alt": L}, "singular"),
    "verbs": ({"base": S, "past": (S, L), "past_participle": S, "irregular": B}, {"alt": dict}, "base"),
    "adjectives": ({"word": S, "comparative": S, "superlative": S}, {"alt": dict}, "word"),
    "rhymes": ({"word": S, "rhymes": L}, {}, "word"),
    "describe": ({"word": S, "meaning": S}, {}, "word"),
}
if isinstance(w, dict):
    for sec in w:
        if sec not in SECTIONS:
            err("words", f"unknown section '{sec}'")
    for sec, (req, opt, key) in SECTIONS.items():
        items = as_list(f"words.{sec}", w.get(sec))
        for i, x in enumerate(items):
            fields(f"words.{sec}[{i}]", x, req, opt)
        if key:
            unique(f"words.{sec}", items, key)
        counts[f"words.{sec}"] = len(items)
    pairs = set()
    for i, x in enumerate(w.get("opposites", [])):
        p = frozenset((x.get("word", ""), x.get("opposite", "")))
        if p in pairs:
            err(f"words.opposites[{i}]", f"duplicate pair {sorted(p)}")
        pairs.add(p)
    for i, x in enumerate(w.get("rhymes", [])):
        if x.get("word") in x.get("rhymes", []):
            err(f"words.rhymes[{i}]", "word rhymes with itself")
elif w is not None:
    err("words", "expected an object of sections")

d = as_list("translations", load("translations"))
for i, x in enumerate(d):
    # a language may be missing where its ASCII form would mislead (es "ano")
    fields(f"translations[{i}]", x, {"en": S}, {"fr": S, "de": S, "es": S, "it": S})
unique("translations", d, "en")
counts["translations"] = len(d)

all_q = {}
for name in QA_FILES:
    d = as_list(name, load(name))
    for i, x in enumerate(d):
        where = f"{name}[{i}]"
        if not fields(where, x, {"q": S, "a": S, "alt": L, "topic": S},
                      {"subject": S, "relation": S, "object": S}):
            continue
        if x.get("topic") != name:
            err(where, f"topic {x.get('topic')!r} != file {name!r}")
        triple = [k in x for k in ("subject", "relation", "object")]
        if any(triple) and not all(triple):
            err(where, "subject/relation/object must come together")
        if "object" in x and x["object"] != x["a"]:
            err(where, "object differs from answer")
        if any(a.lower() == x["a"].lower() for a in x["alt"]):
            err(where, "alt repeats the answer")
        q = x["q"].lower()
        if q in all_q:
            err(where, f"question also in {all_q[q]}: {x['q']!r}")
        all_q[q] = where
    counts[name] = len(d)

d = as_list("jokes", load("jokes"))
for i, x in enumerate(d):
    fields(f"jokes[{i}]", x, {"setup": S, "punchline": S})
unique("jokes", d, "setup")
counts["jokes"] = len(d)

t = load("smalltalk")
if isinstance(t, dict):
    fields("smalltalk", t, {"exchanges": L, "dialogs": L})
    ex = as_list("smalltalk.exchanges", t.get("exchanges"))
    for i, x in enumerate(ex):
        fields(f"smalltalk.exchanges[{i}]", x, {"user": S, "bot": S})
    unique("smalltalk.exchanges", ex, "user")
    dl = as_list("smalltalk.dialogs", t.get("dialogs"))
    for i, conv in enumerate(dl):
        if not isinstance(conv, list) or len(conv) < 2:
            err(f"smalltalk.dialogs[{i}]", "a dialog needs at least two turns")
            continue
        for j, x in enumerate(conv):
            fields(f"smalltalk.dialogs[{i}][{j}]", x, {"user": S, "bot": S})
    counts["smalltalk.exchanges"] = len(ex)
    counts["smalltalk.dialogs"] = len(dl)
elif t is not None:
    err("smalltalk", "expected an object")

known = {"us_states", "animals", "words", "translations", "jokes", "smalltalk", *QA_FILES}
for f in sorted(os.listdir(HERE)):
    if f.endswith(".json") and f[:-5] not in known:
        err(f, "unexpected file (add it to check.py)")

width = max(map(len, counts))
for k, v in counts.items():
    print(f"  {k:<{width}}  {v}")
print(f"  {'Q/A total':<{width}}  {sum(counts[n] for n in QA_FILES if n in counts)}")
for e in errors:
    print("ERROR", e)
print(f"{len(errors)} errors")
sys.exit(1 if errors else 0)
