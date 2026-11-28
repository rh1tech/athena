#!/usr/bin/env python3
"""Build the structured part of the fact DB from public datasets.

  data/raw/countries.json   mledoze/countries (ODbL)
  data/raw/periodic.json    Bowserinator/Periodic-Table-JSON (CC BY-SA)
    -> data/facts/countries.json, data/facts/elements.json

Everything is folded to ASCII: the board's font has no accents, and the
tokenizer would spend vocabulary on byte pieces the model rarely sees.
The model repeats whatever is in here, so every override is explicit and
the result is checked by validate().
"""
import json
import os
import re
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "raw")
OUT = os.path.join(HERE, "facts")


def ascii_fold(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", s).strip()


# The dataset's own "common" names, where everyday English says otherwise.
RENAME = {
    "Turkey": "Turkey", "Türkiye": "Turkey", "Czechia": "Czech Republic",
    "Ivory Coast": "Ivory Coast", "Vatican City": "Vatican City",
    "Eswatini": "Eswatini", "Cape Verde": "Cape Verde",
    "DR Congo": "Democratic Republic of the Congo",
    "Republic of the Congo": "Republic of the Congo", "Congo": "Republic of the Congo",
}

# Extra names people type. The first entry stays the canonical name.
ALIASES = {
    "United States": ["usa", "the usa", "us", "the us", "america", "the united states", "united states of america"],
    "United Kingdom": ["uk", "the uk", "britain", "great britain", "the united kingdom"],
    "Netherlands": ["holland", "the netherlands"],
    "Czech Republic": ["czechia"],
    "Turkey": ["turkiye"],
    "Ivory Coast": ["cote d'ivoire"],
    "Eswatini": ["swaziland"],
    "Myanmar": ["burma"],
    "Cape Verde": ["cabo verde"],
    "Democratic Republic of the Congo": ["dr congo", "drc", "congo kinshasa"],
    "Republic of the Congo": ["congo brazzaville", "congo republic"],
    "North Korea": ["dprk"],
    "South Korea": ["korea"],
    "United Arab Emirates": ["uae", "the uae", "emirates"],
    "Philippines": ["the philippines"],
    "Vatican City": ["the vatican", "vatican", "holy see"],
    "Timor-Leste": ["east timor"],
    "Central African Republic": ["the central african republic", "car"],
    "Bahamas": ["the bahamas"],
    "Gambia": ["the gambia"],
    "Maldives": ["the maldives"],
}

# Countries the dataset files under one continent that sit on two.
CONTINENTS = {
    "Russia": ["Europe", "Asia"], "Turkey": ["Asia", "Europe"],
    "Kazakhstan": ["Asia", "Europe"], "Egypt": ["Africa", "Asia"],
    "Azerbaijan": ["Asia", "Europe"], "Georgia": ["Asia", "Europe"],
}

# Short, sure answers beat the dataset's full lists for the commonest asks.
LANGUAGE = {
    "United States": ["English"], "United Kingdom": ["English"],
    "Canada": ["English", "French"], "India": ["Hindi", "English"],
    "Switzerland": ["German", "French", "Italian", "Romansh"],
    "Belgium": ["Dutch", "French", "German"], "China": ["Chinese"],
    "Brazil": ["Portuguese"], "Mexico": ["Spanish"], "Australia": ["English"],
    "South Africa": ["Zulu", "Xhosa", "Afrikaans", "English"],
    "Spain": ["Spanish"], "Pakistan": ["Urdu", "English"],
    "Philippines": ["Filipino", "English"], "Singapore": ["English", "Malay", "Mandarin", "Tamil"],
    "Nigeria": ["English"], "Kenya": ["Swahili", "English"],
    "Afghanistan": ["Pashto", "Dari"], "Ireland": ["English", "Irish"],
    "New Zealand": ["English", "Maori"], "Peru": ["Spanish", "Quechua"],
    "Bolivia": ["Spanish", "Quechua", "Aymara"], "Paraguay": ["Spanish", "Guarani"],
}

CAPITAL = {  # one name where the dataset gives several or an odd form
    "South Africa": ["Pretoria", "Cape Town", "Bloemfontein"],
    "Bolivia": ["Sucre", "La Paz"], "Netherlands": ["Amsterdam"],
    "Malaysia": ["Kuala Lumpur"], "Sri Lanka": ["Sri Jayawardenepura Kotte", "Colombo"],
    "Israel": ["Jerusalem"], "Palestine": ["Ramallah"], "Mongolia": ["Ulaanbaatar"],
}

CURRENCY = {"Micronesia": ["United States dollar"], "Palau": ["United States dollar"],
            "Marshall Islands": ["United States dollar"]}


def continent(x, name):
    if name in CONTINENTS:
        return CONTINENTS[name]
    r, sub = x["region"], x["subregion"]
    if r == "Americas":
        return ["South America"] if sub == "South America" else ["North America"]
    if r == "Oceania":
        return ["Oceania"]
    return [r]


def build_countries():
    raw = json.load(open(os.path.join(RAW, "countries.json")))
    keep = [x for x in raw if x.get("unMember") or x["name"]["common"] in ("Vatican City", "Palestine")]
    code = {}
    for x in keep:
        n = ascii_fold(x["name"]["common"])
        code[x["cca3"]] = RENAME.get(x["name"]["common"], RENAME.get(n, n))
    out = []
    for x in keep:
        name = code[x["cca3"]]
        dem = (x.get("demonyms") or {}).get("eng", {}).get("m", "")
        out.append({
            "name": name,
            "aliases": ALIASES.get(name, []),
            "official": ascii_fold(x["name"]["official"]),
            "capital": CAPITAL.get(name, [ascii_fold(c) for c in x["capital"]]),
            "continent": continent(x, name),
            "region": ascii_fold(x["subregion"]),
            "neighbours": sorted(code[b] for b in x["borders"] if b in code),
            "landlocked": bool(x["landlocked"]),
            "languages": LANGUAGE.get(name, [ascii_fold(v) for v in x["languages"].values()][:3]),
            "currency": CURRENCY.get(name, [ascii_fold(v["name"]) for v in x["currencies"].values()][:2]),
            "tld": [t for t in x["tld"] if t.isascii()][:1],
            "people": ascii_fold(dem),
            "area_km2": int(x.get("area") or 0),
        })
    # Land borders only: the dataset lists a few sea neighbours one way.
    nb = {c["name"]: set(c["neighbours"]) for c in out}
    for c in out:
        c["neighbours"] = sorted(n for n in c["neighbours"] if c["name"] in nb[n])
    out.sort(key=lambda c: c["name"])
    return out


# Phase at room temperature in the dataset is mostly right; category names
# get collapsed to the words a child would use.
KIND = {
    "alkali metal": "metal", "alkaline earth metal": "metal", "transition metal": "metal",
    "post-transition metal": "metal", "lanthanide": "metal", "actinide": "metal",
    "metalloid": "metalloid", "diatomic nonmetal": "nonmetal", "polyatomic nonmetal": "nonmetal",
    "reactive nonmetal": "nonmetal", "noble gas": "noble gas",
}


def build_elements():
    raw = json.load(open(os.path.join(RAW, "periodic.json")))["elements"]
    out = []
    for e in raw:
        if e["number"] > 118:
            continue
        cat = e["category"]
        kind = next((v for k, v in KIND.items() if k in cat), "metal" if "metal" in cat else "unknown")
        found = ascii_fold(e.get("discovered_by") or "")
        # Only named people: the field also holds dates and places ("5000 BC", "India").
        if re.search(r"\d|\bBC\b|Middle East|Ancient|Unknown", found) or len(found.split()) < 2:
            found = ""
        out.append({
            "name": e["name"].lower().replace("aluminium", "aluminum"),
            "symbol": e["symbol"],
            "number": e["number"],
            "kind": kind,
            "category": cat.replace("unknown, probably ", "").replace("unknown, predicted to be ", ""),
            "phase": (e.get("phase") or "").lower() if e["number"] <= 100 else "",  # superheavy: never observed in bulk
            "period": e["period"],
            "group": e.get("group"),
            "mass": round(float(e["atomic_mass"]), 3),
            "discovered_by": "" if found.lower().startswith(("ancient", "unknown", "prehistoric")) else found,
        })
    return out


def validate(countries, elements):
    errs = []
    names = {c["name"] for c in countries}
    for c in countries:
        if not c["capital"] or not c["currency"] or not c["languages"]:
            errs.append(f"{c['name']}: empty capital/currency/language")
        for n in c["neighbours"]:
            other = next(o for o in countries if o["name"] == n)
            if c["name"] not in other["neighbours"]:
                errs.append(f"{c['name']} borders {n} but not back")
        if c["landlocked"] and not c["neighbours"]:
            errs.append(f"{c['name']}: landlocked with no neighbours")
        for s in [c["name"], *c["capital"], *c["languages"], *c["currency"], c["people"]]:
            if not s.isascii():
                errs.append(f"non-ascii: {s}")
    if len(names) != len(countries):
        errs.append("duplicate country names")
    if [e["number"] for e in elements] != list(range(1, 119)):
        errs.append("elements not 1..118")
    by = {e["symbol"]: e for e in elements}
    for sym, name, phase in [("Au", "gold", "solid"), ("Hg", "mercury", "liquid"), ("O", "oxygen", "gas"),
                             ("Fe", "iron", "solid"), ("Br", "bromine", "liquid"), ("Al", "aluminum", "solid")]:
        if by[sym]["name"] != name or by[sym]["phase"] != phase:
            errs.append(f"element check failed: {sym} {by[sym]}")
    spot = {c["name"]: c for c in countries}
    for n, cap in [("Peru", "Lima"), ("France", "Paris"), ("Japan", "Tokyo"), ("Australia", "Canberra"),
                   ("Turkey", "Ankara"), ("Brazil", "Brasilia"), ("Canada", "Ottawa"), ("Nigeria", "Abuja")]:
        if spot[n]["capital"][0] != cap:
            errs.append(f"capital check failed: {n} {spot[n]['capital']}")
    return errs


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    countries, elements = build_countries(), build_elements()
    errs = validate(countries, elements)
    for e in errs:
        print("ERROR", e)
    json.dump(countries, open(os.path.join(OUT, "countries.json"), "w"), indent=1)
    json.dump(elements, open(os.path.join(OUT, "elements.json"), "w"), indent=1)
    print(f"{len(countries)} countries, {len(elements)} elements, {len(errs)} errors")
    sys.exit(1 if errs else 0)
