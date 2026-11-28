"""Shared builder for Q/A topic files.

Line format:  question | answer | alt1; alt2 | subject; relation
The last two fields are optional. With subject;relation the item also gets a
structured {"subject","relation","object"} where object = answer.
"""
import json
from common import deep_us


def build(text, topic, path):
    out, seen = [], set()
    for raw in text.strip().splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        f = [x.strip() for x in line.split("|")]
        q, a = f[0], f[1]
        assert q and a, raw
        key = q.lower()
        assert key not in seen, "duplicate question: " + q
        seen.add(key)
        d = {"q": q, "a": a, "alt": [x.strip() for x in f[2].split(";") if x.strip()] if len(f) > 2 else [],
             "topic": topic}
        if len(f) > 3 and f[3]:
            s, r = [x.strip() for x in f[3].split(";")]
            d.update(subject=s, relation=r, object=a)
        out.append(d)
    out = deep_us(out)
    json.dump(out, open(path, "w"), indent=1)
    return len(out)
