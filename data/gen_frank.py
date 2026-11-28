"""Questions about FRANK itself, from the website (data/extract_frank.py).

frank_qa(seed, reps) -> (conversations [(cat, [(user, bot), ...])], eval items)

Boards, firmware, FRANK OS and the site's general pages, as short answers in
the site's own words; plus a few turns of ATHENA describing where it runs.
The split follows gen_qa.py's: every relation keeps ~20% of its wordings for
eval only, and ~5% of the facts are never asked in training (combo). Those
are not in the pretraining text either, so combo here measures guessing from
neighbouring facts, not recall. About a third of the training conversations
ask 2-3 things about one board or firmware in a row (the contrast idea).
Its own random.Random(seed + 41..): nothing here moves gen_qa's eval files.
"""
import json
import os
import random
import re

HERE = os.path.dirname(os.path.abspath(__file__))
FACTS = os.path.join(HERE, "facts", "frank")


def _load(name):
    p = os.path.join(FACTS, name + ".json")
    return json.load(open(p)) if os.path.exists(p) else None


def _list(xs):
    xs = [x for x in xs if x]
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1] if xs else ""


def _short(text, limit=420):
    """whole sentences up to about `limit` characters"""
    out = ""
    for s in re.split(r"(?<=[.!?])\s+", text.strip()):
        if out and len(out) + len(s) + 1 > limit:
            break
        out = (out + " " + s).strip()
    return out if out else text[:limit]


def _sentence(s):
    s = s.strip()
    return s if s[-1:] in ".!?" else s + "."


VIDEO = {"HDMI": "HDMI", "VGA": "VGA", "COMPOSITE": "composite video", "SOFTCOMPOSITE": "software composite video",
         "TFT": "a TFT display"}

# relation -> (question templates, answer templates). {x}: the subject as asked; {X}: its proper name.
B = {
    "b_what": (["what is {x}", "what is the {x}", "tell me about {x}", "describe {x}", "what's {x}",
                "what can you tell me about {x}", "what is the {x} board", "what kind of board is {x}"],
               ["{desc}"]),
    "b_more": (["tell me more about {x}", "what else can you tell me about {x}", "give me details about {x}",
                "more about {x}"], ["{intro}"]),
    "b_pcb": (["how big is {x}", "what size is {x}", "what is the pcb size of {x}", "how large is the {x} board",
               "what are the dimensions of {x}", "{x} pcb size"],
              ["The {X} PCB is {pcb}.", "{pcb}."]),
    "b_mcu": (["which chip does {x} use", "what microcontroller is on {x}", "what mcu does {x} use",
               "what is the processor of {x}", "what cpu does {x} have", "what chip is {x} built around"],
              ["{X} uses {compute}.", "{compute}."]),
    "b_video": (["what video output does {x} have", "which video outputs does {x} support",
                 "how do i connect {x} to a screen", "what display outputs does {x} have", "{x} video output"],
                ["{X} has {video}.", "{video}."]),
    "b_hdmi": (["does {x} have hdmi", "can i use hdmi with {x}", "is there hdmi on {x}", "does {x} support hdmi"], ["{a}"]),
    "b_vga": (["does {x} have vga", "can i use a vga monitor with {x}", "is there vga on {x}", "does {x} support vga"], ["{a}"]),
    "b_psram": (["does {x} have psram", "is there psram on {x}", "does {x} come with psram", "has {x} got psram"], ["{a}"]),
    "b_wifi": (["does {x} have wifi", "does {x} have wi-fi", "can {x} connect to wifi", "is there wifi on {x}"], ["{a}"]),
    "b_ps2": (["does {x} have a ps/2 port", "can i plug a ps/2 keyboard into {x}", "does {x} have ps/2",
               "is there a ps/2 port on {x}"], ["{a}"]),
    "b_pad": (["does {x} have gamepad ports", "can i plug a joystick into {x}", "does {x} have db9 gamepad ports",
               "are there joystick ports on {x}"], ["{a}"]),
    "b_best": (["what is {x} good for", "what is {x} best for", "who is {x} for", "why choose {x}",
                "why would i pick {x}"], ["{best}"]),
    "b_feat": (["what does {x} have", "what is on {x}", "list the features of {x}", "what are the features of {x}",
                "what comes on the {x} board"], ["{X} has: {feat}.", "{feat}."]),
    "b_part": (["what {s} does {x} use", "which {s} is on {x}", "what is the {s} of {x}", "{s} on {x}",
                "tell me about the {s} on {x}", "what part is the {s} on {x}"],
               ["The {s} on {X} is {comp}{why}.", "{comp}{why}."]),
    "b_flash": (["how do i flash {x}", "how do i put firmware on {x}", "how do i install firmware on {x}",
                 "how do i update the firmware on {x}", "how do i load a uf2 on {x}"], ["{flash}"]),
    "b_boot": (["how do i start {x} the first time", "how do i set up {x}", "first boot of {x}",
                "how do i get started with {x}", "what do i do first with {x}"], ["{boot}"]),
    "b_compat": (["what firmware runs on {x}", "which firmware works on {x}", "can {x} run frank firmware",
                  "what can i run on {x}"], ["{compat}"]),
    "b_cannot": (["what can't {x} do", "what does {x} not support", "what are the limits of {x}"], ["{cannot}"]),
}
F = {
    "f_what": (["what is {x}", "what does {x} do", "tell me about {x}", "describe {x}", "what's {x}",
                "what is the {x} firmware", "what does {x} emulate", "explain {x}"], ["{desc}"]),
    "f_boards": (["which boards does {x} run on", "what does {x} run on", "which board do i need for {x}",
                  "is {x} for m1 or m2", "what hardware does {x} need", "where does {x} run"],
                 ["{X} is built for {compat}.", "{compat}."]),
    "f_video": (["what video does {x} output", "which video outputs does {x} support", "what display does {x} use",
                 "how does {x} show the picture"], ["{X} outputs {video}.", "{video}."]),
    "f_audio": (["what audio does {x} use", "how does {x} output sound", "which sound outputs does {x} support"],
                ["{X} plays sound over {audio}.", "{audio}."]),
    "f_psram": (["does {x} need psram", "does {x} require psram", "is psram needed for {x}",
                 "can i run {x} without psram", "how much psram does {x} need"], ["{a}"]),
    "f_repo": (["where is the source code of {x}", "where is {x} on github", "where can i find {x}",
                "what is the repository of {x}", "github of {x}"], ["The source of {X} is at {repo}.", "{repo}"]),
    "f_get": (["where can i download {x}", "how do i get {x}", "where are the releases of {x}", "download {x}"],
              ["{X} releases are at {url}.", "{url}"]),
    "f_dev": (["who made {x}", "who wrote {x}", "who is the developer of {x}", "who created {x}", "who ported {x}"],
              ["{X} is by {dev}.", "{dev}."]),
    "f_feat": (["what are the features of {x}", "what can {x} do", "{x} features", "what is special about {x}"],
               ["{feat}"]),
    "f_which": (["which firmware emulates {n}", "is there a {n} emulator for frank", "how can i play {n} on frank",
                 "what firmware runs {n} on frank", "can frank run {n}", "which frank firmware is for {n}"],
                ["{ids}.", "For {n} there is {ids}."]),
}
O = {
    "o_cmd": (["what does the {c} command do in frank os", "what is {c} in frank os", "{c} command in frank os",
               "what does {c} do in the frank os shell", "explain the {c} command in frank os"],
              ["{C}: {d}", "In FRANK OS, {c}: {d}"]),
    "o_cmd_rev": (["how do i {d} in frank os", "which command do i use to {d} in frank os",
                   "what command will {d} in frank os"], ["Use {c}.", "The {c} command."]),
    "o_key": (["what does {k} do in frank os", "what is {k} in frank os", "what happens when i press {k} in frank os",
               "{k} in frank os"], ["{k}: {d}", "In FRANK OS, {k} will {dl}."]),
    "o_key_rev": (["how do i {dl} in frank os", "what is the shortcut to {dl} in frank os",
                   "which keys {dl} in frank os"], ["Press {k}.", "{k}."]),
    "o_var": (["what is the {v} variable in frank os", "what does {v} mean in frank os", "{v} variable in frank os"],
              ["{v}: {d}"]),
    "o_term": (["what is {t} in frank os", "what does {t} do in frank os", "explain {t} in frank os"], ["{t}: {d}"]),
    "o_sec": (["tell me about {h} in frank os", "how does {h} work in frank os", "{h} in frank os",
               "what about {h} in frank os"], ["{text}"]),
}
G = {
    "g_q": ([], ["{text}"]),             # the site's own question headers ("Is it hard to build?")
    "g_sec": (["tell me about {h} {where}", "what about {h} {where}", "{h} {where}", "what can you tell me about {h} {where}"],
              ["{text}"]),
    "g_fw": (["which firmware is there for {h} on frank", "what {h} firmware runs on frank",
              "list the {h} firmware for frank"], ["{ids}."]),
}
FIXED = [   # (cat, questions, answer, keys): stated on the site's about and license pages
    ("frank_info", ["what is frank", "what is the frank board", "what is a frank board", "tell me about frank",
                    "what is frank in retro computing", "what is frank hardware"], "{about}", ["RP2350"]),
    ("frank_info", ["why is it called frank", "why is frank called frank", "where does the name frank come from",
                    "what does frank stand for"], "{name}", ["Frankenstein"]),
    ("frank_info", ["what is the murmulator", "what is murmulator", "how is frank related to the murmulator",
                    "where does frank come from"],
     "FRANK started as a fork of the Murmulator project by Alex Ekb.", ["Murmulator"]),
    ("frank_info", ["who made frank", "who makes frank", "who designed frank", "who is the author of frank",
                    "who created the frank boards"], "FRANK is made by Mikhail Matveev (rh1tech).", ["Matveev"]),
    ("frank_info", ["how much does frank cost", "how much does a frank board cost", "is frank expensive",
                    "what does it cost to build a frank"], "The simplest FRANK board costs around $20 in parts.",
     ["20"]),
    ("frank_info", ["what license is frank under", "is frank open source", "what is the license of frank",
                    "can i build my own frank"], "{license}", ["GPL"]),
    ("frank_info", ["what chip is frank built around", "which microcontroller does frank use",
                    "what is inside frank"], "FRANK is built around the Raspberry Pi RP2350.", ["RP2350"]),
]
SELF = [    # ATHENA on where it runs (training only, plus eval wordings)
    (["what board are you running on", "what are you running on", "what hardware are you running on",
      "what computer are you on", "where do you run"],
     "I am running on a FRANK board, on an RP2350 microcontroller."),
    (["what chip are you running on", "what processor do you use", "what cpu are you"],
     "I run on an RP2350 microcontroller with two Cortex-M33 cores."),
    (["how much memory do you have", "where do you keep your memory", "how big is your memory"],
     "My weights sit in 8 MB of PSRAM and in the flash of a FRANK board."),
    (["are you running on frank", "do you run on a frank board", "is this a frank board"],
     "Yes. I am ATHENA, and I run on a FRANK board."),
    (["who made you", "who built you", "who created athena"],
     "I was made by Mikhail Matveev to run on FRANK boards."),
    (["what is athena", "are you athena", "tell me about athena"],
     "I am ATHENA, a tiny neural network that runs on a FRANK RP2350 board."),
]


def _facts():
    """[(cat, entity, rel, kw, keys)] plus (cat, entity, questions, answer, keys) for fixed sets"""
    items = []
    boards = _load("boards") or []
    for b in boards:
        n = b["name"]
        names = [n.lower()] + b["aliases"]
        base = {"names": names, "X": n}
        add = lambda r_, keys, **kw: items.append(("frank_board", n, r_, {**base, **kw}, keys))
        mcu = re.findall(r"RP2350[AB]?|RP2040|PGA2350|Pico 2|Pico|YM2149|Z80|8086", b["compute"])
        add("b_what", mcu[:1] or [n], desc=b["description"])
        if b["intro"]:
            add("b_more", mcu[:1] or [n], intro=_short(b["intro"][0], 520))
        add("b_pcb", [b["pcb"].split()[0]], pcb=b["pcb"])
        add("b_mcu", mcu[:1] or [b["compute"].split()[0]], compute=b["compute"])
        vids = [VIDEO.get(v.upper(), v) for v in b["video"]]
        if vids:
            add("b_video", [b["video"][0]], video=_list(vids))
        has = {v.upper() for v in b["video"]}
        if b["category"] not in ("accessory",):
            for rel, flag, what in [("b_hdmi", "HDMI" in has, "HDMI"), ("b_vga", "VGA" in has, "VGA"),
                                    ("b_psram", b["psram"], "PSRAM"), ("b_wifi", b["wifi"], "WiFi"),
                                    ("b_ps2", b["ps2"], "a PS/2 port"), ("b_pad", b["gamepad"], "gamepad ports")]:
                a = f"Yes, {n} has {what}." if flag else f"No, {n} has no {what.replace('a PS/2 port', 'PS/2 port')}."
                add(rel, ["yes" if flag else "no"], a=a)
        add("b_best", mcu[:1] or [n], best=b["best_for"])
        if b["features"]:
            add("b_feat", [b["features"][0].split()[0]], feat=_list([f.rstrip(".") for f in b["features"][:4]]))
        seen = set()
        for p in b["parts"]:
            s = re.sub(r"\s*\(([^)]*)\)", r" \1", p["subsystem"]).strip().lower()
            if s in seen or not p["component"]:
                continue
            seen.add(s)
            pu = p["purpose"].rstrip(".")
            if pu[:2].istitle():                       # "Main core" -> "main core"; "LDO ..." stays
                pu = pu[0].lower() + pu[1:]
            why = f", for {pu}" if pu else ""
            items.append(("frank_board", n, "b_part", {**base, "s": s, "comp": p["component"], "why": why},
                          [re.split(r"[\s,(]", p["component"])[0]]))
        steps = b["first_boot"][:3] if b["first_boot"] else ([b["first_boot_text"]] if b["first_boot_text"] else [])
        if steps:
            add("b_boot", [re.findall(r"[A-Za-z0-9]{3,}", steps[0])[0]],
                boot=_short(" ".join(_sentence(s) for s in steps), 520))
        flash = [s for s in (b["first_boot"] or []) if re.search(r"BOOT|\.uf2|picotool", s)]
        if flash:
            add("b_flash", ["uf2" if ".uf2" in flash[0] else "BOOT"], flash=_short(" ".join(_sentence(s) for s in flash[:2]), 520))
        if b["firmware_compat"]:
            add("b_compat", [n.split()[-1]], compat=_short(b["firmware_compat"]))
        if b["cannot"]:
            add("b_cannot", [n], cannot=_short(b["cannot"]))

    fws = _load("firmware") or []
    by_platform = {}
    for f in fws:
        x = f["id"]
        names = [x] + ([f["name"].lower()] if f["name"].lower() != x and len(f["name"]) < 40 else [])
        base = {"names": names, "X": x}
        add = lambda r_, keys, **kw: items.append(("frank_fw", x, r_, {**base, **kw}, keys))
        desc = f.get("summary") or f["description"]
        word = re.findall(r"[A-Z][A-Za-z0-9+]{2,}", f["name"]) or [x]
        add("f_what", word[:1], desc=_short(desc))
        if f["compat"]:
            add("f_boards", [f["compat"][0]], compat=_list(f["compat"]))
        if f["video"]:
            add("f_video", [f["video"][0]], video=_list([VIDEO.get(v.upper(), v) for v in f["video"]]))
        if f.get("audio"):
            add("f_audio", [f["audio"][0]], audio=_list(f["audio"]))
        a = {"required": f"Yes, {x} needs 8 MB of PSRAM.", "optional": f"PSRAM is optional for {x}.",
             "none": f"No, {x} does not need PSRAM."}[f["psram"]]
        add("f_psram", ["yes" if f["psram"] == "required" else "optional" if f["psram"] == "optional" else "no"], a=a)
        if f["repo"]:
            add("f_repo", [f["repo"].rstrip("/").split("/")[-1]], repo=f["repo"])
        if f.get("releases"):
            add("f_get", ["releases"], url=f["releases"])
        if f.get("developer"):
            add("f_dev", [f["developer"].split(",")[0]], dev=f["developer"])
        if f.get("highlights"):
            add("f_feat", [x], feat=" ".join(_sentence(h) for h in f["highlights"][:3]))
        if f["category"] in ("console", "computer", "game") and "/" not in x:
            plat = re.sub(r"\s*\((?:dendy|murmulator|standalone|pico-\w+|tecnocat|emu80)\)", "", f["name"], flags=re.I)
            for p in re.split(r"\s*/\s*|,\s*", re.sub(r"[()]", "/", plat)):
                p = p.strip().lower()
                if len(p) > 2 and not p.startswith(("frank-", "pico-", "zx spectrum (")):
                    by_platform.setdefault(p, []).append(x)
    for p, ids in sorted(by_platform.items()):
        items.append(("frank_fw", "platform:" + p, "f_which", {"names": [p], "X": p, "n": p, "ids": _list(sorted(set(ids)))},
                      sorted(set(ids))[:1]))

    os_ = _load("frankos") or {}
    for r in os_.get("commands", []) + os_.get("mos2", []):
        for c in [c.strip() for c in r["cmd"].split("/")]:
            d = _sentence(r["desc"])
            kw = {"names": [c], "X": c, "c": c, "C": c, "d": d}
            items.append(("frank_os", "cmd:" + c, "o_cmd", kw, [c]))
            first = r["desc"].split(".")[0]
            if re.match(r"^(List|Change|Display|Copy|Move|Remove|Delete|Create|Make|Show|Print|Clear|Run|Exit|Edit|Find|Set)\b",
                        first) and len(first) < 50:
                items.append(("frank_os", "cmd:" + c, "o_cmd_rev", {**kw, "names": [first.lower()], "d": first.lower()}, [c]))
    for r in os_.get("shortcuts", []):
        d, k = r["desc"].rstrip("."), r["keys"]
        dl = d[0].lower() + d[1:]
        kw = {"names": [k.lower()], "X": k, "k": k, "d": _sentence(d), "dl": dl}
        items.append(("frank_os", "key:" + k, "o_key", kw, [k.split()[0]]))
        if re.match(r"^(Toggle|Open|Cycle|Close|Switch|Show|Minimize|Maximize|Lock|Take|Copy|Paste|Cut|Undo)\b", d):
            items.append(("frank_os", "key:" + k, "o_key_rev", {**kw, "names": [dl]}, [k.split()[0]]))
    for r in os_.get("variables", []):
        items.append(("frank_os", "var:" + r["name"], "o_var",
                      {"names": [r["name"].lower()], "X": r["name"], "v": r["name"], "d": _sentence(r["desc"])}, [r["name"]]))
    for r in os_.get("terms", []):
        if len(r["term"]) < 40 and r["desc"] and re.match(r"^[A-Za-z_]", r["term"]):   # names, not index ranges
            items.append(("frank_os", "term:" + r["term"], "o_term",
                          {"names": [r["term"].lower()], "X": r["term"], "t": r["term"], "d": _sentence(r["desc"])},
                          [r["term"].split()[0]]))
    for s in os_.get("sections", []):
        if len(s["text"]) > 40:
            h = s["header"].lower()
            items.append(("frank_os", "sec:" + h, "o_sec", {"names": [h], "X": s["header"], "h": h, "text": _short(s["text"])},
                          [w for w in re.findall(r"[A-Za-z0-9]{4,}", s["text"])][:1] or [h]))

    for g in _load("general") or []:
        h, text = g["header"], g["text"]
        if g["page"] == "license":
            continue
        if h.endswith("?") and text:
            q = h.rstrip("?").lower()
            items.append(("frank_info", "q:" + q, "g_q", {"names": [q], "X": h, "qs": [q, q + "?", "tell me: " + q],
                                                        "text": _short(text)},
                          [w for w in re.findall(r"[A-Z][A-Za-z0-9]{2,}", text)][:1] or ["FRANK"]))
        elif text and g["page"] not in ("about",):
            hl = h.lower()
            where = "" if g["level"] == 1 else {"hecate_firmware": "in the hecate firmware",
                                                "archive": "in the frank archive"}.get(g["page"], "on frank")
            items.append(("frank_info", "sec:" + g["page"] + ":" + hl, "g_sec",
                          {"names": [hl], "X": h, "h": hl, "where": where, "text": _short(text)},
                          [w for w in re.findall(r"[A-Z][A-Za-z0-9-]{2,}", text) if w != "FRANK"][:1] or [hl]))
        if g["firmware"]:
            hl = h.lower()
            items.append(("frank_info", "fw:" + hl, "g_fw", {"names": [hl], "X": h, "h": hl, "ids": _list(g["firmware"])},
                          g["firmware"][:1]))

    gen = {x["header"]: x["text"] for x in _load("general") or [] if x["page"] == "about"}
    lic = next((x["text"] for x in _load("general") or [] if x["page"] == "license" and x["header"] == "License"), "")
    about = gen.get("About FRANK", "")
    first, _, rest = about.partition(". ")
    name_s = next((s for s in re.split(r"(?<=[.!?])\s+", about) if "Frankenstein" in s), "")
    fixed = {"about": _short(about, 360), "name": name_s, "license": lic}
    for cat, qs, a, keys in FIXED:
        txt = a.format(**fixed)
        if txt.strip():
            items.append((cat, "fixed:" + qs[0], "fixed", {"names": [qs[0]], "X": qs[0], "qs": qs, "text": txt}, keys))
    for qs, a in SELF:
        items.append(("frank_self", "self:" + qs[0], "self", {"names": [qs[0]], "X": qs[0], "qs": qs, "text": a},
                      [re.findall(r"FRANK|RP2350|PSRAM|ATHENA|Matveev", a)[0]]))
    return items


def _templates(rel):
    for tab in (B, F, O, G):
        if rel in tab:
            return tab[rel]
    return None


def frank_qa(seed=1, reps=32):
    rng = random.Random(seed + 41)
    items = _facts()
    # every relation keeps ~20% of its wordings for eval (fixed/self/g_q: per item)
    split = {}
    for tab in (B, F, O, G):
        for rel, (qs, _) in tab.items():
            qs = qs[:]
            rng.shuffle(qs)
            k = max(1, round(len(qs) * 0.2)) if len(qs) >= 3 else 0
            split[rel] = (qs[k:], qs[:k])

    def fill(t, kw, x):
        kw = dict(kw, x=x)
        return t.format(**kw).strip()

    convs, evals, by_ent = [], [], {}
    crng = random.Random(seed + 42)
    for cat, ent, rel, kw, keys in items:
        if rel in ("fixed", "self", "g_q"):
            qs = kw["qs"][:]
            crng.shuffle(qs)
            k = 1 if len(qs) >= 3 else 0
            tr, ev = qs[k:], qs[:k]
            answers = [kw["text"]]
            qfn = lambda t, kw=kw: t
        else:
            tr, ev = split[rel]
            qa = _templates(rel)[1]
            answers = [fill(a, kw, kw["X"]) for a in qa]
            qfn = lambda t, kw=kw: fill(t, kw, crng.choice(kw["names"]))
        held = rel not in ("self", "fixed") and crng.random() < 0.05
        if held:
            evals.append({"cat": cat, "kind": "combo", "q": qfn(crng.choice(tr)).lower(), "keys": keys})
            continue
        for t in ev:
            evals.append({"cat": cat, "kind": "wording", "q": qfn(t).lower(), "keys": keys})
        evals.append({"cat": cat, "kind": "taught", "q": qfn(crng.choice(tr)).lower(), "keys": keys})
        n = reps if rel not in ("o_term",) else max(4, reps // 4)     # API trivia: fewer copies
        for _ in range(n):
            turn = (qfn(crng.choice(tr)), crng.choice(answers))
            by_ent.setdefault(ent, []).append((cat, turn))
    # a third of each entity's turns as 2-3-question conversations about it, the rest one by one
    for ent, turns in by_ent.items():
        crng.shuffle(turns)
        k = len(turns) // 3
        i = 0
        while i < k and len(turns) >= 2:
            m = crng.choice([2, 2, 3])
            grp = turns[i:i + m]
            if len({t[1][0] for t in grp}) == len(grp):
                convs.append((grp[0][0], [t[1] for t in grp]))
            i += m
        for c, t in turns[i:]:
            convs.append((c, [t]))
    return convs, evals


if __name__ == "__main__":
    from collections import Counter
    convs, evals = frank_qa()
    turns = [t for _, ts in convs for t in ts]
    print(len(convs), "conversations,", len(turns), "turns,", len(evals), "eval items")
    print(Counter(c for c, _ in convs))
    print(Counter(e["kind"] for e in evals))
    rng = random.Random(3)
    for c, ts in rng.sample(convs, 20):
        print(c, ts)
