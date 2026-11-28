#!/usr/bin/env python3
"""Russian Wikipedia -> pretraining prose + definitions (ATHENA-RU).

  python3 data/gen_wiki_ru.py --dump data/raw/ru/ruwiki-latest-pages-articles.xml.bz2 \
      --map data/facts/ru/wiki_map.json --out data/raw/ru/wiki_ru.txt --defs data/wiki/definitions_ru.jsonl

Only the articles that Simple English Wikipedia also has (data/fetch_ru_labels.py's
wiki_map: the well-known subjects, the ones the English model read about); the
Russian articles are long, so the lead and the first --sections body sections,
at most --max-chars. Paragraphs as data/textnorm.norm_ru keeps them (ASCII and
the Russian alphabet); parentheticals go (pronunciations, dates, other names),
and so do the stress marks.

definitions_ru.jsonl: {"title", "simple", "qid", "a"}: the article's first
sentence, "X — Y.", the answer to "что такое X" / "кто такой X".

Russian Wikipedia text is CC BY-SA 4.0.
"""
import argparse
import json
import os
import re
import sys
from multiprocessing import Pool

import mwparserfromhell

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from textnorm import norm_ru  # noqa: E402
from gen_wiki import pages, drop_parens  # noqa: E402

SKIP_SECTIONS = re.compile(r"^(примечания|литература|ссылки|см\. также|источники|комментарии|галерея|"
                           r"библиография|сноски|фильмография|дискография|награды|память|в культуре)$", re.I)
# templates whose first parameter is text in the sentence: {{нп5|Name|...}}, {{iw|...}}
INLINE_TPL = re.compile(r"\{\{\s*(?:нп\d?|iw|не переведено \d?|не переведено|lang-\w+|langi|s|nobr|nowrap|"
                        r"comment|abbr|сокр|итал|не переведено5|num|nums|число|formatnum|число2)\s*\|([^|{}]*)[^{}]*\}\}",
                        re.I)
# what the board can't print but a sentence needs
UNITS = [(re.compile(r"\s*км²"), " кв. км"), (re.compile(r"\s*м²"), " кв. м"), (re.compile(r"\s*°\s*C\b"), " градусов"),
         (re.compile(r"\s*°"), " градусов"), (re.compile("²"), "2"), (re.compile("³"), "3")]
STRESS = re.compile("[̀́]")
BRACES = re.compile(r"\{\{|\}\}|\[\[|\]\]|\{\||\|\}")
SECTIONS = 3
MAX_CHARS = 8000


def clean_text(wikitext):
    wikitext = INLINE_TPL.sub(r"\1", wikitext)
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
            if n_body > SECTIONS:
                break
        for tag in sec.filter_tags(recursive=False):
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
        keep.append(sec.strip_code(normalize=True, collapse=True, keep_template_params=False))
    text = "\n".join(keep)
    text = re.sub(r"\{\|.*?\|\}", " ", text, flags=re.S)
    text = re.sub(r"(?i)\b(thumb|мини|миниатюра|справа|слева|центр|\d+px)\|", "", text)
    text = re.sub(r"<[^>]{0,200}>", " ", text)
    text = BRACES.sub("", text)                                 # what nested templates leave behind
    paras, n = [], 0
    for p in text.split("\n"):
        p = drop_parens(STRESS.sub("", p))
        for pat, rep in UNITS:
            p = pat.sub(rep, p)
        p = re.sub(r"\s+([,.;:])", r"\1", p)
        p = norm_ru(p)
        if len(p) < 40 or not re.search(r"[.!?]$", p) or not re.search(r"[А-Яа-я]{3}", p):
            continue
        paras.append(p)
        n += len(p)
        if n >= MAX_CHARS:
            break
    return "\n".join(paras)


ABBR = {"г", "гг", "в", "вв", "т", "е", "др", "пр", "им", "св", "ок", "см", "англ", "лат", "нем", "фр",
        "греч", "араб", "род", "ум", "р", "н", "э", "до", "н.э", "т.е", "т.д", "т.п", "проф", "акад", "ст",
        "кв", "км", "тыс", "млн", "млрд", "руб", "долл", "о", "оз", "ул", "пос", "с", "д", "обл", "респ"}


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


def work(args):
    title, wikitext, meta = args
    try:
        text = clean_text(wikitext)
    except Exception:  # noqa: BLE001
        return None
    if len(text) < 300:
        return None
    d = None
    fs = first_sentence(text.split("\n", 1)[0])
    t = re.sub(r"\s*\([^)]*\)$", "", title).strip()
    if fs and " - " in fs:
        subj, _, rest = fs.partition(" - ")
        # about the subject: its name (or the surname of "Ньютон, Исаак") before the dash
        key = t.split(",")[0].split(" ")[0].lower()
        if 20 <= len(fs) <= 260 and key[:5] in subj.lower() and len(rest) > 8:
            d = {"title": t, "simple": meta[0], "qid": meta[1], "a": fs}
    return title, text, d


def jobs(dump, wmap):
    for title, text in pages(dump):
        m = wmap.get(title)
        if m:
            yield title, text, m


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump", required=True)
    ap.add_argument("--map", default="data/facts/ru/wiki_map.json")
    ap.add_argument("--out", required=True)
    ap.add_argument("--defs", required=True)
    ap.add_argument("--sections", type=int, default=3)
    ap.add_argument("--max-chars", type=int, default=8000)
    ap.add_argument("--limit", type=int, default=0, help="stop after N articles (tests)")
    a = ap.parse_args()
    SECTIONS, MAX_CHARS = a.sections, a.max_chars
    # simple title -> (qid, ru title)  =>  ru title -> (simple title, qid)
    wmap = {rt: (st, q) for st, (q, rt) in json.load(open(a.map)).items()}
    os.makedirs(os.path.dirname(a.defs) or ".", exist_ok=True)
    n_in = n_docs = n_chars = n_defs = 0
    seen = set()
    with Pool(os.cpu_count()) as pool, open(a.out, "w") as fo, open(a.defs, "w") as fd:
        for r in pool.imap(work, jobs(a.dump, wmap), chunksize=32):
            n_in += 1
            if a.limit and n_in > a.limit:
                break
            if not r:
                continue
            title, text, d = r
            fo.write(text + "\n<|endoftext|>\n")
            n_docs += 1
            n_chars += len(text)
            if d and d["title"].lower() not in seen:
                seen.add(d["title"].lower())
                fd.write(json.dumps(d, ensure_ascii=False) + "\n")
                n_defs += 1
            if n_docs % 20000 == 0:
                print(f"  {n_docs} articles, {n_chars/1e6:.0f} M chars", file=sys.stderr, flush=True)
    print(f"{n_in} well-known articles read, {n_docs} kept, {n_chars/1e6:.1f} M chars, {n_defs} definitions")
