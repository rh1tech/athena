#!/usr/bin/env python3
"""The FRANK website (frank.rh1.tech repo) as a fact DB for data/gen_frank.py.

  python3 data/extract_frank.py [/path/to/frank.rh1.tech]   -> data/facts/frank/*.json
  python3 data/extract_frank.py [site] --lang ru             -> data/facts/frank_ru/*.json

The TypeScript tables (src/data/boards.ts, firmware.ts,
firmware-source.ts) and the content pages (src/content/data/*-en-us.js,
src/content/boards/*.md) are read through data/frank_dump.mjs (the site's
own TypeScript transpiles them; node runs them), then cleaned here: HTML and
Markdown stripped, ASCII-folded. Re-run when the site changes; validate()
refuses empty, non-ASCII or duplicate facts.

--lang ru (ATHENA-RU) reads the site's Russian pages instead (*-ru-ru.js,
*.ru.md, src/i18n/locales/ru.ts, firmware-source's *Ru fields): the same
facts, kept in the board's Russian character set (textnorm.norm_ru) rather
than ASCII-folded; section and column names are matched in Russian (H).

Facts are the site's own words. Left out on purpose: boards the site hides
(`disabled`), the author's personal biography (birthplace, home town) and
e-mail addresses, code samples, and the GPL text itself.
"""
import html
import json
import os
import re
import subprocess
import sys
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "facts", "frank")
sys.path.insert(0, HERE)
from textnorm import norm, norm_ru  # noqa: E402

FOLD = {"×": "x", "²": "2", "³": "3", "Ø": "O", "ø": "o", "°": " degrees",
        "→": "->", "←": "<-", "≤": "<=", "≥": ">=", "µ": "u", "μ": "u",
        "≈": "~", "±": "+/-", "•": "-", "·": "-", "™": "", "®": "", "©": "(c)",
        "‑": "-", "‒": "-", "−": "-", "½": "1/2", "⅓": "1/3", "¼": "1/4"}


LANG = "en"
# the site's section and column names, per language
H = {
    "en": {"parts": ("What's on the board",), "first": ("First boot", "Firmware and usage", "Usage", "Use with"),
           "compat": ("Firmware compatibility",), "cannot": lambda k: k.startswith("What") and "cannot" in k,
           "sub": ("Subsystem", "Block"), "comp": ("Component(s)", "Component", "Part"), "purpose": "Purpose",
           "pshell": "PShell", "mos2": "MOS2", "vars": "System Variables",
           "skip": {"Author", "Interested?", "Full GPL v3 text", "Building", "Source and license", "Pin configuration"},
           "license": ("License", "Summary"), "summary": "summaryEn", "excerpt": "excerptEn", "highlights": "highlightsEn"},
    "ru": {"parts": ("Состав платы",), "first": ("Первый запуск", "Прошивка и использование", "Использование"),
           "compat": ("Совместимость прошивок",), "cannot": lambda k: k.startswith(("Ограничения", "Чего")),
           "sub": ("Подсистема", "Блок"), "comp": ("Компонент(ы)", "Компонент", "Деталь"), "purpose": "Назначение",
           "pshell": "Встроенные команды PShell", "mos2": "MOS2", "vars": "Системные переменные",
           "skip": {"Автор", "Интересно?", "Полный текст GPL v3", "Сборка", "Исходный код и лицензия", "Распиновка"},
           "license": ("Лицензия", "Кратко"), "summary": "summaryRu", "excerpt": "excerptRu", "highlights": "highlightsRu"},
}


def fold(s):
    if LANG != "en":
        return fold_ru(s)
    s = norm(html.unescape(s))
    s = "".join(FOLD.get(c, c) for c in s)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", s).strip()


def fold_ru(s):
    """Russian text in the board's character set: symbols spelled out, anything else dropped"""
    s = html.unescape(s)
    s = "".join(FOLD.get(c, c) for c in s).replace(" degrees", " градусов")
    s = norm_ru_loose(s)
    return re.sub(r"\s+", " ", s).strip()


def norm_ru_loose(s):
    from textnorm import FOLD_RU, FOLD_RU_RE, RU_OK_RE
    s = FOLD_RU_RE.sub(lambda m: FOLD_RU[m.group(0)], s)
    s = unicodedata.normalize("NFC", s)
    # letters with accents lose them (é -> e); what is still outside the set goes
    out = []
    for c in s:
        if RU_OK_RE.fullmatch(c):
            out.append(c)
        else:
            d = unicodedata.normalize("NFKD", c).encode("ascii", "ignore").decode()
            out.append(d if d else " ")
    return "".join(out)


def clean_html(s):
    s = re.sub(r"<br\s*/?>", " ", s)
    s = re.sub(r"<[^>]+>", "", s)
    return fold(s)


def clean_md(s):
    s = re.sub(r"<[^>]+>", " ", s)                       # inline HTML (images, <p>)
    s = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", s)           # images
    s = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", s)       # links -> their text
    s = re.sub(r"[*_`]{1,3}([^*_`]+)[*_`]{1,3}", r"\1", s)
    s = s.replace("`", "")
    s = re.sub(r"^\s*>\s?", "", s, flags=re.M)
    return fold(s)


def emoji_free(s):
    return re.sub(r"^[^A-Za-z0-9А-Яа-яЁё(\"']+", "", s).strip()


# ---- boards -------------------------------------------------------------------

def md_sections(md):
    """(title, intro paragraphs, {section: text}) of a board page"""
    title = re.search(r"^# (.+)$", md, re.M).group(1).strip()
    parts = re.split(r"^## ", md, flags=re.M)
    head, secs = parts[0], {}
    for p in parts[1:]:
        name, _, body = p.partition("\n")
        secs[name.strip()] = body
    intro = []
    for block in re.split(r"\n\s*\n", head.split("\n", 1)[1]):
        b = block.strip()
        if not b or b.startswith(("<", "- ", "|", "#", ">")):
            continue
        intro.append(clean_md(b))
    return title, intro, secs


def md_table(body):
    rows = [l for l in body.splitlines() if l.strip().startswith("|")]
    if len(rows) < 3:
        return []
    head = [c.strip() for c in rows[0].strip().strip("|").split("|")]
    out = []
    for l in rows[2:]:
        cells = [clean_md(c) for c in l.strip().strip("|").split("|")]
        if len(cells) == len(head):
            out.append(dict(zip(head, cells)))
    return out


def md_steps(body):
    steps, cur = [], None
    for l in body.splitlines():
        m = re.match(r"^\s*\d+\.\s+(.*)", l)
        if m:
            if cur: steps.append(cur)
            cur = m.group(1)
        elif cur is not None and l.startswith("   ") and l.strip():
            cur += " " + l.strip()
        elif cur is not None and not l.strip():
            steps.append(cur); cur = None
    if cur: steps.append(cur)
    return [clean_md(s) for s in steps]


def md_text(body):
    """the first plain paragraph of a section"""
    for block in re.split(r"\n\s*\n", body):
        b = block.strip()
        if b and not b.startswith(("|", "<", "```", "#")):
            if b.startswith(("- ", "* ")):
                return clean_md(" ".join(x.strip()[2:] for x in b.splitlines() if x.strip()[:2] in ("- ", "* ")))
            return clean_md(b)
    return ""


ALIASES = {"frank": ["frank board", "the frank board", "original frank"], "frank_next": ["next", "the frank next"],
           "megafrank": ["mega frank"], "minifrank": ["mini frank"], "microfrank": ["micro frank"],
           "zerofrank": ["zero frank"], "oldskool": ["old skool", "oldskool frank"], "frank_pga": ["frank pga2350"],
           "frank_core2u": ["core 2u", "frank core2u"], "frank_core2_proto": ["core 2 proto", "frank core2 proto"],
           "nyx": ["the nyx module", "nyx module"], "turbosound": ["turbo sound", "the turbosound module"],
           "hecate": ["the hecate board"]}


def build_boards(d):
    out = []
    for b in d["boards"]:
        if b.get("disabled"):
            continue
        md = d["board_pages"].get(b["id"], "")
        title, intro, secs = md_sections(md) if md else (b["name"], [], {})
        parts = []
        h = H[LANG]
        for k, v in secs.items():
            if k.startswith(h["parts"]):
                for r in md_table(v):
                    sub = next((r[c] for c in h["sub"] if r.get(c)), None) or next(iter(r.values()))
                    comp = next((r[c] for c in h["comp"] if r.get(c)), "")
                    if sub and comp:
                        parts.append({"subsystem": sub, "component": comp, "purpose": r.get(h["purpose"], "")})
        first = next((v for k, v in secs.items() if k.startswith(h["first"])), "")
        compat = next((v for k, v in secs.items() if k.startswith(h["compat"])), "")
        cannot = next((v for k, v in secs.items() if h["cannot"](k)), "")
        tr = d.get("i18n", {}).get("translation", {})
        t = lambda key, en: tr.get(f"boards.{b['id']}.{key}") or en
        feats = [tr.get(f"boards.{b['id']}.features.{i}") or f for i, f in enumerate(b["features"])]
        out.append({
            "id": b["id"], "name": fold(b["name"]), "aliases": ALIASES.get(b["id"], []),
            "tagline": fold(t("tagline", b["tagline"])),
            "description": fold(t("description", "" if LANG != "en" else b["description"])) or (intro[0] if intro else ""),
            "intro": intro[:2], "pcb": fold(b["pcbSize"]), "compute": fold(b["compute"]),
            "best_for": fold(t("bestFor", b["bestFor"])), "features": [fold(f) for f in feats],
            "video": b["videoOutputs"], "psram": bool(b["hasPSRAM"]), "wifi": bool(b["hasWiFi"]),
            "gamepad": bool(b["hasGamepad"]), "ps2": bool(b["hasPS2"]), "category": b["category"],
            "parts": parts, "first_boot": md_steps(first) if first else [],
            "first_boot_text": md_text(first) if first and not md_steps(first) else "",
            "firmware_compat": md_text(compat), "cannot": md_text(cannot),
        })
    return out


# ---- firmware -------------------------------------------------------------------

PAGE_CAT = {"fw_consoles": "console", "fw_games": "game", "fw_homecomputers": "computer", "fw_ibmpc": "computer",
            "fw_misc": "misc", "fw_os": "os", "fw_soviet": "computer", "fw_zxspectrum": "computer"}


def build_firmware(d):
    fw = {}
    for f in d["firmware"]:                          # src/data/firmware.ts
        fw[f["id"]] = {"id": f["id"], "name": fold(f["name"]), "description": fold(f["description"]),
                       "category": f["category"], "compat": f["compatibility"], "video": f["videoOutputs"],
                       "psram": "required" if f["psramRequired"] else "none",
                       "features": [fold(x) for x in f.get("features", [])], "repo": f.get("repository", "")}
    for slug, f in d["firmware_source"].items():     # firmware-source.ts: the richer frank-* entries
        e = fw.setdefault(slug, {"id": slug, "name": fold(f["name"]), "description": "", "category": f["category"],
                                 "compat": [], "video": [], "psram": "none", "features": [], "repo": ""})
        e.update({"summary": fold(f[H[LANG]["summary"]]), "excerpt": fold(f[H[LANG]["excerpt"]]),
                  "highlights": [fold(x) for x in f.get(H[LANG]["highlights"], [])],
                  "audio": f.get("audio", []), "psram": f["psram"], "video": f["videoOutputs"] or e["video"],
                  "compat": f["compatibility"] or e["compat"], "repo": f.get("repository", "") or e["repo"],
                  "releases": f.get("releases", "")})
    def same(a, b):
        return re.sub(r"[^a-z0-9]", "", a.lower()) == re.sub(r"[^a-z0-9]", "", b.lower())

    for page, blocks in d["pages"].items():          # the catalogue pages' cards (incl. Murmulator firmware)
        if not page.startswith("fw_"):
            continue
        for b in blocks:
            if b["type"] != "fwcard":
                continue
            c = b["content"]
            title = fold(c["title"])
            slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
            # one entry per firmware: a card joins the table's entry of the same name
            e = next((x for x in fw.values() if x["id"] in (slug, "zx-spectrum-" + slug) or same(x["name"], title)
                      or same(x["name"], "ZX Spectrum (" + title + ")")), None)
            if e is None:
                e = fw.setdefault(slug, {"id": slug, "name": title, "description": "", "category": PAGE_CAT[page],
                                         "compat": [], "video": [], "psram": "none", "features": [], "repo": ""})
            if not e["description"] or len(clean_html(c["description"])) > len(e["description"]):
                e["description"] = clean_html(c["description"])
            dev = c.get("developer") or {}
            devs = dev if isinstance(dev, list) else [dev]
            names = ", ".join(fold(x.get("name", "")) for x in devs if x.get("name"))
            e.update({"page": page[3:], "title": title})
            if names:
                e["developer"] = names
            e["video"] = e["video"] or [v.upper() for v in c.get("video", [])]
            e["audio"] = e.get("audio") or [a.upper() for a in c.get("audio", [])]
            e["compat"] = e["compat"] or [x.upper() for x in c.get("compatibility", [])]
            e["repo"] = e["repo"] or c.get("repository", "")
            e["releases"] = e.get("releases") or c.get("download", "")
            if c.get("psram") in ("required", "optional") and e["psram"] == "none":
                e["psram"] = c["psram"]
    return sorted(fw.values(), key=lambda e: e["id"])


# ---- content pages -----------------------------------------------------------------

def block_text(b):
    t, c = b["type"], b["content"]
    if t == "paragraph":
        return clean_html(c)
    if t == "list":
        return " ".join(emoji_free(clean_html(x)).rstrip(".") + "." for x in c)
    if t == "callout":
        return ""
    return ""


def sections(blocks):
    """[(level, header, text, tables)] of a content page"""
    out, cur = [], None
    for b in blocks:
        if b["type"] == "header":
            cur = [b.get("level", 2), fold(b["content"]), [], []]
            out.append(cur)
        elif cur is not None:
            if b["type"] == "table":
                cur[3] += [(fold(clean_html(r["option"])), clean_html(r["description"])) for r in b["content"]]
            else:
                t = block_text(b)
                if t:
                    cur[2].append(t)
    return [(l, h, " ".join(t), tb) for l, h, t, tb in out]


def build_frankos(d):
    os_ = {"commands": [], "mos2": [], "shortcuts": [], "variables": [], "terms": [], "sections": []}
    for page, blocks in d["pages"].items():
        if not page.startswith("frankos_"):
            continue
        for lvl, h, text, tables in sections(blocks):
            if page == "frankos_shell" and h.startswith(H[LANG]["pshell"]):
                os_["commands"] += [{"cmd": o, "desc": x} for o, x in tables]
            elif page == "frankos_shell" and H[LANG]["mos2"] in h:
                os_["mos2"] += [{"cmd": o, "desc": x} for o, x in tables]
            elif page == "frankos_shell" and h.startswith(H[LANG]["vars"]):
                os_["variables"] += [{"name": o, "desc": x} for o, x in tables]
            elif page == "frankos_shortcuts":
                os_["shortcuts"] += [{"keys": o, "desc": x, "group": h} for o, x in tables]
            else:
                os_["terms"] += [{"term": o, "desc": x, "page": page[8:], "section": h} for o, x in tables]
            if text and lvl >= 2:
                os_["sections"].append({"page": page[8:], "header": h, "text": text})
    return os_


GENERAL_PAGES = ["about", "about_simple", "platforms", "archive", "hecate_firmware",
                 "fw_consoles", "fw_games", "fw_homecomputers", "fw_ibmpc", "fw_misc", "fw_os", "fw_soviet", "fw_zxspectrum"]


def build_general(d):
    out = []
    for page in GENERAL_PAGES:
        blocks = d["pages"].get(page, [])
        cards = {}
        cur = None
        for b in blocks:                              # which firmware cards sit under which header
            if b["type"] == "header":
                cur = fold(b["content"])
            elif b["type"] == "fwcard" and cur:
                cards.setdefault(cur, []).append(fold(b["content"]["title"]))
        for lvl, h, text, tables in sections(blocks):
            if h in H[LANG]["skip"] or (not text and h not in cards):
                continue
            out.append({"page": page, "level": lvl, "header": h, "text": text, "firmware": cards.get(h, []),
                        "rows": [{"option": o, "desc": x} for o, x in tables]})
    # the license page: what it says, without the GPL text or the author's contact details
    for lvl, h, text, tables in sections(d["pages"].get("license", [])):
        if h in H[LANG]["license"]:
            out.append({"page": "license", "level": lvl, "header": h, "text": re.sub(r"\(c\).*$", "", text).strip(),
                        "firmware": [], "rows": []})
    return out


def validate(facts):
    errs, seen = [], set()

    def walk(x, path):
        if isinstance(x, dict):
            for k, v in x.items(): walk(v, f"{path}.{k}")
        elif isinstance(x, list):
            for i, v in enumerate(x): walk(v, f"{path}[{i}]")
        elif isinstance(x, str) and not (x.isascii() if LANG == "en" else norm_ru(x) == x or not x.strip()):
            errs.append(f"outside the character set at {path}: {x[:60]!r}")
    walk(facts, "facts")
    for b in facts["boards"]:
        for k in ("name", "description", "compute", "pcb"):
            if not b[k]: errs.append(f"board {b['id']}: empty {k}")
        if b["name"].lower() in seen: errs.append(f"duplicate board {b['name']}")
        seen.add(b["name"].lower())
    ids = set()
    for f in facts["firmware"]:
        if not (f.get("description") or f.get("summary")): errs.append(f"firmware {f['id']}: no description")
        if f["id"] in ids: errs.append(f"duplicate firmware {f['id']}")
        ids.add(f["id"])
    for grp in ("commands", "mos2", "shortcuts", "variables"):
        keys = [(r.get("cmd") or r.get("keys") or r.get("name")) for r in facts["frankos"][grp]]
        for r, k in zip(facts["frankos"][grp], keys):
            if not k or not r["desc"]: errs.append(f"frankos {grp}: empty {r}")
        dup = {k for k in keys if keys.count(k) > 1}
        if dup: errs.append(f"frankos {grp}: duplicates {sorted(dup)}")
    return errs


if __name__ == "__main__":
    args = [x for x in sys.argv[1:] if not x.startswith("--lang")]
    if "--lang" in sys.argv:
        LANG = sys.argv[sys.argv.index("--lang") + 1]
        args = [x for x in args if x != LANG]
        OUT = os.path.join(HERE, "facts", "frank_" + LANG)
    site = args[0] if args else os.path.join(HERE, "..", "..", "frank.rh1.tech")
    dump = json.loads(subprocess.run(["node", os.path.join(HERE, "frank_dump.mjs"), site] + ([LANG] if LANG != "en" else []),
                                     check=True, capture_output=True, text=True).stdout)
    facts = {"boards": build_boards(dump), "firmware": build_firmware(dump),
             "frankos": build_frankos(dump), "general": build_general(dump)}
    errs = validate(facts)
    for e in errs:
        print("ERROR", e)
    os.makedirs(OUT, exist_ok=True)
    for k, v in facts.items():
        json.dump(v, open(os.path.join(OUT, k + ".json"), "w"), indent=1)
    fo = facts["frankos"]
    print(f"{len(facts['boards'])} boards ({sum(len(b['parts']) for b in facts['boards'])} parts rows), "
          f"{len(facts['firmware'])} firmware, FRANK OS: {len(fo['commands'])} commands, {len(fo['mos2'])} MOS2, "
          f"{len(fo['shortcuts'])} shortcuts, {len(fo['variables'])} variables, {len(fo['terms'])} terms, "
          f"{len(fo['sections'])} sections; {len(facts['general'])} general sections; {len(errs)} errors")
    sys.exit(1 if errs else 0)
