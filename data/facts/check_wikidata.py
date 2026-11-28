#!/usr/bin/env python3
"""Check data/facts/wikidata/*.json (data/fetch_wikidata.py).

  python3 data/facts/check_wikidata.py

Every fact: a subject, a QID, 1-4 values, all non-empty ASCII, no
duplicate subject per relation; and spot checks of facts everyone knows,
so a query that picked the wrong property shows up here, not in the model.
Exit 1 on any error.
"""
import json
import os
import sys

D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wikidata")

# relation, subject, a value that must be among the subject's values
SPOT = [
    ("capital_of", "Paris", "France"), ("capital_of", "Tokyo", "Japan"), ("city_country", "Chicago", "United States"),
    ("born", "Albert Einstein", "1879"), ("died", "Albert Einstein", "1955"), ("born", "Wolfgang Amadeus Mozart", "1756"),
    ("occupation", "Albert Einstein", "physicist"), ("citizenship", "Pablo Picasso", "Spain"),
    ("mountain_height", "Mount Everest", "8,850 metres"), ("mountain_country", "Kilimanjaro", "Tanzania"),
    ("river_mouth", "River Thames", "North Sea"), ("river_mouth", "Danube", "Black Sea"),
    ("book_author", "Pride and Prejudice", "Jane Austen"), ("painter", "Mona Lisa", "Leonardo da Vinci"),
    ("film_director", "Jaws", "Steven Spielberg"), ("architect", "Sydney Opera House", "Jorn Utzon"),
    ("moon_of", "Phobos", "Mars"), ("moon_of", "Titan", "Saturn"), ("language_country", "Portuguese", "Portugal"),
    ("sport_players", "basketball", "5"), ("landmark_city", "Eiffel Tower", "Paris"),
]


def main():
    errs, facts = [], {}
    if not os.path.isdir(D):
        print("no data/facts/wikidata: run data/fetch_wikidata.py")
        return 1
    for fn in sorted(os.listdir(D)):
        if not fn.endswith(".json"):
            continue
        rel = fn[:-5]
        fs = json.load(open(os.path.join(D, fn)))
        seen = set()
        for f in fs:
            where = f"{rel}: {f.get('s')!r}"
            if not f.get("s") or not f.get("qid") or not f.get("v") or len(f["v"]) > (12 if rel == "occupation" else 4):
                errs.append(f"{where}: empty or too many values")
            for x in [f.get("s", "")] + f.get("v", []):
                if not x or not x.isascii() or x != x.strip():
                    errs.append(f"{where}: bad text {x!r}")
            if f.get("qid") in seen:
                errs.append(f"{where}: duplicate subject")
            seen.add(f.get("qid"))
        facts[rel] = {}
        for f in fs:                            # an ambiguous label: every reading (gen_kb drops them)
            facts[rel].setdefault(f["s"], []).extend(f["v"])
        print(f"  {rel:18s} {len(fs):6d}")
    ok = 0
    for rel, s, v in SPOT:
        got = facts.get(rel, {}).get(s)
        if got is None:
            print(f"  spot: {rel} {s!r} missing (not fetched or no simple article)")
        elif any(v.lower() in g.lower() for g in got):
            ok += 1
        else:
            errs.append(f"spot: {rel} {s!r} is {got}, want {v!r}")
    print(f"{sum(len(x) for x in facts.values())} facts, spot checks {ok}/{len(SPOT)} right, {len(errs)} errors")
    for e in errs[:40]:
        print("ERROR", e)
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
