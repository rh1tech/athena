"""Public-domain Russian books from a Flibusta FB2 mirror -> pretraining text.

Runs where the library lives (spb1). Three steps:

  extract  the MyHomeLib index (.inpx) -> the books whose every author died
           by --died-by (Wikidata), written in Russian (no translator, no
           foreign src-lang) -> one JSON line per book: metadata, simplicity
           features, the main body's paragraphs normalised for the board
  stories  the same books, children's and folk only -> one JSON line per
           titled section (a tale), for the story requests in the chat set
  select   rank the books, children's and folk first, then by a simplicity
           score, and write the top --tokens worth as text documents

The public-domain rule (Civil Code art. 1281): life + 70 years, counted from
1 January after the death. Two extensions push some authors later, so the
rule is stricter than the bare cutoff:
  - authors who worked or fought in the 1941-45 war get 4 more years: Russian
    authors (a patronymic in the index) must have died by --died-by - 4;
  - the posthumously rehabilitated count from the rehabilitation: REHAB.
A name can belong to several people; the writers among them decide (all of
them must be dead in time), and an unmatched name is not public domain.

    python3 data/books_ru.py extract --inpx .../flibusta_fb2_local.inpx \
        --root .../fb2.Flibusta.Net --people wd_people.tsv --writers wd_writers.tsv \
        --out books_ru.jsonl.gz
    python3 data/books_ru.py stories (the same four inputs) --out stories_ru.jsonl.gz
    python3 data/books_ru.py select books_ru.jsonl.gz --tokens 0.9e9 --out books_ru.txt
"""
import argparse
import collections
import gzip
import hashlib
import html
import io
import json
import multiprocessing as mp
import os
import re
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from textnorm import RU_LETTER_RE, norm_ru  # noqa: E402

# repressed, rehabilitated after death (year): protected until rehab + 70
REHAB = {
    ("мандельштам", "осип"): 1987, ("пильняк", "борис"): 1956, ("хармс", "даниил"): 1960,
    ("введенский", "александр"): 1964, ("гумилев", "николай"): 1992, ("клюев", "николай"): 1960,
    ("васильев", "павел"): 1956, ("олейников", "николай"): 1957, ("корнилов", "борис"): 1957,
    ("веселый", "артем"): 1956, ("флоренский", "павел"): 1958, ("третьяков", "сергей"): 1956,
    ("чаянов", "александр"): 1987, ("кондратьев", "николай"): 1987, ("шпет", "густав"): 1989,
    ("бруни", "николай"): 1956, ("ганин", "алексей"): 1966, ("орешин", "петр"): 1956,
    ("клычков", "сергей"): 1956, ("заболоцкий", "николай"): 2026, ("лившиц", "бенедикт"): 1957,
}
# genres a public-domain author does not write: a match on a namesake
MODERN = {"love_contemporary", "love_erotica", "love_hard", "love_short", "popadancy", "sf_litrpg",
          "sf_action", "det_action", "det_police", "thriller", "sf_fantasy_city", "love_sf", "det_irony",
          "love_fantasy", "sf_space", "sf_postapocalyptic", "sf_cyberpunk", "computers", "comp_www",
          "comp_programming", "periodic", "love_history", "love_detective", "love", "sf_history",
          "sf_humor", "sf_epic", "det_espionage", "det_crime", "det_maniac", "sf_horror", "nonf_military"}
KIDS = ("child", "folk")
# Flibusta lists Russian authors with a patronymic, foreign ones without; a
# foreign book that slipped past the translator check (no <translator>, no
# src-lang: Dickens) is still a translation. Russian pen names without one:
PEN_NAMES = {"Горький,Максим,", "Грин,Александр,", "Белый,Андрей,", "Сологуб,Фёдор,", "Задонский,Тихон,",
             "Кронштадтский,Иоанн,", "Хлебников,Велимир,", "Черный,Саша,", "Чёрный,Саша,", "Бедный,Демьян,",
             "Северянин,Игорь,", "Тэффи,,", "Тэффи,Надежда,"}


def russian_author(authors):
    """'Sur,First,Pat:...' -> True when every author is Russian by that rule"""
    return all(a in PEN_NAMES or (a.split(",") + ["", ""])[2] for a in authors.split(":"))


def norm_name(s):
    return s.lower().replace("ё", "е").strip()


def year(s):
    m = re.match(r"(-?\d+)-", s)
    return int(m.group(1)) if m else None


def load_people(people, writers):
    wr = set()
    with open(writers, encoding="utf-8") as f:
        for line in f:
            if line.startswith("<"):
                wr.add(line.strip())
    P = collections.defaultdict(list)          # (sur, first, pat|'*') -> [(death, writer)]
    with open(people, encoding="utf-8") as f:
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) < 4 or not p[1].startswith('"'):
                continue
            label = p[1][1:p[1].rfind('"')]
            d, b = year(p[3]), year(p[2])
            if d is None and b is not None and b < 1850:
                d = b + 80                     # long dead, no date recorded
            if "," in label:
                sur, rest = label.split(",", 1)
                toks = rest.split() + [sur]
            else:
                toks = label.split()
            toks = [norm_name(t) for t in toks if t]
            if len(toks) < 2:
                continue
            v = (d, p[0] in wr)
            P[(toks[-1], toks[0], toks[1] if len(toks) == 3 else "")].append(v)
            P[(toks[-1], toks[0], "*")].append(v)
    return P


def author_free(a, P, died_by):
    """Flibusta 'Sur,First,Pat' -> True when public domain."""
    f = [norm_name(x) for x in a.split(",")] + ["", ""]
    sur, first, pat = f[0], f[1], f[2]
    if not sur or not first:
        return False
    if REHAB.get((sur, first), 0) > died_by:
        return False
    # a full patronymic picks the person; none, or an initial, leaves every namesake
    c = P.get((sur, first, pat)) if pat and not pat.endswith(".") else None
    c = c or P.get((sur, first, "*"), [])
    if not c:
        return False
    w = [d for d, isw in c if isw] or [d for d, _ in c]
    limit = died_by - 4 if pat else died_by
    return all(d is not None and d <= limit for d in w)


# ---- FB2 -------------------------------------------------------------------

DROP_RE = re.compile(r"<(binary|epigraph|table|poem|annotation|title|subtitle|text-author|cite)\b.*?</\1>", re.S)
BODY_RE = re.compile(r"<body(?![^>]*name=\"notes\")[^>]*>(.*?)</body>", re.S)
P_RE = re.compile(r"<p\b[^>]*>(.*?)</p>", re.S)
TAG_RE = re.compile(r"<[^>]+>")
NOTE_REF_RE = re.compile(r"<a\b[^>]*type=\"note\"[^>]*>.*?</a>", re.S)
WORD_RE = re.compile(r"[А-Яа-яЁё]+")
SENT_RE = re.compile(r"[.!?]+(?:\s|$)")


def fb2_info(x):
    ti = re.search(r"<title-info>(.*?)</title-info>", x, re.S)
    ti = ti.group(1) if ti else ""
    src = re.search(r"<src-lang>\s*(.*?)\s*</src-lang>", ti)
    return (src.group(1).lower() if src else ""), bool(re.search(r"<translator>", ti))


def fb2_paragraphs(x):
    x = NOTE_REF_RE.sub("", x)
    out = []
    for body in BODY_RE.findall(x):
        body = DROP_RE.sub("", body)
        for p in P_RE.findall(body):
            t = norm_ru(html.unescape(TAG_RE.sub("", p)))
            if t:
                out.append(t)
    return out


def features(paras):
    words = [w for p in paras for w in WORD_RE.findall(p)]
    text = " ".join(paras)
    sents = max(1, len(SENT_RE.findall(text)))
    return {"words": len(words), "wlen": round(sum(map(len, words)) / max(1, len(words)), 3),
            "slen": round(len(words) / sents, 2),
            "dialog": round(sum(p.startswith("-") for p in paras) / max(1, len(paras)), 3),
            "short": round(sum(len(p) < 50 for p in paras) / max(1, len(paras)), 3)}


def read_book(job):
    root, arch, fn, meta = job
    try:
        path = os.path.join(root, arch, fn)
        if os.path.exists(path):
            raw = open(path, "rb").read()
        else:
            raw = zipfile.ZipFile(os.path.join(root, arch + ".zip")).read(fn)
        enc = re.match(rb"<\?xml[^>]*encoding=[\"']([\w-]+)", raw)
        x = raw.decode(enc.group(1).decode() if enc else "utf-8", "replace")
    except Exception as e:  # noqa: BLE001
        return None, "read:" + type(e).__name__
    src, translated = fb2_info(x)
    if translated or src not in ("", "ru"):
        return None, "translated"
    paras = fb2_paragraphs(x)
    cyr = sum(len(RU_LETTER_RE.findall(p)) for p in paras)
    chars = sum(map(len, paras))
    if chars < 2000 or cyr < 0.6 * chars:
        return None, "short_or_not_russian"
    meta = dict(meta, chars=chars, sha=hashlib.sha1("\n".join(paras[:200]).encode()).hexdigest()[:16],
                **features(paras))
    meta["text"] = "\n".join(paras)
    return meta, "ok"


def index(inpx):
    with zipfile.ZipFile(inpx) as z:
        for name in z.namelist():
            if not name.endswith(".inp"):
                continue
            for line in io.TextIOWrapper(z.open(name), encoding="utf-8", errors="replace"):
                p = line.rstrip("\r\n").split("\x04")
                if len(p) >= 12:
                    yield name[:-4], p


def candidates(a, why):
    """the index's public-domain Russian books -> read_book jobs"""
    P = load_people(a.people, a.writers)
    print(f"people keys {len(P)}", file=sys.stderr)
    free, jobs = {}, []
    for arch, p in index(a.inpx):
        if p[11].strip().lower() != "ru" or p[8] == "1":
            continue
        authors = [x for x in p[0].split(":") if x.strip(",")]
        genres = [g for g in p[1].split(":") if g]
        if not authors or set(genres) & MODERN:
            why["genre_or_noauthor"] += 1
            continue
        for x in authors:
            if x not in free:
                free[x] = author_free(x, P, a.died_by)
        if not all(free[x] for x in authors):
            why["protected"] += 1
            continue
        jobs.append((a.root, arch, p[7] + "." + p[9],
                     {"id": int(p[5]), "author": ":".join(authors), "title": p[2], "genres": genres}))
    print(f"candidates {len(jobs)} free authors {sum(free.values())} {dict(why)}", file=sys.stderr)
    return jobs


def cmd_extract(a):
    why = collections.Counter()
    jobs = candidates(a, why)
    if a.limit:                                # a trial: an even spread over the library
        jobs = jobs[::max(1, len(jobs) // a.limit)][:a.limit]
    seen, n = set(), 0
    with gzip.open(a.out, "wt", encoding="utf-8", compresslevel=5) as out, mp.Pool(a.workers) as pool:
        for meta, r in pool.imap_unordered(read_book, jobs, chunksize=16):
            why[r] += 1
            if meta is None:
                continue
            same = (meta["author"], meta["title"].lower())
            if meta["sha"] in seen or same in seen:
                why["duplicate"] += 1
                continue
            seen.update((meta["sha"], same))
            out.write(json.dumps(meta, ensure_ascii=False) + "\n")
            n += 1
            if n % 2000 == 0:
                print(f"  {n} books", file=sys.stderr)
    print(f"written {n} {dict(why)}", file=sys.stderr)


# ---- stories ---------------------------------------------------------------
# Children's books and folk tales are mostly collections: one <section> per
# tale, its <title> naming it ("Лиса и журавль"). Whole tales with their
# titles answer "расскажи сказку про лису" (gen_qa_ru.py); the plain
# extraction above drops titles and with them where a tale ends.

SECTION_RE = re.compile(r"<section\b[^>]*>(.*?)</section>", re.S)
TITLE_RE = re.compile(r"^\s*<title>(.*?)</title>", re.S)


def read_stories(job):
    root, arch, fn, meta = job
    if not any(g.startswith(KIDS) or g in ("children", "foreign_children") for g in meta["genres"]):
        return None, "not_children"
    path = os.path.join(root, arch, fn)
    try:
        raw = open(path, "rb").read() if os.path.exists(path) else zipfile.ZipFile(os.path.join(root, arch + ".zip")).read(fn)
        enc = re.match(rb"<\?xml[^>]*encoding=[\"']([\w-]+)", raw)
        x = raw.decode(enc.group(1).decode() if enc else "utf-8", "replace")
    except Exception as e:  # noqa: BLE001
        return None, "read:" + type(e).__name__
    src, translated = fb2_info(x)
    if translated or src not in ("", "ru"):
        return None, "translated"
    x = NOTE_REF_RE.sub("", x)
    out = []
    for body in BODY_RE.findall(x):
        # innermost sections first: a tale inside a part of the book
        for sec in SECTION_RE.findall(body):
            if "<section" in sec:
                continue
            m = TITLE_RE.match(sec)
            title = norm_ru(html.unescape(TAG_RE.sub(" ", m.group(1)))) if m else ""
            paras = [t for t in (norm_ru(html.unescape(TAG_RE.sub("", p)))
                                 for p in P_RE.findall(DROP_RE.sub("", sec))) if t]
            text = "\n".join(paras)
            if title and 300 <= len(text) <= 3000 and features(paras)["short"] <= 0.4:
                out.append({"book": meta["id"], "author": meta["author"], "genres": meta["genres"],
                            "title": title, "text": text})
    return out, "ok"


def cmd_stories(a):
    why = collections.Counter()
    jobs = candidates(a, why)
    n, seen = 0, set()
    with gzip.open(a.out, "wt", encoding="utf-8") as out, mp.Pool(a.workers) as pool:
        for tales, r in pool.imap_unordered(read_stories, jobs, chunksize=16):
            why[r] += 1
            for t in tales or []:
                h = hashlib.sha1(t["text"][:500].encode()).hexdigest()
                if h in seen:
                    continue
                seen.add(h)
                out.write(json.dumps(t, ensure_ascii=False) + "\n")
                n += 1
    print(f"stories {n} {dict(why)}", file=sys.stderr)


# ---- select ----------------------------------------------------------------

def books(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            yield json.loads(line)


def cmd_select(a):
    # pass 1: the corpus' own word frequencies -> the 20 K most common words
    freq = collections.Counter()
    for b in books(a.books):
        if russian_author(b["author"]):
            freq.update(WORD_RE.findall(b["text"].lower()))
    common = {w for w, _ in freq.most_common(20000)}
    del freq
    # pass 2: lower = simpler: short words and sentences, common vocabulary, dialogue
    scored = []
    verse = collections.Counter()
    for b in books(a.books):
        if not russian_author(b["author"]):
            verse["foreign"] += 1
            continue
        # verse and plays as verse: line after short line, no use as prose
        if b["short"] > 0.4 or set(b["genres"]) & {"poetry", "lyrics", "poetry_rus_classical", "poetry_classical"}:
            verse["dropped"] += 1
            continue
        ws = WORD_RE.findall(b["text"].lower())
        cov = sum(w in common for w in ws) / max(1, len(ws))
        kid = any(g.startswith(KIDS) or g in ("children", "foreign_children") for g in b["genres"])
        score = b["wlen"] / 5.5 + b["slen"] / 14 + (1 - cov) * 4 - b["dialog"] * 0.5 - (1.5 if kid else 0)
        scored.append((score, b["id"], b["chars"]))
    scored.sort()
    budget = a.tokens * a.chars_per_token
    take, total = set(), 0
    for score, bid, chars in scored:
        if total >= budget:
            break
        take.add(bid)
        total += chars
    print(f"verse dropped {verse['dropped']}, foreign (no patronymic) {verse['foreign']}", file=sys.stderr)
    print(f"books {len(scored)} taken {len(take)} chars {total/1e9:.2f} G "
          f"(~{total/a.chars_per_token/1e9:.2f} B tokens) score cut {score:.2f}", file=sys.stderr)
    with open(a.out, "w", encoding="utf-8") as out:   # pass 3
        for b in books(a.books):
            if b["id"] not in take:
                continue
            # documents of about --doc-chars, cut on paragraph boundaries
            doc, n = [], 0
            for p in b["text"].split("\n"):
                doc.append(p)
                n += len(p)
                if n >= a.doc_chars:
                    out.write("\n".join(doc) + "\n<|endoftext|>\n")
                    doc, n = [], 0
            if n >= a.doc_chars // 4:
                out.write("\n".join(doc) + "\n<|endoftext|>\n")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("extract")
    e.add_argument("--inpx", required=True)
    e.add_argument("--root", required=True)
    e.add_argument("--people", required=True, help="Wikidata: item, ru label, birth, death (TSV)")
    e.add_argument("--writers", required=True, help="Wikidata: items whose occupation is a writer")
    e.add_argument("--died-by", type=int, default=1955)
    e.add_argument("--workers", type=int, default=6)
    e.add_argument("--limit", type=int, default=0, help="only this many books (a trial)")
    e.add_argument("--out", required=True)
    t = sub.add_parser("stories", parents=[], help="children's tales, one per titled section")
    for arg in ("--inpx", "--root", "--people", "--writers", "--out"):
        t.add_argument(arg, required=True)
    t.add_argument("--died-by", type=int, default=1955)
    t.add_argument("--workers", type=int, default=6)
    s = sub.add_parser("select")
    s.add_argument("books")
    s.add_argument("--tokens", type=float, default=1.2e9)
    s.add_argument("--chars-per-token", type=float, default=3.2)
    s.add_argument("--doc-chars", type=int, default=1800, help="about 512 tokens")
    s.add_argument("--out", required=True)
    a = ap.parse_args()
    {"extract": cmd_extract, "stories": cmd_stories, "select": cmd_select}[a.cmd](a)


if __name__ == "__main__":
    main()
