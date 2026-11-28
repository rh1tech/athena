#!/usr/bin/env python3
"""Russian names for the facts the English model was taught (ATHENA-RU).

  python3 data/fetch_ru_labels.py            # -> data/facts/ru/*.json

The Russian set asks about the same well-known subjects as the English one,
so every fact keeps its Wikidata QIDs and only its words change:
  labels.json     QID -> Russian label, for every subject and value in
                  data/facts/wikidata/*.json
  countries.json  per ISO code: the Russian name, capital, languages,
                  currency (Wikidata P36, P37, P38)
  elements.json   chemical symbol -> Russian name
  wiki_map.json   Simple English Wikipedia title -> (QID, Russian Wikipedia
                  title), for data/gen_wiki_ru.py's definitions
  genders.json    QID -> "male" / "female" for the people among them: the
                  Russian past tense agrees (родился, родилась)
  languages.json  English language name (data/facts/countries.json) -> its
                  Russian name: Wikidata's own official-language lists are
                  patchier than the country data

Queries go to QLever's Wikidata endpoint (qlever.dev): whole-relation
queries that time out on query.wikidata.org finish there in seconds.
"""
import glob
import json
import re
import os
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "facts", "ru")
URL = "https://qlever.dev/api/wikidata"
UA = "frank-athena/1.0 (small-LM training data; https://github.com/rh1tech/frank-athena)"
PFX = """PREFIX wd: <http://www.wikidata.org/entity/>
PREFIX wdt: <http://www.wikidata.org/prop/direct/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX schema: <http://schema.org/>
"""


def query(q, tries=5):
    body = urllib.parse.urlencode({"query": PFX + q}).encode()
    for i in range(tries):
        req = urllib.request.Request(URL, data=body, headers={
            "User-Agent": UA, "Accept": "application/sparql-results+json",
            "Content-Type": "application/x-www-form-urlencoded"})
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                return json.loads(r.read())["results"]["bindings"]
        except Exception as e:  # noqa: BLE001
            print(f"  {type(e).__name__}: {e}, retry", file=sys.stderr)
            time.sleep(10 * (i + 1))
    raise SystemExit("query failed")


def qid(r, k):
    return r[k]["value"].rsplit("/", 1)[-1]


def val(r, k):
    return r[k]["value"] if k in r else ""


def labels(qids):
    out = {}
    qids = sorted(qids)
    for i in range(0, len(qids), 5000):
        vals = " ".join("wd:" + q for q in qids[i:i + 5000])
        for r in query(f'SELECT ?s ?l WHERE {{ VALUES ?s {{ {vals} }} ?s rdfs:label ?l . FILTER(LANG(?l) = "ru") }}'):
            out[qid(r, "s")] = val(r, "l")
        print(f"  labels {min(i + 5000, len(qids))}/{len(qids)}", file=sys.stderr, flush=True)
    return out


def genders(qids):
    out = {}
    qids = sorted(qids)
    for i in range(0, len(qids), 5000):
        vals = " ".join("wd:" + q for q in qids[i:i + 5000])
        for r in query(f"SELECT ?s ?g WHERE {{ VALUES ?s {{ {vals} }} ?s wdt:P21 ?g . }}"):
            g = qid(r, "g")
            out[qid(r, "s")] = {"Q6581097": "male", "Q6581072": "female"}.get(g, "male")
    return out


def languages():
    names = sorted({x for c in json.load(open(os.path.join(HERE, "facts", "countries.json"))) for x in c["languages"]})
    vals = " ".join(json.dumps(n + v) + "@en" for n in names for v in (" language", ""))
    rows = query(f"""SELECT ?en ?ru WHERE {{ VALUES ?en {{ {vals} }} ?l rdfs:label ?en ; wdt:P220 [] ;
  rdfs:label ?ru . FILTER(LANG(?ru) = "ru") }}""")
    out = {}
    for r in rows:
        en = re.sub(r" language$", "", val(r, "en"))
        # "English language" beats a homonym labelled plain "English"
        if en not in out or val(r, "en").endswith(" language"):
            out[en] = val(r, "ru")
    return out


def countries():
    rows = query("""SELECT ?iso ?c ?cl ?cap ?capl ?lang ?langl ?cur ?curl WHERE {
  ?c wdt:P297 ?iso . ?c rdfs:label ?cl . FILTER(LANG(?cl) = "ru")
  OPTIONAL { ?c wdt:P36 ?cap . ?cap rdfs:label ?capl . FILTER(LANG(?capl) = "ru") }
  OPTIONAL { ?c wdt:P37 ?lang . ?lang rdfs:label ?langl . FILTER(LANG(?langl) = "ru") }
  OPTIONAL { ?c wdt:P38 ?cur . ?cur rdfs:label ?curl . FILTER(LANG(?curl) = "ru") }
}""")
    out = {}
    for r in rows:
        c = out.setdefault(val(r, "iso"), {"qid": qid(r, "c"), "name": val(r, "cl"),
                                           "capital": [], "languages": [], "currency": []})
        for k, lk in (("capital", "capl"), ("languages", "langl"), ("currency", "curl")):
            v = val(r, lk)
            if v and v not in c[k]:
                c[k].append(v)
    return out


def elements():
    rows = query("""SELECT ?sym ?l WHERE {
  ?e wdt:P31 wd:Q11344 ; wdt:P246 ?sym ; rdfs:label ?l . FILTER(LANG(?l) = "ru") }""")
    return {val(r, "sym"): val(r, "l") for r in rows}


def wiki_map():
    rows = query("""SELECT ?s ?st ?rt WHERE {
  ?sa schema:about ?s ; schema:isPartOf <https://simple.wikipedia.org/> ; schema:name ?st .
  ?ra schema:about ?s ; schema:isPartOf <https://ru.wikipedia.org/> ; schema:name ?rt . }""")
    return {val(r, "st"): [qid(r, "s"), val(r, "rt")] for r in rows}


def main():
    os.makedirs(OUT, exist_ok=True)
    q = set()
    for p in glob.glob(os.path.join(HERE, "facts", "wikidata", "*.json")):
        for f in json.load(open(p)):
            q.add(f["qid"])
            q.update(x for x in f["vq"] if x)
    jobs = [("labels", lambda: labels(q)), ("countries", countries), ("elements", elements), ("wiki_map", wiki_map),
            ("genders", lambda: genders(q)), ("languages", languages)]
    only = set(sys.argv[1:])
    for name, fn in jobs:
        if only and name not in only:
            continue
        t0 = time.time()
        d = fn()
        json.dump(d, open(os.path.join(OUT, name + ".json"), "w"), ensure_ascii=False, indent=0)
        print(f"{name}: {len(d)} in {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main()
