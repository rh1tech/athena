#!/usr/bin/env python3
"""Generate the chat (SFT) set and the held-out eval set.

  python3 data/gen_qa.py --out data/sft --seed 1

Writes JSONL, one conversation per line: {"cat": ..., "turns": [[user, bot], ...]}
  sft_train.jsonl   training conversations (1-4 turns each)
  eval.jsonl        single-turn questions with "keys": answers count as right
                    when they contain one of the keys (case-insensitive)

The split is what makes the eval honest:
  - wording held out: every relation keeps ~20% of its question templates
    for eval only, so eval asks in words the model never saw;
  - combination held out: ~5% of (entity, relation) pairs are never asked
    in training at all. The fact is still in the pretraining corpus
    (gen_corpus.py), so this measures whether knowledge read as prose can
    be recalled as an answer.
User text is lowercased here and at runtime, so the model spends nothing on
case in questions; answers keep normal case.
"""
import argparse
import json
import os
import random
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FACTS = os.path.join(HERE, "facts")
sys.path.insert(0, HERE)
from textnorm import stories  # noqa: E402
import gen_tables  # noqa: E402
import gen_wikiqa  # noqa: E402
import gen_kb  # noqa: E402
import gen_frank  # noqa: E402


def load(name):
    p = os.path.join(FACTS, name)
    return json.load(open(p)) if os.path.exists(p) else None


# ---------------------------------------------------------------------------
# noise: the ways people actually type
# ---------------------------------------------------------------------------
PREFIX = ["", "", "", "", "", "hey athena, ", "athena, ", "hi, ", "please ", "can you tell me ",
          "do you know ", "i want to know ", "quick question: ", "tell me ", "hello! ", "ok ", "so "]
SUFFIX = ["", "", "", "?", "?", "?", " please", "??", "!", " thanks", ".", " ?"]


def typo(w, rng):
    if len(w) < 4 or not w.isalpha():
        return w
    i = rng.randrange(1, len(w) - 1)
    op = rng.randrange(4)
    if op == 0:
        return w[:i] + w[i + 1:]                      # drop
    if op == 1:
        return w[:i] + w[i] + w[i:]                   # double
    if op == 2:
        return w[:i - 1] + w[i] + w[i - 1] + w[i + 1:]  # swap
    return w[:i] + rng.choice("aeiou") + w[i + 1:]    # wrong vowel


def noisy(q, rng, p_typo=0.04):
    q = q.strip().rstrip("?")
    # "can you tell me what is x" is fine; "can you tell me tell me" is not
    pre = rng.choice(PREFIX)
    if pre.strip() and q.split()[0] in ("tell", "can", "do", "please"):
        pre = ""
    words = [typo(w, rng) if rng.random() < p_typo else w for w in q.split()]
    return (pre + " ".join(words) + rng.choice(SUFFIX)).lower()


def join_list(xs):
    xs = list(xs)
    if len(xs) == 1:
        return xs[0]
    return ", ".join(xs[:-1]) + " and " + xs[-1]


def a_an(w):
    return ("an " if w[:1].lower() in "aeiou" else "a ") + w


# ---------------------------------------------------------------------------
# relation templates. {x} subject; answers are lists of templates, one is
# picked at random so the model doesn't learn a single rigid phrasing.
# ---------------------------------------------------------------------------
class Rel:
    def __init__(self, name, qs, ans, keys):
        self.name, self.qs, self.ans, self.keys = name, qs, ans, keys


def country_rels():
    return [
        Rel("capital",
            ["what is the capital of {x}", "capital of {x}", "what's the capital of {x}", "which city is the capital of {x}",
             "what city is the capital of {x}", "name the capital of {x}", "the capital of {x} is what",
             "tell me the capital of {x}", "{x} capital", "what is {x}'s capital", "where is the capital of {x}",
             "what is the capital city of {x}", "which is the capital of {x}", "capital city of {x}"],
            ["The capital of {x} is {a}.", "{a} is the capital of {x}.", "{a}."],
            lambda c: c["capital"][:1] and [c["capital"][0]]),
        Rel("capital_of",
            ["{y} is the capital of which country", "{y} is the capital of what country", "which country has {y} as its capital",
             "what country is {y} the capital of", "{y} is in which country", "where is {y}", "in which country is {y}",
             "which country's capital is {y}", "{y} is the capital of", "what country has the capital {y}"],
            ["{y} is the capital of {x}.", "{x}.", "{y} is in {x}. It is the capital."],
            lambda c: [c["name"]]),
        Rel("continent",
            ["what continent is {x} in", "which continent is {x} on", "{x} is in which continent", "where is {x}",
             "on what continent is {x}", "what continent is {x} part of", "{x} continent",
             "in which part of the world is {x}", "which continent does {x} belong to"],
            ["{x} is in {a}.", "{a}.", "{x} is a country in {a}."],
            lambda c: [join_list(c["continent"])]),
        Rel("neighbours",
            ["which countries border {x}", "what countries border {x}", "what are the neighbours of {x}", "neighbours of {x}",
             "which countries are next to {x}", "what countries are next to {x}", "who are {x}'s neighbours",
             "which countries share a border with {x}", "list the neighbours of {x}", "what borders {x}"],
            ["{x} borders {a}.", "The neighbours of {x} are {a}.", "{a}."],
            lambda c: [join_list(c["neighbours"])] if c["neighbours"] else ["no land borders"]),
        Rel("language",
            ["what language do they speak in {x}", "what language is spoken in {x}", "which language do people speak in {x}",
             "language of {x}", "what do people in {x} speak", "what is the language of {x}", "what languages are spoken in {x}",
             "what is the main language of {x}", "in {x} people speak what language", "what's the official language of {x}"],
            ["In {x} people speak {a}.", "{a}.", "The language of {x} is {a}."],
            lambda c: [join_list(c["languages"])]),
        Rel("currency",
            ["what money do people use in {x}", "what is the currency of {x}", "currency of {x}", "what money is used in {x}",
             "which currency does {x} use", "what do they pay with in {x}", "what is the money in {x} called",
             "{x} currency", "what's the currency in {x}", "what kind of money do they have in {x}"],
            ["The currency of {x} is the {a}.", "{x} uses the {a}.", "The {a}."],
            lambda c: [c["currency"][0]]),
        Rel("tld",
            ["what is the internet domain of {x}", "what is the domain of {x}", "internet code of {x}",
             "what web domain does {x} use", "what is {x}'s top level domain", "{x} domain", "what domain ends websites in {x}"],
            ["The internet domain of {x} is {a}.", "{a}."],
            lambda c: c["tld"][:1] and [c["tld"][0]]),
        Rel("people",
            ["what are people from {x} called", "what do you call someone from {x}", "a person from {x} is called what",
             "people of {x} are called", "what is a person from {x}", "what are the people of {x} called"],
            ["The people of {x} are {a}.", "{a}.", "Someone from {x} is {a2}."],
            lambda c: c["people"] and [c["people"]]),
        Rel("landlocked",
            ["is {x} landlocked", "does {x} have a coast", "does {x} have a sea coast", "is {x} next to the sea",
             "can you reach the sea from {x}", "does {x} have a coastline", "is {x} by the sea"],
            ["{a}"],
            None),  # handled specially: yes/no depends on the wording
    ]


def element_rels():
    return [
        Rel("symbol",
            ["what is the symbol for {x}", "symbol of {x}", "what is the chemical symbol of {x}", "{x} symbol",
             "what letters stand for {x}", "how do you write {x} in chemistry", "what's the symbol of {x}",
             "what is the element symbol for {x}"],
            ["The symbol for {x} is {a}.", "{a}."],
            lambda e: [e["symbol"]]),
        Rel("from_symbol",
            ["which element has the symbol {y}", "what element is {y}", "{y} is the symbol for what", "what does {y} stand for in chemistry",
             "element {y}", "what is {y} on the periodic table", "{y} is which element"],
            ["{Y} is {x}.", "{X}.", "The symbol {y} stands for {x}."],
            lambda e: [e["name"]]),
        Rel("number",
            ["what is the atomic number of {x}", "atomic number of {x}", "what number is {x} on the periodic table",
             "how many protons does {x} have", "{x} atomic number", "what's the atomic number for {x}"],
            ["The atomic number of {x} is {a}.", "{a}.", "{X} has {a} protons."],
            lambda e: [str(e["number"])]),
        Rel("from_number",
            ["which element has atomic number {n}", "what is element number {n}", "element {n}", "which element has {n} protons",
             "what element is number {n} on the periodic table"],
            ["Element {n} is {x}.", "{X}."],
            lambda e: [e["name"]]),
        Rel("phase",
            ["is {x} a solid, liquid or gas", "what state is {x} at room temperature", "is {x} a gas",
             "is {x} solid or liquid", "at room temperature is {x} a gas or a solid"],
            ["{X} is a {a} at room temperature.", "A {a}."],
            lambda e: e["phase"] and [e["phase"]]),
        Rel("kind",
            ["is {x} a metal", "what kind of element is {x}", "is {x} a metal or a nonmetal", "is {x} a nonmetal",
             "what type of element is {x}"],
            ["{X} is {a2}.", "It is {a2}."],
            lambda e: [e["kind"]]),
        Rel("discovered",
            ["who discovered {x}", "who found {x}", "who first discovered {x}", "{x} was discovered by whom",
             "who was the discoverer of {x}"],
            ["{X} was discovered by {a}.", "{a}."],
            lambda e: e["discovered_by"] and [e["discovered_by"]]),
    ]


def split_templates(rels, rng, frac=0.2):
    """Return {rel: (train_qs, eval_qs)}; each relation keeps >= 1 eval wording."""
    out = {}
    for r in rels:
        qs = r.qs[:]
        rng.shuffle(qs)
        k = max(1, int(round(len(qs) * frac)))
        out[r.name] = (qs[k:], qs[:k])
    return out


def fill(t, **kw):
    # {X}/{Y} are capitalised forms of {x}/{y}
    for k, v in list(kw.items()):
        kw[k.upper()] = v[:1].upper() + v[1:] if isinstance(v, str) else v
    return t.format(**kw)


# ---------------------------------------------------------------------------
# generators. Each yields (cat, entity_key, rel_name, question_fn, answer, keys)
# where question_fn(template) -> question text.
# ---------------------------------------------------------------------------
def gen_countries(countries):
    for c in countries:
        names = [c["name"]] + c["aliases"]
        for r in country_rels():
            if r.name == "landlocked":
                yield ("country", c["name"], r.name, lambda t, c=c, names=names: t.format(x=random.choice(names)),
                       None, c)
                continue
            vals = r.keys(c)
            if not vals:
                continue
            a = vals[0]
            if r.name == "capital_of":
                yield ("country", c["name"], r.name,
                       lambda t, c=c: t.format(y=c["capital"][0]),
                       [fill(t, x=c["name"], y=c["capital"][0]) for t in r.ans], [c["name"]] + c["aliases"])
                continue
            ans = [fill(t, x=c["name"], a=a, a2=a_an(a)) for t in r.ans]
            if r.name == "neighbours" and not c["neighbours"]:
                ans = [f"{c['name']} has no land borders.", f"None. {c['name']} has no land borders."]
            yield ("country", c["name"], r.name,
                   lambda t, names=names: fill(t, x=random.choice(names)), ans, [a] if r.name != "neighbours" else c["neighbours"][:1] or ["no land borders"])


LANDLOCKED_Q = {  # wording -> True if "yes" means landlocked
    "is {x} landlocked": True, "does {x} have a coast": False, "does {x} have a sea coast": False,
    "is {x} next to the sea": False, "can you reach the sea from {x}": False,
    "does {x} have a coastline": False, "is {x} by the sea": False,
}


def gen_elements(elements):
    for e in elements:
        for r in element_rels():
            vals = r.keys(e)
            if not vals:
                continue
            a = vals[0]
            kw = dict(x=e["name"], y=e["symbol"], n=str(e["number"]), a=a, a2=a_an(a) if r.name == "kind" else a)
            if r.name == "kind" and a == "noble gas":
                kw["a2"] = "a noble gas"
            ans = [fill(t, **kw) for t in r.ans]
            keys = [a] if r.name != "kind" else [a]
            yield ("element", e["name"], r.name, lambda t, kw=kw: t.format(**kw), ans, keys)


# ---------------------------------------------------------------------------
# procedural: sums, numbers, letters, spelling
# ---------------------------------------------------------------------------
ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def words(n):
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + ("" if n % 10 == 0 else "-" + ONES[n % 10])
    if n < 1000:
        return ONES[n // 100] + " hundred" + ("" if n % 100 == 0 else " and " + words(n % 100))
    return words(n // 1000) + " thousand" + ("" if n % 1000 == 0 else (" and " if n % 1000 < 100 else " ") + words(n % 1000))


def roman(n):
    out = ""
    for v, s in [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"),
                 (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]:
        while n >= v:
            out += s
            n -= v
    return out


MATH = {
    "add": (["what is {a} plus {b}", "{a} + {b}", "what is {a} + {b}", "add {a} and {b}", "{a} plus {b}",
             "how much is {a} plus {b}", "what do you get if you add {a} and {b}", "sum of {a} and {b}",
             "{a}+{b}", "what's {a} and {b} together"],
            ["{a} plus {b} is {r}.", "{r}.", "{a} + {b} = {r}."]),
    "sub": (["what is {a} minus {b}", "{a} - {b}", "what is {a} - {b}", "subtract {b} from {a}", "{a} minus {b}",
             "how much is {a} minus {b}", "take {b} away from {a}", "{a}-{b}", "what is {a} take away {b}"],
            ["{a} minus {b} is {r}.", "{r}.", "{a} - {b} = {r}."]),
    "mul": (["what is {a} times {b}", "{a} x {b}", "{a} * {b}", "what is {a} multiplied by {b}", "{a} times {b}",
             "how much is {a} times {b}", "multiply {a} by {b}", "{a}*{b}", "what's {a} times {b}"],
            ["{a} times {b} is {r}.", "{r}.", "{a} x {b} = {r}."]),
    "div": (["what is {a} divided by {b}", "{a} / {b}", "divide {a} by {b}", "how many times does {b} go into {a}",
             "{a} divided by {b}", "what's {a} / {b}", "{a}/{b}"],
            ["{a} divided by {b} is {r}.", "{r}.", "{a} / {b} = {r}."]),
    "bigger": (["which is bigger, {a} or {b}", "which is larger, {a} or {b}", "is {a} bigger than {b}", "{a} or {b}, which is more",
                "which number is greater, {a} or {b}", "what is bigger {a} or {b}"],
               ["{r} is bigger.", "{r}.", "{r} is the bigger number."]),
    "smaller": (["which is smaller, {a} or {b}", "which is less, {a} or {b}", "{a} or {b}, which is less",
                 "which number is smaller, {a} or {b}"],
                ["{r} is smaller.", "{r}."]),
    "after": (["what comes after {a}", "what number comes after {a}", "what is after {a}", "what number is after {a}",
               "what is one more than {a}", "{a} plus one"],
              ["{r} comes after {a}.", "{r}."]),
    "before": (["what comes before {a}", "what number comes before {a}", "what is one less than {a}", "what number is before {a}"],
               ["{r} comes before {a}.", "{r}."]),
    "parity": (["is {a} even or odd", "is {a} odd or even", "is {a} even", "is {a} odd", "is {a} an even number", "even or odd: {a}"],
               ["{a} is {r}.", "{R}."]),
    "words": (["write {a} in words", "how do you say {a} in words", "spell the number {a}", "{a} in words", "what is {a} written in words"],
              ["{a} is {r}.", "{R}."]),
    "roman": (["what is {a} in roman numerals", "write {a} in roman numerals", "{a} in roman numerals", "roman numeral for {a}",
               "how do you write {a} in roman numerals"],
              ["{a} in Roman numerals is {r}.", "{r}."]),
    "from_roman": (["what number is {a} in roman numerals", "what is the roman numeral {a}", "what does {a} mean in roman numerals",
                    "{a} in numbers"],
                   ["{a} is {r}.", "{r}."]),
}


def gen_math(rng, n):
    out = []
    for _ in range(n):
        k = rng.choice(list(MATH))
        if k == "add":
            a, b = rng.randint(0, 50), rng.randint(0, 50); r = a + b
        elif k == "sub":
            a = rng.randint(0, 100); b = rng.randint(0, a); r = a - b
        elif k == "mul":
            a, b = rng.randint(0, 12), rng.randint(0, 12); r = a * b
        elif k == "div":
            b, r = rng.randint(1, 12), rng.randint(0, 12); a = b * r
        elif k in ("bigger", "smaller"):
            a, b = rng.sample(range(0, 1000 if rng.random() < .7 else 100), 2)
            r = max(a, b) if k == "bigger" else min(a, b)
        elif k == "after":
            a = rng.randint(0, 999); r = a + 1
        elif k == "before":
            a = rng.randint(1, 1000); r = a - 1
        elif k == "parity":
            a = rng.randint(0, 1000); r = "even" if a % 2 == 0 else "odd"
        elif k == "words":
            a = rng.randint(0, 9999 if rng.random() < .3 else 100); r = words(a)
        elif k == "roman":
            a = rng.randint(1, 100 if rng.random() < .7 else 2100); r = roman(a)
        else:
            n_ = rng.randint(1, 100 if rng.random() < .7 else 2100); a, r = roman(n_), n_
        qs, ans = MATH[k]
        t = rng.choice(qs)
        q = t.format(a=a, b=b if k in ("add", "sub", "mul", "div", "bigger", "smaller") else "")
        if k == "parity" and t in ("is {a} even", "is {a} odd", "is {a} an even number"):
            yes = (r == "even") == ("odd" not in t)
            reply = f"{'Yes' if yes else 'No'}, {a} is {r}."
        else:
            reply = fill(rng.choice(ans), a=str(a), b=str(b) if k in ("add", "sub", "mul", "div") else "", r=str(r))
        out.append((f"math_{k}", q, reply, [str(r)]))
    return out


def gen_arith(rng, n):
    """Extra sums and differences. Round 1 had ~10 K of each and scored ~10%:
    a 7 M model only learns carrying from many examples. Half come from the
    full 0..20 table so every small pair is seen, half from 0..100."""
    out = []
    for i in range(n):
        k = "add" if i % 2 == 0 else "sub"
        lim = 20 if rng.random() < 0.5 else 100
        if k == "add":
            a, b = rng.randint(0, lim), rng.randint(0, lim if lim == 20 else 100 - lim // 2)
            r = a + b
        else:
            a = rng.randint(0, lim); b = rng.randint(0, a); r = a - b
        qs, ans = MATH[k]
        q = rng.choice(qs).format(a=a, b=b)
        out.append((f"math_{k}", q, fill(rng.choice(ans), a=str(a), b=str(b), r=str(r)), [str(r)]))
    return out


LETTERS = "abcdefghijklmnopqrstuvwxyz"


def gen_letters(rng, vocab, n):
    out = []
    for _ in range(n):
        k = rng.randrange(6)
        w = rng.choice(vocab)
        if k == 0:
            q = rng.choice(["spell {w}", "how do you spell {w}", "spell the word {w}", "can you spell {w}", "what are the letters in {w}"]).format(w=w)
            r = "-".join(w.upper())
            out.append(("spell", q, rng.choice([f"{w.capitalize()} is spelled {r}.", f"{r}."]), [r]))
        elif k == 1:
            q = rng.choice(["what is {w} backwards", "spell {w} backwards", "reverse {w}", "{w} backwards", "write {w} backwards"]).format(w=w)
            r = w[::-1]
            out.append(("reverse", q, rng.choice([f"{w.capitalize()} backwards is {r}.", f"{r}."]), [r]))
        elif k == 2:
            q = rng.choice(["how many letters are in {w}", "how many letters does {w} have", "count the letters in {w}",
                            "how long is the word {w}"]).format(w=w)
            out.append(("count", q, rng.choice([f"{w.capitalize()} has {len(w)} letters.", f"{len(w)}."]), [str(len(w))]))
        elif k == 3:
            i = rng.randrange(25)
            q = rng.choice(["what letter comes after {l}", "which letter is after {l}", "what comes after {l} in the alphabet",
                            "next letter after {l}"]).format(l=LETTERS[i])
            out.append(("letter_after", q, rng.choice([f"{LETTERS[i+1].upper()} comes after {LETTERS[i].upper()}.", f"{LETTERS[i+1].upper()}."]), [LETTERS[i + 1]]))
        elif k == 4:
            i = rng.randrange(1, 26)
            q = rng.choice(["what letter comes before {l}", "which letter is before {l}", "what comes before {l} in the alphabet"]).format(l=LETTERS[i])
            out.append(("letter_before", q, rng.choice([f"{LETTERS[i-1].upper()} comes before {LETTERS[i].upper()}.", f"{LETTERS[i-1].upper()}."]), [LETTERS[i - 1]]))
        else:
            q = rng.choice(["what is the first letter of {w}", "what letter does {w} start with", "{w} starts with which letter",
                            "what is the last letter of {w}", "what letter does {w} end with"]).format(w=w)
            last = "last" in q or "end" in q
            l_ = (w[-1] if last else w[0]).upper()
            out.append(("letter_of", q, rng.choice([f"{w.capitalize()} {'ends' if last else 'starts'} with {l_}.", f"{l_}."]), [l_]))
    return out


# ---------------------------------------------------------------------------
# made-up entities: the honest "I don't know"
# ---------------------------------------------------------------------------
SYL = "ba be bo da de do ka ke ko la le lo ma me mo na ne no ra re ro sa se so ta te to va ve vo za ze zo tri bla gor vin dal mur pex quo stan".split()
FAKE_Q = [
    ("what is the capital of {f}", "I don't know a country called {F}."),
    ("what language do they speak in {f}", "I don't know a country called {F}."),
    ("which countries border {f}", "I don't know a country called {F}."),
    ("what is the symbol for {f}", "I don't know an element called {f}."),
    ("who invented the {f}", "I don't know what a {f} is."),
    ("what sound does a {f} make", "I don't know an animal called a {f}."),
    ("how many legs does a {f} have", "I don't know an animal called a {f}."),
    ("what is {f}", "I don't know what {f} is."),
    ("who is {F}", "I don't know who {F} is."),
    ("what is the capital of {f}ia", "I don't know a country called {F}ia."),
    ("where is {f}", "I don't know a place called {F}."),
    ("what does {f} mean", "I don't know the word {f}."),
]


def fake_name(rng, real):
    while True:
        n = "".join(rng.choice(SYL) for _ in range(rng.randint(2, 3)))
        if n not in real and len(n) >= 4:
            return n


def gen_unknown(rng, real, n):
    out = []
    for _ in range(n):
        f = fake_name(rng, real)
        q, a = rng.choice(FAKE_Q)
        out.append(("unknown", q.format(f=f, F=f.capitalize()), a.format(f=f, F=f.capitalize()), ["don't know"]))
    return out


# ---------------------------------------------------------------------------
# curated files (data/facts/curated/*.json): generic {q, a, alt} items plus
# the structured tables.
# ---------------------------------------------------------------------------
REPHRASE = [  # light paraphrases of a canonical question
    (r"^what is (.*)$", ["what's {0}", "tell me {0}", "do you know {0}", "{0}"]),
    (r"^who (.*)$", ["do you know who {0}", "tell me who {0}"]),
    (r"^how many (.*)$", ["tell me how many {0}", "do you know how many {0}"]),
    (r"^where is (.*)$", ["where's {0}", "do you know where {0} is", "tell me where {0} is"]),
    (r"^which (.*)$", ["tell me which {0}", "do you know which {0}"]),
]


def rephrase(q):
    q = q.lower().strip().rstrip("?")
    out = [q]
    for pat, forms in REPHRASE:
        m = re.match(pat, q)
        if m:
            out += [f.format(m.group(1)) for f in forms]
    return out


def gen_curated_qa(rng):
    d = os.path.join(FACTS, "curated")
    if not os.path.isdir(d):
        return []
    out = []
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".json"):
            continue
        data = json.load(open(os.path.join(d, fn)))
        items = data if isinstance(data, list) else data.get("items", [])
        for it in items:
            if isinstance(it, dict) and "q" in it and "a" in it:
                keys = [it["a"]] + it.get("alt", [])
                ans = ". ".join(x.strip()[:1].upper() + x.strip()[1:] for x in it["a"].split(";"))
                if ans[-1] not in ".!?":
                    ans += "."
                out.append((it.get("topic", fn[:-5]), rephrase(it["q"]), ans, keys))
    return out


# ---------------------------------------------------------------------------
# stories, from TinyStories: "tell me a story about ..."
# ---------------------------------------------------------------------------
STORY_Q = ["tell me a story", "tell me a story about {t}", "can you tell me a story about {t}", "a story about {t} please",
           "write a short story about {t}", "make up a story about {t}", "i want a story about {t}", "story about {t}",
           "tell me a bedtime story", "tell me a short story", "tell me a story about {t} please"]
NAME_RE = re.compile(r"\b(?:named|called) ([A-Z][a-z]+)")
NOUNS = ("dog cat bird fish rabbit bear lion frog duck cow horse mouse fox owl tiger elephant monkey pig sheep "
         "ball car boat tree flower toy cake garden park sun moon star rain snow kite train balloon book box").split()


# The main character, from the opening: "there was a little cat named Tom".
# Round 3 took any noun from anywhere in the story, so "a story about a cat"
# was often answered with a story where a cat appears once.
HERO = ("cat dog puppy kitten bird fish rabbit bunny bear lion frog duck cow horse mouse fox owl tiger elephant "
        "monkey pig sheep turtle snake dragon unicorn bee butterfly squirrel giraffe zebra penguin dinosaur "
        "robot princess prince king queen girl boy car truck train boat plane tree flower ball").split()
ADJ = r"(?:(?:little|small|big|young|old|happy|kind|brave|tiny|cute|fluffy|friendly|curious|shy|lazy|funny|silly|red|blue|white|black|brown|smart)\s+)*"
HERO_RE = re.compile(r"\b(?:a|an)\s+" + ADJ + r"(" + "|".join(HERO) + r")\b(?:\s+(?:named|called)\s+([A-Z][a-z]+))?")


def story_topic(s, rng):
    head = s[:250]
    m = HERO_RE.search(head)
    if m:
        hero, name = m.group(1), m.group(2)
        opts = [a_an(hero)]
        if name:
            opts += [f"{a_an(hero)} named {name}", f"{name} the {hero}"]
        return rng.choice(opts)
    m = NAME_RE.search(head)
    return m.group(1) if m else None


def gen_stories(path, rng, n, max_chars=1300):
    if not os.path.exists(path):
        return []
    out = []
    for s in stories(path, max_chars):
        if len(s) <= 200:
            continue
        t = story_topic(s, rng)
        q = rng.choice(STORY_Q)
        if "{t}" in q and not t:
            q = "tell me a story"
        out.append(("story", q.format(t=t), s, None))
        if len(out) >= n:
            break
    return out


# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(HERE, "sft"))
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--reps", type=int, default=30, help="training wordings per (entity, relation)")
    ap.add_argument("--chat-reps", type=int, default=30, help="copies of each small-talk exchange")
    ap.add_argument("--math", type=int, default=120000)
    ap.add_argument("--letters", type=int, default=60000)
    ap.add_argument("--unknown", type=int, default=12000, help="made-up-name questions; 30 K over-refused rare real names")
    ap.add_argument("--arith", type=int, default=200000, help="extra sums/differences (gen_arith)")
    ap.add_argument("--extra", type=json.loads, default={"translate": 2.0},
                    help='per-category reps multiplier, JSON: {"translate": 2.0}')
    ap.add_argument("--contrast", type=int, default=60000, help="multi-relation conversations about one entity")
    ap.add_argument("--stories", type=int, default=60000)
    ap.add_argument("--wiki-defs", default=os.path.join(HERE, "wiki", "definitions.jsonl"),
                    help="data/gen_wiki.py's definitions ('' or missing: v1's set)")
    ap.add_argument("--wiki-qa", type=int, default=300000, help="definition questions (training turns)")
    ap.add_argument("--kb", action="store_true", help="v3: Wikidata / ConceptNet / WordNet Q/A (data/gen_kb.py)")
    ap.add_argument("--kb-reps", type=int, default=6, help="training wordings per knowledge-base fact")
    ap.add_argument("--kb-focus", action="store_true", help="v4: well-known subjects only, broken relations dropped (gen_kb.FOCUS)")
    ap.add_argument("--frank", type=int, default=1, help="questions about FRANK from the website (data/gen_frank.py); 0: none")
    ap.add_argument("--frank-reps", type=int, default=32, help="training copies of each FRANK fact")
    ap.add_argument("--tinystories", default=os.path.join(HERE, "raw", "TinyStoriesV2-GPT4-train.txt"))
    a = ap.parse_args()
    rng = random.Random(a.seed)
    random.seed(a.seed)
    os.makedirs(a.out, exist_ok=True)

    countries = load("countries.json") or []
    elements = load("elements.json") or []
    train, evals = [], []   # train items: (cat, user, bot); eval: (cat, user, keys, kind)

    # templated facts, with wording and combination hold-outs
    splits = {}
    t_rels, t_items = gen_tables.table_facts()
    for rels in (country_rels(), element_rels(), t_rels):
        splits.update(split_templates(rels, rng))
    facts = list(gen_countries(countries)) + list(gen_elements(elements)) + t_items
    by_ent = {}   # (cat, entity) -> {relation: [(user, bot)]}, for contrast conversations
    src = {}      # (cat, entity, relation) -> (qfn, train wordings, answers), for extra reps
    for cat, ent, rel, qfn, ans, keys in facts:
        tr_qs, ev_qs = splits[rel]
        combo_held = rng.random() < 0.05
        if rel == "landlocked":
            c = keys
            def ll(t):
                yes = LANDLOCKED_Q[t] == c["landlocked"]
                has = "is landlocked" if c["landlocked"] else "has a coast"
                return (f"{'Yes' if yes else 'No'}. {c['name']} {has}.", "yes" if yes else "no")
            for t in rng.sample(tr_qs, min(len(tr_qs), a.reps)) if not combo_held else []:
                train.append((cat, noisy(qfn(t), rng), ll(t)[0]))
            for t in ev_qs:
                evals.append((cat, qfn(t).lower(), [ll(t)[1]], "wording"))
            if combo_held:
                t = rng.choice(tr_qs)
                evals.append((cat, qfn(t).lower(), [ll(t)[1]], "combo"))
            continue
        if combo_held:
            t = rng.choice(tr_qs)
            evals.append((cat, qfn(t).lower(), keys, "combo"))
            continue
        for _ in range(a.reps):
            train.append((cat, noisy(qfn(rng.choice(tr_qs)), rng), rng.choice(ans)))
            by_ent.setdefault((cat, ent), {}).setdefault(rel, []).append(train[-1][1:])
        src[(cat, ent, rel)] = (qfn, tr_qs, ans)
        for t in ev_qs:
            evals.append((cat, qfn(t).lower(), keys, "wording"))
        # the taught-wording score
        evals.append((cat, qfn(rng.choice(tr_qs)).lower(), keys, "taught"))

    # curated: every item gets several wordings; one paraphrase of 1 in 10 held out
    for cat, qs, ans, keys in gen_curated_qa(rng):
        if len(qs) > 2 and rng.random() < 0.1:
            evals.append((cat, qs[-1], keys, "wording"))
            qs = qs[:-1]
        for _ in range(max(4, a.reps // 2)):
            train.append((cat, noisy(rng.choice(qs), rng), ans))
        evals.append((cat, qs[0], keys, "taught"))

    vocab = sorted({w for c in countries for w in c["name"].lower().split() if w.isalpha()} |
                   {e["name"] for e in elements} | set(NOUNS))
    for cat, q, r, keys in gen_math(rng, a.math) + gen_letters(rng, vocab, a.letters):
        train.append((cat, noisy(q, rng, p_typo=0.0), r))
    # extra wordings for categories that need more exposure (own rng: the
    # eval split above must not move)
    xrng = random.Random(a.seed + 8)
    for (cat, ent, rel), (qfn, tr_qs, ans) in src.items():
        for _ in range(int(a.reps * (a.extra.get(cat, 1.0) - 1))):
            train.append((cat, noisy(qfn(xrng.choice(tr_qs)), xrng), xrng.choice(ans)))
    arng = random.Random(a.seed + 6)
    for cat, q, r, keys in gen_arith(random.Random(a.seed + 5), a.arith):
        train.append((cat, noisy(q, arng, p_typo=0.0), r))
    for cat, q, r, keys in gen_math(random.Random(a.seed + 99), 2000) + gen_letters(random.Random(a.seed + 98), vocab, 1000):
        evals.append((cat, q, keys, "procedural"))
    real = {w for c in countries for n in [c["name"]] + c["aliases"] for w in n.lower().split()} | set(vocab)
    for cat, q, r, keys in gen_unknown(rng, real, a.unknown):
        train.append((cat, noisy(q, rng), r))
    for cat, q, r, keys in gen_unknown(random.Random(a.seed + 97), real, 500):
        evals.append((cat, q, keys, "unknown"))
    for cat, q, s, _ in gen_stories(a.tinystories, rng, a.stories):
        train.append((cat, noisy(q, rng, p_typo=0.0), s))

    # pack into conversations of 1-4 turns (stories stay single-turn: long)
    rng.shuffle(train)
    convs, i = [], 0
    while i < len(train):
        k = 1 if train[i][0] == "story" else rng.choice([1, 1, 2, 2, 3, 4])
        turns = []
        while i < len(train) and len(turns) < k and (not turns or train[i][0] != "story"):
            turns.append([train[i][1], train[i][2]])
            i += 1
        convs.append({"cat": train[i - 1][0], "turns": turns})
    # contrast: several different questions about one entity in a row, so
    # the model has to tell "internet code of x" from "currency of x"
    crng = random.Random(a.seed + 7)
    ents = [v for v in by_ent.values() if len(v) >= 2]
    for _ in range(a.contrast):
        rels = crng.choice(ents)
        pick = crng.sample(list(rels), min(len(rels), crng.choice([2, 3, 3, 4])))
        convs.append({"cat": "contrast", "turns": [list(crng.choice(rels[r])) for r in pick]})
    # jokes and small talk as written, repeated: few items, asked often
    for cat, turns in gen_tables.chat_items(rng):
        for _ in range(a.chat_reps if cat == "smalltalk" else 4):
            convs.append({"cat": cat, "turns": [[noisy(u, rng, p_typo=0.02), b] for u, b in turns]})
    # Wikipedia definitions (v2): 1-2 a conversation, their own rng, after all
    # of the above: eval.jsonl does not move; their eval goes to eval_wiki.jsonl
    wtrain, wevals = gen_wikiqa.wiki_qa(a.wiki_defs, a.seed, a.wiki_qa)
    wrng = random.Random(a.seed + 22)
    k = 0
    while k < len(wtrain):
        n = wrng.choice([1, 1, 2])
        convs.append({"cat": wtrain[k][0], "turns": [[noisy(u, wrng), b] for _, u, b in wtrain[k:k + n]]})
        k += n
    # the knowledge base (v3), on its own rngs (seed + 31, + 32): the other eval files
    # do not move; its eval goes to eval_kb.jsonl. A third of its turns are
    # conversations about one subject (when was x born, what did x do, where was x from),
    # as the contrast ones are, so the model tells x's relations apart.
    kevals = []
    if a.kb:
        gen_kb.FOCUS = a.kb_focus
        ktrain, kevals = gen_kb.kb_qa(a.seed, a.kb_reps)
        krng = random.Random(a.seed + 32)
        krng.shuffle(ktrain)
        cut = len(ktrain) * 3 // 10
        by_s = {}
        for cat, subj, u, b in ktrain[:cut]:
            by_s.setdefault(subj, []).append((cat, u, b))
        for turns in by_s.values():
            for j in range(0, len(turns), 3):
                convs.append({"cat": "kb_contrast", "turns": [[noisy(u, krng), b] for _, u, b in turns[j:j + 3]]})
        k = cut
        while k < len(ktrain):
            n = krng.choice([1, 1, 2, 3])
            convs.append({"cat": ktrain[k][0], "turns": [[noisy(u, krng), b] for _, _, u, b in ktrain[k:k + n]]})
            k += n
    # FRANK itself (the website): their own rng, after all of the above, so the
    # other eval files do not move; their eval goes to eval_frank.jsonl
    fevals = []
    if a.frank and os.path.exists(os.path.join(HERE, "facts", "frank", "boards.json")):
        fconvs, fevals = gen_frank.frank_qa(a.seed, a.frank_reps)
        frng = random.Random(a.seed + 43)
        for cat, turns in fconvs:
            convs.append({"cat": cat, "turns": [[noisy(u, frng), b] for u, b in turns]})
    rng.shuffle(convs)

    with open(os.path.join(a.out, "sft_train.jsonl"), "w") as f:
        for c in convs:
            f.write(json.dumps(c) + "\n")
    if wevals:
        with open(os.path.join(a.out, "eval_wiki.jsonl"), "w") as f:
            for e in wevals:
                f.write(json.dumps(e) + "\n")
    if fevals:
        with open(os.path.join(a.out, "eval_frank.jsonl"), "w") as f:
            for e in fevals:
                f.write(json.dumps(e) + "\n")
    if kevals:
        with open(os.path.join(a.out, "eval_kb.jsonl"), "w") as f:
            for e in kevals:
                f.write(json.dumps(e) + "\n")
    with open(os.path.join(a.out, "eval.jsonl"), "w") as f:
        for cat, q, keys, kind in evals:
            f.write(json.dumps({"cat": cat, "kind": kind, "q": q, "keys": keys}) + "\n")

    from collections import Counter
    print(f"{len(train)} training turns in {len(convs)} conversations, {len(evals)} eval questions")
    print("train by cat:", dict(Counter(t[0] for t in train).most_common()))
    print("conversations by cat:", dict(Counter(c["cat"] for c in convs).most_common()))
    print("eval by kind:", dict(Counter(e[3] for e in evals)))


if __name__ == "__main__":
    main()
