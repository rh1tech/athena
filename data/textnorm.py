"""Text normalisation shared by the tokenizer and the shard builder.

The board prints ASCII only, so everything the model reads or writes is
ASCII: typographic punctuation becomes its plain form, and a story that
still has anything else in it is dropped rather than half-mangled.
"""
import re

FOLD = {
    "‘": "'", "’": "'", "‚": "'", "‛": "'", "“": '"', "”": '"',
    "„": '"', "–": "-", "—": " - ", "…": "...", " ": " ", "•": "-",
    "´": "'", "`": "'",
}
FOLD_RE = re.compile("|".join(map(re.escape, FOLD)))
WS_RE = re.compile(r"[ \t]+")


def norm(s):
    s = FOLD_RE.sub(lambda m: FOLD[m.group(0)], s)
    s = WS_RE.sub(" ", s)
    return s.strip()


def stories(path, max_chars=None):
    """TinyStories file -> one normalised ASCII story per item, paragraphs kept."""
    buf = []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.strip() == "<|endoftext|>":
                s = "\n".join(norm(x) for x in buf if x.strip())
                buf = []
                if s and s.isascii() and (max_chars is None or len(s) <= max_chars):
                    yield s
            else:
                buf.append(line)


# ---- Russian ---------------------------------------------------------------
# The board will print ASCII plus the Russian alphabet (CP866-style), so the
# Russian model reads and writes exactly that: guillemets and typographic
# dashes fold to ASCII, and a paragraph with anything else (pre-reform
# letters, Latin diacritics, other scripts) is dropped.

FOLD_RU = dict(FOLD, **{"«": '"', "»": '"', "—": "-", "‐": "-", "‑": "-", "−": "-",
                        "­": "", "​": "", "№": "N"})
FOLD_RU_RE = re.compile("|".join(map(re.escape, FOLD_RU)))
RU_OK_RE = re.compile(r"[\x20-\x7eА-Яа-яЁё]*")
RU_LETTER_RE = re.compile(r"[А-Яа-яЁё]")


def norm_ru(s):
    """One paragraph -> normalised text, or '' when it has a character the board can't show."""
    s = FOLD_RU_RE.sub(lambda m: FOLD_RU[m.group(0)], s)
    s = WS_RE.sub(" ", s.replace("\n", " ")).strip()
    return s if RU_OK_RE.fullmatch(s) else ""
