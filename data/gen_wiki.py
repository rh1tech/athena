#!/usr/bin/env python3
"""Simple English Wikipedia -> pretraining prose + definitions (ATHENA v2).

  python3 data/gen_wiki.py --dump data/raw/simplewiki.xml.bz2 \
      --out data/raw/wiki.txt --defs data/wiki/definitions.jsonl

wiki.txt: the lead and the first two sections of every real article, as
plain ASCII paragraphs, documents separated by "<|endoftext|>" lines (the
format of encyclopedia.txt). Stubs, lists, disambiguation pages, redirects
and other namespaces are skipped.

definitions.jsonl: {"title", "kind", "a"} per article whose first sentence
says what the subject is ("X is a ..."): the answer to "what is X". kind
(person / place / thing / other) only picks the question wordings
(gen_wikiqa.py). Parentheticals go (pronunciations, dates, other names):
the model would learn them as noise.

Simple English Wikipedia text is CC BY-SA 4.0.
"""
import argparse
import bz2
import json
import os
import re
import sys
import unicodedata
import xml.etree.ElementTree as ET
from multiprocessing import Pool

import mwparserfromhell

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from textnorm import norm  # noqa: E402

SKIP_SECTIONS = re.compile(r"^(references|other websites|related pages|notes|sources|further reading|"
                           r"external links|see also|gallery|bibliography|footnotes|citations)$", re.I)
SKIP_TITLE = re.compile(r"^(list of|lists of|timeline of|index of)|\(disambiguation\)|^\d{1,4}( bc| ad)?$", re.I)
DISAMBIG = re.compile(r"\{\{\s*(disambig|disambiguation|dab|surname|given name|hndis|geodis)", re.I)


SECTIONS = 0   # body sections kept after the lead (0: all): Simple Wikipedia is small, keep it all


def fold(p):
    """ASCII, as the board's font: accents dropped, other letters gone."""
    return unicodedata.normalize("NFKD", p).encode("ascii", "ignore").decode()


def clean_text(wikitext):
    """The lead and the body sections (but references, links...) as plain paragraphs."""
    code = mwparserfromhell.parse(wikitext)
    sections = code.get_sections(levels=[2], include_lead=True, flat=True)
    keep, n_body = [], 0
    for i, sec in enumerate(sections):
        if i > 0:
            heads = sec.filter_headings()
            title = heads[0].title.strip_code().strip() if heads else ""
            if SKIP_SECTIONS.match(title):
                continue
            n_body += 1
            if SECTIONS and n_body > SECTIONS:
                break
        for tag in sec.filter_tags(recursive=False):     # <ref>, <gallery>, tables in tags
            if str(tag.tag).lower() in ("ref", "gallery", "table", "math", "timeline", "score", "syntaxhighlight"):
                try:
                    sec.remove(tag)
                except ValueError:
                    pass
        for h in sec.filter_headings():
            try:
                sec.remove(h)
            except ValueError:
                pass
        text = sec.strip_code(normalize=True, collapse=True, keep_template_params=False)
        keep.append(text)
    text = "\n".join(keep)
    text = re.sub(r"\{\|.*?\|\}", " ", text, flags=re.S)          # wiki tables left over
    text = re.sub(r"(?i)\b(thumb|thumbnail|upright|left|right|center|frameless|\d+px)\|", "", text)
    text = re.sub(r"<[^>]{0,200}>", " ", text)
    paras = []
    for p in text.split("\n"):
        p = norm(p)
        if sum(not c.isascii() for c in p) > len(p) // 20:          # mostly another script
            continue
        p = fold(p)
        p = re.sub(r"\(\s*[,;]?\s*\)", "", p)                       # () left by removed templates
        p = re.sub(r"\s+([,.;:])", r"\1", p)
        p = re.sub(r"\s{2,}", " ", p).strip()
        if len(p) < 40 or not re.search(r"[.!?]$", p):              # captions, list stubs, headings
            continue
        paras.append(p)
    return "\n".join(paras)


ABBR = {"st", "dr", "mr", "mrs", "ms", "jr", "sr", "vs", "mt", "no", "ca", "c", "inc", "ltd", "co", "u.s",
        "e.g", "i.e", "etc", "approx", "fl", "b", "d", "jan", "feb", "aug", "sept", "oct", "nov", "dec"}


def first_sentence(par):
    i = 0
    while True:
        j = par.find(". ", i)
        if j < 0:
            return par if par.endswith(".") else None
        word = par[:j].rsplit(" ", 1)[-1].lower().strip("(")
        nxt = par[j + 2:j + 3]
        if (len(word) == 1 and word.isalpha()) or word in ABBR or not nxt.isupper() and not nxt.isdigit():
            i = j + 2
            continue
        return par[:j + 1]


def drop_parens(s):
    for _ in range(3):
        s = re.sub(r"\s*\([^()]*\)", "", s)
    return re.sub(r"\s{2,}", " ", s).replace(" ,", ",").strip()


PERSON = re.compile(r"\b(was|is) an? ([a-z-]+ ){0,4}(actor|actress|singer|songwriter|writer|politician|player|"
                    r"footballer|musician|scientist|painter|poet|author|composer|king|queen|president|"
                    r"emperor|philosopher|director|comedian|rapper|artist|athlete|wrestler|boxer|"
                    r"cricketer|journalist|engineer|inventor|mathematician|physicist|chemist|biologist|"
                    r"general|soldier|explorer|businessman|businesswoman|lawyer|judge|priest|pope|"
                    r"prince|princess|saint|model|dancer|producer|architect|astronaut|economist|"
                    r"historian|teacher|doctor|nurse|cyclist|swimmer|skater|skier|racing driver|"
                    r"person|man|woman|ruler|leader|minister|governor|senator|monarch|duke|"
                    r"cardinal|bishop|sculptor|photographer|designer|chef|activist)\b")
PLACE = re.compile(r"\b(is|was) (an? |the )?([a-z-]+ ){0,4}(city|town|village|commune|country|river|lake|"
                   r"mountain|island|islands|state|province|county|region|district|municipality|capital|"
                   r"sea|ocean|desert|volcano|borough|suburb|neighbourhood|neighborhood|parish|"
                   r"department|prefecture|canton|territory|continent|peninsula|bay|valley|forest|"
                   r"national park|place|area|community|settlement|hamlet|county seat|archipelago)\b")


def kind_of(raw_first, s):
    low = s.lower()
    m = PERSON.search(low)
    if m and " by " in m.group(0):           # "is a song by Canadian singer ...": about a work
        m = None
    if re.search(r"\(\s*(born|b\.)|\(\s*\d{1,2} \w+ \d{3,4}\s*[-–]", raw_first) or m:
        return "person"
    if PLACE.search(low):
        return "place"
    if re.search(r"\b(is|are|was|were) (an?|the) ", low):
        return "thing"
    return "other"


def title_key(title):
    t = re.sub(r"\s*\([^)]*\)$", "", title).strip()
    return t


def work(args):
    title, wikitext = args
    try:
        text = clean_text(wikitext)
    except Exception:
        return None
    if len(text) < 300:
        return None
    raw_first_par = text.split("\n", 1)[0]
    d = None
    fs = first_sentence(raw_first_par)
    t = title_key(title)
    if fs and t.isascii():
        a = drop_parens(fs)
        low = a.lower()
        cop = re.search(r"\b(is|are|was|were)\b", low)
        w = re.search(r"\b" + re.escape(t.lower().split(" ")[0]), low)
        # about the subject: its name before the first "is" (a caption first is not)
        if 20 <= len(a) <= 220 and cop and w and w.start() < cop.start():
            d = {"title": t, "kind": kind_of(fs, a), "a": a}
    return title, text, d


def pages(path):
    """(title, wikitext) of main-namespace, non-redirect pages, streamed."""
    ns_tag = None
    with bz2.open(path, "rb") as f:
        for ev, el in ET.iterparse(f, events=("end",)):
            tag = el.tag
            if ns_tag is None and "}" in tag:
                ns_tag = tag[:tag.index("}") + 1]
            if not tag.endswith("page"):
                continue
            ns = el.findtext(f"{ns_tag}ns")
            title = el.findtext(f"{ns_tag}title") or ""
            redirect = el.find(f"{ns_tag}redirect") is not None
            text = el.findtext(f"{ns_tag}revision/{ns_tag}text") or ""
            el.clear()
            if ns != "0" or redirect or ":" in title or SKIP_TITLE.search(title):
                continue
            if text[:20].lower().startswith("#redirect") or DISAMBIG.search(text):
                continue
            yield title, text


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump", default="data/raw/simplewiki.xml.bz2")
    ap.add_argument("--out", default="data/raw/wiki.txt")
    ap.add_argument("--defs", default="data/wiki/definitions.jsonl")
    ap.add_argument("--limit", type=int, default=0, help="stop after N pages (tests)")
    ap.add_argument("--sections", type=int, default=0, help="body sections per article, 0 = all")
    a = ap.parse_args()
    SECTIONS = a.sections
    os.makedirs(os.path.dirname(a.defs), exist_ok=True)
    n_pages = n_docs = n_chars = n_defs = 0
    seen = set()
    src = pages(a.dump)
    with Pool(os.cpu_count()) as pool, open(a.out, "w") as fo, open(a.defs, "w") as fd:
        for r in pool.imap(work, src, chunksize=64):
            n_pages += 1
            if a.limit and n_pages > a.limit:
                break
            if not r:
                continue
            title, text, d = r
            fo.write(text + "\n<|endoftext|>\n")
            n_docs += 1
            n_chars += len(text)
            if d and d["title"].lower() not in seen:     # one answer per name ("Mercury": the first)
                seen.add(d["title"].lower())
                fd.write(json.dumps(d) + "\n")
                n_defs += 1
    print(f"{n_pages} pages, {n_docs} articles kept, {n_chars/1e6:.1f} M chars, {n_defs} definitions")
