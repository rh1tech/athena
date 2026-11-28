import json, sys
from common import deep_us
from w_opp import OPP, SYN
from w_forms import IRR_PLURAL, REG_PLURAL, VERBS, ADJ, RHYME, DESCRIBE
OUT = sys.argv[1]

def pairs(text, sep):
    return [x.strip() for x in text.replace("\n", sep).split(sep) if x.strip()]

opp, seen = [], set()
for p in pairs(OPP, "|"):
    a, b = p.split()
    if frozenset((a, b)) in seen:
        continue
    seen.add(frozenset((a, b)))
    opp.append({"word": a, "opposite": b})

syn, seen = [], set()
for line in SYN.strip().splitlines():
    w, rest = line.split(":")
    if w in seen:
        continue
    seen.add(w)
    syn.append({"word": w.strip(), "synonyms": [s.strip() for s in rest.split(",")]})

def plurals(text, irregular, skip=()):
    out, seen = [], set()
    for p in pairs(text, ","):
        s, pl = p.split()
        if s in seen or s in skip:
            continue
        seen.add(s)
        d = {"singular": s, "plural": pl, "irregular": irregular}
        if s == "buffalo": d["alt"] = ["buffalo"]
        if s == "dwarf": d["alt"] = ["dwarves"]
        if s == "octopus": d["alt"] = ["octopi"]
        if s == "index": d["alt"] = ["indexes"]
        if s == "appendix": d["alt"] = ["appendixes"]
        if s == "cactus": d["alt"] = ["cactuses"]
        if s == "hoof": d["alt"] = ["hoofs"]
        if s == "scarf": d["alt"] = ["scarfs"]
        if s == "fish": d["alt"] = ["fishes"]
        out.append(d)
    return out

irr = plurals(IRR_PLURAL, True, skip={"penny"})
reg = plurals(REG_PLURAL, False, skip={s["singular"] for s in irr})

ALT_PAST = {"get": {"pp": ["gotten"]}, "dream": {"past": ["dreamt"], "pp": ["dreamt"]},
            "learn": {"past": ["learnt"], "pp": ["learnt"]}, "burn": {"past": ["burnt"], "pp": ["burnt"]},
            "spell": {"past": ["spelt"], "pp": ["spelt"]}, "smell": {"past": ["smelt"], "pp": ["smelt"]},
            "spill": {"past": ["spilt"], "pp": ["spilt"]}, "leap": {"past": ["leapt"], "pp": ["leapt"]},
            "lean": {"past": ["leant"], "pp": ["leant"]}, "dive": {"past": ["dived"]},
            "kneel": {"past": ["kneeled"], "pp": ["kneeled"]}, "prove": {"pp": ["proved"]},
            "light": {"past": ["lighted"], "pp": ["lighted"]}, "fit": {"past": ["fitted"], "pp": ["fitted"]},
            "sew": {"pp": ["sewed"]}, "mow": {"pp": ["mowed"]}, "shine": {"past": ["shined"], "pp": ["shined"]}}

verbs, seen = [], set()
for p in pairs(VERBS, "|"):
    b, past, pp = p.split()
    if b in seen:
        continue
    seen.add(b)
    reg_ed = past.endswith("ed") and past == pp and b not in ("bleed", "breed", "feed", "shed", "speed")
    d = {"base": b, "past": past.split("/") if "/" in past else past, "past_participle": pp,
         "irregular": not reg_ed}
    if b in ALT_PAST:
        d["alt"] = ALT_PAST[b]
    verbs.append(d)

adj, seen = [], set()
for p in pairs(ADJ, "|"):
    w = p.split()
    if w[0] in seen:
        continue
    seen.add(w[0])
    if len(w) == 3:
        d = {"word": w[0], "comparative": w[1], "superlative": w[2]}
    else:  # "beautiful more beautiful most beautiful"
        d = {"word": w[0], "comparative": " ".join(w[1:3]), "superlative": " ".join(w[3:5])}
    if w[0] == "far": d["alt"] = {"comparative": ["further"], "superlative": ["furthest"]}
    if w[0] == "clever": d["alt"] = {"comparative": ["more clever"], "superlative": ["most clever"]}
    if w[0] == "friendly": d["alt"] = {"comparative": ["more friendly"], "superlative": ["most friendly"]}
    adj.append(d)

rhy, seen = [], set()
for p in pairs(RHYME, "|"):
    w, rest = p.split(":")
    if w in seen:
        continue
    seen.add(w)
    rhy.append({"word": w.strip(), "rhymes": [r.strip() for r in rest.split(",")]})

desc, seen = [], set()
for line in DESCRIBE.strip().splitlines():
    w, d = line.split(":", 1)
    if w in seen:
        continue
    seen.add(w)
    desc.append({"word": w.strip(), "meaning": d.strip()})

out = deep_us({"opposites": opp, "synonyms": syn, "plurals": irr + reg, "verbs": verbs,
               "adjectives": adj, "rhymes": rhy, "describe": desc})
json.dump(out, open(OUT + "/words.json", "w"), indent=1)
print({k: len(v) for k, v in out.items()})
