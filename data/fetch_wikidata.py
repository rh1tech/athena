#!/usr/bin/env python3
"""Facts from Wikidata for the knowledge Q/A (data/gen_kb.py).

  python3 data/fetch_wikidata.py            # -> data/facts/wikidata/<relation>.json

Only subjects with a Simple English Wikipedia article: the model has read
about them in pretraining (data/gen_wiki.py), and they are the well-known
ones. Labels are English, folded to ASCII (textnorm.norm); a fact whose
labels are not clean words is dropped, not guessed. Nothing that changes
with time (office holders, populations); numbers are rounded.

One SPARQL query per relation, paged; polite: a User-Agent naming the
project, a pause between pages, backoff on 429/5xx (query.wikidata.org's
rules). Each fact keeps the QIDs it came from.
"""
import json
import os
from concurrent.futures import ThreadPoolExecutor
import re
import sys
import time
import unicodedata
import http.client
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from textnorm import norm  # noqa: E402

OUT = os.path.join(HERE, "facts", "wikidata")
URL = "https://query.wikidata.org/sparql"
UA = "frank-athena/1.0 (small-LM training data; https://github.com/rh1tech/frank-athena; xtreme@rh1.tech)"
SIMPLE = "?art schema:about ?s ; schema:isPartOf <https://simple.wikipedia.org/> ."

PEOPLE = "?s wdt:P31 wd:Q5 ; wikibase:sitelinks ?links . FILTER(?links >= 30)"

# relation -> (subject filter, value pattern, kind of value)
# value kinds: item (a label), year (a date's year), num (a quantity)
REL = {
    # people
    # people: the well known ones (in 30+ Wikipedias): 79 K have a Simple article,
    # too many to ask about, and most are footballers and local politicians
    "occupation":   (PEOPLE, "?s wdt:P106 ?v .", "item"),
    "citizenship":  (PEOPLE, "?s wdt:P27 ?v .", "item"),
    "born":         (PEOPLE, "?s wdt:P569 ?v .", "year"),
    "died":         (PEOPLE, "?s wdt:P570 ?v .", "year"),
    "notable_work": (PEOPLE, "?s wdt:P800 ?v .", "item"),
    "field":        (PEOPLE, "?s wdt:P101 ?v .", "item"),
    # places
    "city_country": ("?s wdt:P31/wdt:P279? wd:Q515 .", "?s wdt:P17 ?v .", "item"),
    "city_region":  ("?s wdt:P31/wdt:P279? wd:Q515 .", "?s wdt:P131 ?v .", "item"),
    "capital_of":   ("", "?s wdt:P1376 ?v .", "item"),
    "river_country": ("?s wdt:P31 wd:Q4022 .", "?s wdt:P17 ?v .", "item"),
    "river_mouth":  ("?s wdt:P31 wd:Q4022 .", "?s wdt:P403 ?v .", "item"),
    "river_length": ("?s wdt:P31 wd:Q4022 .", "?s p:P2043/psn:P2043/wikibase:quantityAmount ?v .", "num"),
    "mountain_country": ("?s wdt:P31 wd:Q8502 .", "?s wdt:P17 ?v .", "item"),
    "mountain_height": ("?s wdt:P31 wd:Q8502 .", "?s p:P2044/psn:P2044/wikibase:quantityAmount ?v .", "num"),
    "lake_country": ("?s wdt:P31 wd:Q23397 .", "?s wdt:P17 ?v .", "item"),
    "island_country": ("?s wdt:P31 wd:Q23442 .", "?s wdt:P17 ?v .", "item"),
    # buildings and landmarks
    "architect":    ("", "?s wdt:P84 ?v .", "item"),
    "landmark_city": ("?s wdt:P84 ?a .", "?s wdt:P131 ?v .", "item"),
    "opened":       ("?s wdt:P84 ?a .", "?s wdt:P1619 ?v .", "year"),
    # things people made
    "inventor":     ("", "?s wdt:P61 ?v .", "item"),
    "invented_year": ("?s wdt:P61 ?a .", "?s wdt:P575 ?v .", "year"),
    "book_author":  ("?s wdt:P31 wd:Q7725634 .", "?s wdt:P50 ?v .", "item"),
    "book_year":    ("?s wdt:P31 wd:Q7725634 .", "?s wdt:P577 ?v .", "year"),
    "film_director": ("?s wdt:P31 wd:Q11424 .", "?s wdt:P57 ?v .", "item"),
    "film_year":    ("?s wdt:P31 wd:Q11424 .", "?s wdt:P577 ?v .", "year"),
    "painter":      ("?s wdt:P31 wd:Q3305213 .", "?s wdt:P170 ?v .", "item"),
    "composer":     ("", "?s wdt:P86 ?v .", "item"),
    "band_genre":   ("?s wdt:P31 wd:Q215380 .", "?s wdt:P136 ?v .", "item"),
    # the rest
    "language_country": ("?s wdt:P31 wd:Q34770 .", "?s wdt:P17 ?v .", "item"),
    "sport_players": ("", "?s wdt:P1873 ?v .", "num"),
    "moon_of":      ("?s wdt:P31/wdt:P279* wd:Q2537 .", "?s wdt:P397 ?v .", "item"),   # "moon of Jupiter" is a subclass
    "part_of_body": ("?s wdt:P31/wdt:P279* wd:Q4936952 .", "?s wdt:P361 ?v .", "item"),
}

PAGE = 5000    # bigger pages ran into the 60 s query limit (504) on people


def query(q, tries=6):
    body = urllib.parse.urlencode({"query": q, "format": "json"}).encode()
    for i in range(tries):
        req = urllib.request.Request(URL, data=body, headers={
            "User-Agent": UA, "Accept": "application/sparql-results+json"})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.loads(r.read())["results"]["bindings"]
        except urllib.error.HTTPError as e:
            wait = int(e.headers.get("Retry-After", 0) or 0) or 10 * (i + 1)
            print(f"  http {e.code}, waiting {wait} s", file=sys.stderr)
            time.sleep(wait)
        except (urllib.error.URLError, TimeoutError, ValueError, OSError, http.client.HTTPException) as e:
            print(f"  {type(e).__name__}, retry", file=sys.stderr)
            time.sleep(10 * (i + 1))
    return None


CLEAN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 .,'&-]*$")
# letters NFKD does not take apart ("Jorn Utzon" was dropped as non-ASCII)
FOLD = str.maketrans({"\u00f8": "o", "\u00d8": "O", "\u00e6": "ae", "\u00c6": "Ae", "\u0142": "l", "\u0141": "L",
                      "\u0111": "d", "\u0110": "D", "\u00df": "ss", "\u0153": "oe", "\u0152": "Oe", "\u00fe": "th",
                      "\u00f0": "d", "\u0131": "i"})


def clean_label(s):
    s = norm(s).translate(FOLD)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    s = re.sub(r"\s+", " ", s).strip()
    if not s.isascii() or not CLEAN.match(s) or len(s) > 60 or re.match(r"^Q\d+$", s):
        return None
    return s


_subjects = {}


def subjects(subj, val):
    """QIDs with a Simple English article that match the filter: one light
    query (no labels), paged, shared by the relations with that filter (with
    no filter, those that have the property)"""
    prop = "" if subj else val.replace("?v", "[]")
    key = (subj, prop)
    if key in _subjects:
        return _subjects[key]
    out, offset = [], 0
    while True:
        b = query(f"SELECT DISTINCT ?s WHERE {{ {SIMPLE} {subj} {prop} }} LIMIT 20000 OFFSET {offset}")
        if b is None:
            print(f"  subject list failed at {offset}, keeping {len(out)}", file=sys.stderr)
            break
        out += [r["s"]["value"].rsplit("/", 1)[-1] for r in b]
        if len(b) < 20000:
            break
        offset += 20000
        time.sleep(2)
    _subjects[key] = out
    return out


def fetch(name, subj, val, kind):
    """values and English labels, 400 subjects a query (deep OFFSET paging
    with labels ran into the 60 s limit on people: 504s)"""
    qids = subjects(subj, val)
    vlab = '?v rdfs:label ?vLabel . FILTER(LANG(?vLabel) = "en")' if kind == "item" else ""

    def batch(i):
        vals = " ".join("wd:" + q for q in qids[i:i + 400])
        b = query(f"""SELECT ?s ?sLabel ?v {'?vLabel' if kind == 'item' else ''} WHERE {{
  VALUES ?s {{ {vals} }} {val}
  ?s rdfs:label ?sLabel . FILTER(LANG(?sLabel) = "en") {vlab} }}""")
        if b is None:
            print(f"  {name}: batch {i} failed", file=sys.stderr)
        return b or []

    rows = []
    # four queries at a time (WDQS allows five a client)
    with ThreadPoolExecutor(4) as ex:
        for k, b in enumerate(ex.map(batch, range(0, len(qids), 400))):
            rows += b
            if k and k % 20 == 0:
                print(f"  {name}: {k * 400}/{len(qids)} subjects", file=sys.stderr, flush=True)
    facts, seen = {}, set()
    for r in rows:
        s = clean_label(r.get("sLabel", {}).get("value", ""))
        if not s:
            continue
        qid = r["s"]["value"].rsplit("/", 1)[-1]
        if kind == "item":
            v = clean_label(r.get("vLabel", {}).get("value", ""))
            vq = r["v"]["value"].rsplit("/", 1)[-1]
        elif kind == "year":
            m = re.match(r"^(-?\d{1,4})-", r["v"]["value"])
            v, vq = (str(int(m.group(1))) if m else None), None
            if v and int(v) < 1:
                v = f"{-int(v) + 1} BC"
        else:
            try:
                x = float(r["v"]["value"])
            except ValueError:
                x = None
            v, vq = (fmt_num(name, x) if x is not None else None), None
        if not v or v == s:
            continue
        key = (qid, v)
        if key in seen:
            continue
        seen.add(key)
        facts.setdefault(qid, {"s": s, "qid": qid, "v": [], "vq": []})
        # one year, one number (duplicate statements differ); every occupation, for
        # gen_kb to pick the ones the person's article names (Einstein: physicist, not "pedagogue")
        cap = 12 if name == "occupation" else 4 if kind == "item" else 1
        if len(facts[qid]["v"]) < cap:          # people with 12 occupations: the first few
            facts[qid]["v"].append(v)
            facts[qid]["vq"].append(vq)
    return list(facts.values())


def fmt_num(name, x):
    if name == "river_length":        # km, rounded to 2 significant figures
        if x < 10:
            return None
        k = 10 ** (len(str(int(x))) - 2)
        return f"{int(round(x / k) * k):,} km"
    if name == "mountain_height":     # metres, to the nearest 10
        if x < 300:
            return None
        return f"{int(round(x, -1)):,} metres"
    if name == "sport_players":
        return str(int(x)) if 1 <= x <= 30 and x == int(x) else None
    return None


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    only = set(sys.argv[1:])
    for name, (subj, val, kind) in REL.items():
        if only and name not in only:
            continue
        path = os.path.join(OUT, name + ".json")
        if os.path.exists(path) and not only:
            print(f"{name}: have it")
            continue
        t0 = time.time()
        facts = fetch(name, subj, val, kind)
        json.dump(facts, open(path, "w"), indent=0)
        print(f"{name}: {len(facts)} subjects in {time.time() - t0:.0f} s", flush=True)
        time.sleep(3)
