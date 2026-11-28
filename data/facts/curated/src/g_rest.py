import json, sys
from common import deep_us
from qa_mk import build
import t_space, t_body, t_sci, t_misc, t_comp, t_talk, t_every
OUT = sys.argv[1]
n = {}
for name, text in [("space", t_space.SPACE), ("body", t_body.BODY), ("nature", t_body.NATURE),
                   ("science", t_sci.SCIENCE), ("history", t_sci.HISTORY), ("inventors", t_sci.INVENTORS),
                   ("food", t_misc.FOOD), ("sport", t_misc.SPORT), ("music", t_misc.MUSIC),
                   ("computers", t_comp.COMPUTERS), ("geography", t_comp.GEOGRAPHY), ("everyday", t_every.EVERYDAY)]:
    n[name] = build(text, name, f"{OUT}/{name}.json")

jokes = []
for line in t_talk.JOKES.strip().splitlines():
    s, p = line.split("|")
    jokes.append({"setup": s.strip(), "punchline": p.strip()})
json.dump(deep_us(jokes), open(f"{OUT}/jokes.json", "w"), indent=1)
n["jokes"] = len(jokes)

talk = []
for line in t_talk.TALK.strip().splitlines():
    u, b = line.split("|")
    talk.append({"user": u.strip(), "bot": b.strip()})
dialogs = []
for line in t_talk.DIALOGS.strip().splitlines():
    turns = []
    for t in line.split("||"):
        u, b = t.split("|")
        turns.append({"user": u.strip(), "bot": b.strip()})
    dialogs.append(turns)
json.dump(deep_us({"exchanges": talk, "dialogs": dialogs}), open(f"{OUT}/smalltalk.json", "w"), indent=1)
n["smalltalk"] = (len(talk), len(dialogs))
print(n)
