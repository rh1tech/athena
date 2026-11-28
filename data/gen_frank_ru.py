"""Questions about FRANK in Russian, from the site's Russian pages (ATHENA-RU's gen_frank.py).

frank_qa(seed, reps) -> (conversations [(cat, [(user, bot), ...])], eval items)

The facts are data/extract_frank.py --lang ru's (data/facts/frank_ru). The
site translates most but not all of itself: a field still in English (some
board taglines, some firmware descriptions) is not asked about, so every
answer is Russian. Splits and conversation shapes are gen_frank's.
Its own random.Random(seed + 41..).
"""
import json
import os
import random
import re

HERE = os.path.dirname(os.path.abspath(__file__))
FACTS = os.path.join(HERE, "facts", "frank_ru")
CYR = re.compile(r"[А-Яа-яЁё]{3}")


def available():
    return os.path.exists(os.path.join(FACTS, "boards.json"))


def _load(name):
    p = os.path.join(FACTS, name + ".json")
    return json.load(open(p)) if os.path.exists(p) else None


def ru(s):
    return s if s and CYR.search(s) else ""


def _list(xs):
    xs = [x for x in xs if x]
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " и " + xs[-1] if xs else ""


def _short(text, limit=420):
    out = ""
    for s in re.split(r"(?<=[.!?])\s+", text.strip()):
        if out and len(out) + len(s) + 1 > limit:
            break
        out = (out + " " + s).strip()
    return out if out else text[:limit]


def _sentence(s):
    s = s.strip()
    return s if s[-1:] in ".!?" else s + "."


VIDEO = {"HDMI": "HDMI", "VGA": "VGA", "COMPOSITE": "композитный видеовыход", "SOFTCOMPOSITE": "программный композит",
         "TFT": "TFT-дисплей"}

B = {
    "b_what": (["что такое {x}", "расскажи про {x}", "что за плата {x}", "опиши {x}", "что ты знаешь про {x}",
                "{x} - что это", "что представляет собой {x}", "какая плата {x}"], ["{desc}"]),
    "b_more": (["расскажи подробнее про {x}", "что ещё есть у {x}", "подробнее о плате {x}", "ещё про {x}"], ["{intro}"]),
    "b_pcb": (["какой размер у {x}", "какого размера плата {x}", "размер платы {x}", "какие габариты у {x}",
               "насколько большая {x}", "{x} размер"], ["Плата {X} - {pcb}.", "{pcb}."]),
    "b_mcu": (["какой чип стоит на {x}", "какой микроконтроллер у {x}", "на каком процессоре {x}",
               "какой мк на {x}", "на чём построена {x}", "какой процессор у {x}"], ["{X} построена на {mcu}.", "{mcu}."]),
    "b_video": (["какой видеовыход у {x}", "какие видеовыходы есть у {x}", "как подключить {x} к экрану",
                 "куда выводит картинку {x}", "{x} видео"], ["У {X} есть {video}.", "{video}."]),
    "b_hdmi": (["есть ли у {x} hdmi", "можно ли подключить {x} по hdmi", "есть hdmi на {x}", "{x} поддерживает hdmi"], ["{a}"]),
    "b_vga": (["есть ли у {x} vga", "можно ли подключить vga-монитор к {x}", "есть vga на {x}", "{x} поддерживает vga"], ["{a}"]),
    "b_psram": (["есть ли у {x} psram", "есть psram на {x}", "{x} с psram", "у {x} есть psram"], ["{a}"]),
    "b_wifi": (["есть ли у {x} wifi", "есть ли wi-fi на {x}", "может ли {x} подключиться к wifi", "{x} с wifi"], ["{a}"]),
    "b_ps2": (["есть ли у {x} порт ps/2", "можно ли подключить ps/2 клавиатуру к {x}", "есть ps/2 на {x}"], ["{a}"]),
    "b_pad": (["есть ли у {x} порты для геймпада", "можно ли подключить джойстик к {x}", "есть ли db9 на {x}"], ["{a}"]),
    "b_part": (["{s} на {x} - что это", "что за {s} на {x}", "{s} на {x}", "какая микросхема: {s} на {x}",
                "{x}: {s} - какой компонент", "чем сделан узел \"{s}\" на {x}"], ["{S} на {X} - {comp}{why}.", "{comp}{why}."]),
    "b_flash": (["как прошить {x}", "как залить прошивку на {x}", "как установить прошивку на {x}",
                 "как обновить прошивку {x}", "как загрузить uf2 на {x}"], ["{flash}"]),
    "b_boot": (["как запустить {x} в первый раз", "как настроить {x}", "первый запуск {x}", "с чего начать с {x}",
                "что делать сначала с {x}"], ["{boot}"]),
    "b_compat": (["какие прошивки работают на {x}", "что можно запустить на {x}", "какие прошивки подходят для {x}",
                  "совместимость прошивок {x}"], ["{compat}"]),
}
F = {
    "f_what": (["что такое {x}", "что делает {x}", "расскажи про {x}", "что за прошивка {x}", "опиши {x}",
                "что эмулирует {x}", "{x} - что это"], ["{desc}"]),
    "f_boards": (["на каких платах работает {x}", "для какой платы {x}", "{x} для m1 или m2", "что нужно для {x}",
                  "где запускается {x}"], ["{X} сделана для {compat}.", "{compat}."]),
    "f_video": (["какое видео выводит {x}", "какие видеовыходы поддерживает {x}", "куда {x} выводит картинку"],
                ["{X} выводит изображение на {video}.", "{video}."]),
    "f_audio": (["какой звук у {x}", "как {x} выводит звук", "какие звуковые выходы у {x}"],
                ["{X} выводит звук через {audio}.", "{audio}."]),
    "f_psram": (["нужна ли {x} psram", "требуется ли psram для {x}", "можно ли запустить {x} без psram",
                 "{x} работает без psram"], ["{a}"]),
    "f_repo": (["где исходники {x}", "где {x} на github", "где найти {x}", "репозиторий {x}", "github {x}"],
               ["Исходный код {X}: {repo}.", "{repo}"]),
    "f_get": (["где скачать {x}", "как получить {x}", "где релизы {x}", "скачать {x}"], ["Релизы {X}: {url}.", "{url}"]),
    "f_dev": (["кто сделал {x}", "кто автор {x}", "кто разработчик {x}", "кто портировал {x}", "кто написал {x}"],
              ["Автор {X} - {dev}.", "{dev}."]),
    "f_feat": (["какие возможности у {x}", "что умеет {x}", "чем хороша {x}", "особенности {x}"], ["{feat}"]),
    "f_which": (["какая прошивка эмулирует {n}", "есть ли эмулятор {n} для frank", "как поиграть в {n} на frank",
                 "какая прошивка для {n} на frank", "может ли frank запустить {n}"],
                ["{ids}.", "Для {n} есть {ids}."]),
}
O = {
    "o_cmd": (["что делает команда {c} во frank os", "что такое {c} во frank os", "команда {c} во frank os",
               "для чего команда {c} в оболочке frank os", "объясни команду {c} во frank os"],
              ["{c}: {d}", "Во FRANK OS {c}: {d}"]),
    "o_key": (["что делает {k} во frank os", "что будет, если нажать {k} во frank os", "{k} во frank os",
               "зачем {k} во frank os"], ["{k}: {d}", "Во FRANK OS {k}: {d}"]),
    "o_var": (["что за переменная {v} во frank os", "что значит {v} во frank os", "переменная {v} во frank os"], ["{v}: {d}"]),
    "o_sec": (["расскажи про {h} во frank os", "как работает {h} во frank os", "{h} во frank os",
               "что известно про {h} во frank os"], ["{text}"]),
}
G = {
    "g_q": ([], ["{text}"]),
    "g_sec": (["расскажи про {h} {where}", "что насчёт {h} {where}", "{h} {where}", "что ты знаешь про {h} {where}"],
              ["{text}"]),
    "g_fw": (["какие прошивки есть для {h} на frank", "какие прошивки {h} работают на frank",
              "перечисли прошивки {h} для frank"], ["{ids}."]),
}
FIXED = [
    ("frank_info", ["что такое frank", "что за плата frank", "расскажи про frank", "что такое плата frank",
                    "что такое frank в ретрокомпьютинге"], "{about}", ["RP2350"]),
    ("frank_info", ["почему frank так называется", "откуда название frank", "что значит frank",
                    "почему плата называется frank"], "{name}", ["Франкенштейн"]),
    ("frank_info", ["что такое мурмулятор", "как frank связан с мурмулятором", "откуда взялся frank",
                    "frank - это мурмулятор"], "FRANK начинался как форк проекта Murmulator автора Alex Ekb.", ["Murmulator"]),
    ("frank_info", ["кто сделал frank", "кто автор frank", "кто разработал frank", "кто создал платы frank"],
     "FRANK разработал Михаил Матвеев (rh1tech).", ["Матвеев"]),
    ("frank_info", ["сколько стоит frank", "дорого ли собрать frank", "сколько стоит плата frank"],
     "Простейшая плата FRANK обходится примерно в 20 долларов за детали.", ["20"]),
    ("frank_info", ["какая лицензия у frank", "frank - это открытый проект", "можно ли собрать frank самому"],
     "{license}", ["GPL"]),
    ("frank_info", ["на каком чипе построен frank", "какой микроконтроллер в frank", "что внутри frank"],
     "FRANK построен на микроконтроллере Raspberry Pi RP2350.", ["RP2350"]),
]
SELF = [
    (["на какой плате ты работаешь", "на чём ты работаешь", "на каком железе ты работаешь", "где ты запущена",
      "на каком компьютере ты"], "Я работаю на плате FRANK, на микроконтроллере RP2350."),
    (["на каком чипе ты работаешь", "какой у тебя процессор", "какой у тебя чип"],
     "Я работаю на микроконтроллере RP2350 с двумя ядрами Cortex-M33."),
    (["где хранится твоя память", "сколько у тебя памяти", "где лежат твои веса"],
     "Мои веса лежат в 8 MB памяти PSRAM и во флеш-памяти платы FRANK."),
    (["ты работаешь на frank", "это плата frank", "ты на плате frank"], "Да. Я Афина, и я работаю на плате FRANK."),
    (["кто тебя сделал", "кто тебя создал", "кто создал афину"], "Меня создал Михаил Матвеев в 2026 году, для плат FRANK."),
    (["что такое афина", "ты афина", "расскажи про афину"],
     "Я Афина, маленькая нейросеть, которая работает на плате FRANK с RP2350."),
]


def _facts():
    items = []
    for b in _load("boards") or []:
        n = b["name"]
        names = [n.lower()] + [a for a in b["aliases"] if not a.startswith("the ")]
        base = {"names": names, "X": n}
        add = lambda r_, keys, **kw: items.append(("frank_board", n, r_, {**base, **kw}, keys))
        mcu = re.findall(r"RP2350[AB]?|RP2040|PGA2350|Pico 2|Pico|YM2149|Z80|8086", b["compute"])
        desc = ru(b["description"]) or (ru(b["intro"][0]) if b["intro"] else "")
        if desc:
            add("b_what", mcu[:1] or [n], desc=_short(desc))
        if len(b["intro"]) > 1 and ru(b["intro"][1]):
            add("b_more", mcu[:1] or [n], intro=_short(b["intro"][1], 520))
        add("b_pcb", [b["pcb"].split()[0]], pcb=b["pcb"])
        if mcu:
            add("b_mcu", mcu[:1], mcu=_list(dict.fromkeys(mcu)))
        vids = [VIDEO.get(v.upper(), v) for v in b["video"]]
        if vids:
            add("b_video", [b["video"][0]], video=_list(vids))
        has = {v.upper() for v in b["video"]}
        if b["category"] not in ("accessory",):
            for rel, flag, what in [("b_hdmi", "HDMI" in has, "HDMI"), ("b_vga", "VGA" in has, "VGA"),
                                    ("b_psram", b["psram"], "PSRAM"), ("b_wifi", b["wifi"], "WiFi"),
                                    ("b_ps2", b["ps2"], "порт PS/2"), ("b_pad", b["gamepad"], "порты для геймпада")]:
                a = f"Да, у {n} есть {what}." if flag else f"Нет, у {n} нет {what if what != 'порты для геймпада' else 'портов для геймпада'}."
                add(rel, ["да" if flag else "нет"], a=a)
        seen = set()
        for p in b["parts"]:
            s = re.sub(r"\s*\(([^)]*)\)", r" \1", p["subsystem"]).strip().lower()
            if s in seen or not p["component"] or not ru(s):
                continue
            seen.add(s)
            pu = p["purpose"].rstrip(".")
            if pu[:2].istitle():
                pu = pu[0].lower() + pu[1:]
            why = f": {pu}" if ru(pu) else ""
            items.append(("frank_board", n, "b_part", {**base, "s": s, "S": s[:1].upper() + s[1:], "comp": p["component"],
                                                        "why": why}, [re.split(r"[\s,(]", p["component"])[0]]))
        steps = [s for s in (b["first_boot"][:3] or ([b["first_boot_text"]] if b["first_boot_text"] else [])) if ru(s)]
        if steps:
            add("b_boot", [(re.findall(r"[A-Za-z0-9]{3,}|[А-Яа-я]{4,}", steps[0]) or [n])[0]],
                boot=_short(" ".join(_sentence(s) for s in steps), 520))
        flash = [s for s in (b["first_boot"] or []) if re.search(r"BOOT|\.uf2|picotool", s) and ru(s)]
        if flash:
            add("b_flash", ["uf2" if ".uf2" in flash[0] else "BOOT"], flash=_short(" ".join(_sentence(s) for s in flash[:2]), 520))
        if ru(b["firmware_compat"]):
            add("b_compat", [n.split()[-1]], compat=_short(b["firmware_compat"]))

    by_platform = {}
    for f in _load("firmware") or []:
        x = f["id"]
        names = [x] + ([f["name"].lower()] if f["name"].lower() != x and len(f["name"]) < 40 else [])
        base = {"names": names, "X": x}
        add = lambda r_, keys, **kw: items.append(("frank_fw", x, r_, {**base, **kw}, keys))
        desc = ru(f.get("summary")) or ru(f["description"])
        word = re.findall(r"[A-Z][A-Za-z0-9+]{2,}", f["name"]) or [x]
        if desc:
            add("f_what", word[:1], desc=_short(desc))
        if f["compat"]:
            add("f_boards", [f["compat"][0]], compat=_list(f["compat"]))
        if f["video"]:
            add("f_video", [f["video"][0]], video=_list([VIDEO.get(v.upper(), v) for v in f["video"]]))
        if f.get("audio"):
            add("f_audio", [f["audio"][0]], audio=_list(f["audio"]))
        a = {"required": f"Да, {x} нужна PSRAM на 8 MB.", "optional": f"Для {x} PSRAM не обязательна.",
             "none": f"Нет, {x} не нужна PSRAM."}[f["psram"]]
        add("f_psram", ["да" if f["psram"] == "required" else "обязательна" if f["psram"] == "optional" else "нет"], a=a)
        if f["repo"]:
            add("f_repo", [f["repo"].rstrip("/").split("/")[-1]], repo=f["repo"])
        if f.get("releases"):
            add("f_get", ["releases"], url=f["releases"])
        if f.get("developer"):
            add("f_dev", [f["developer"].split(",")[0]], dev=f["developer"])
        hl = [h for h in f.get("highlights", []) if ru(h)]
        if hl:
            add("f_feat", [x], feat=" ".join(_sentence(h) for h in hl[:3]))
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
        if not ru(r["desc"]):
            continue
        for c in [c.strip() for c in r["cmd"].split("/")]:
            items.append(("frank_os", "cmd:" + c, "o_cmd", {"names": [c], "X": c, "c": c, "d": _sentence(r["desc"])}, [c]))
    for r in os_.get("shortcuts", []):
        if ru(r["desc"]):
            k = r["keys"]
            items.append(("frank_os", "key:" + k, "o_key", {"names": [k.lower()], "X": k, "k": k, "d": _sentence(r["desc"])},
                          [k.split()[0]]))
    for r in os_.get("variables", []):
        if ru(r["desc"]):
            items.append(("frank_os", "var:" + r["name"], "o_var",
                          {"names": [r["name"].lower()], "X": r["name"], "v": r["name"], "d": _sentence(r["desc"])}, [r["name"]]))
    for s in os_.get("sections", []):
        if len(s["text"]) > 40 and ru(s["text"]) and ru(s["header"]):
            h = s["header"].lower()
            items.append(("frank_os", "sec:" + h, "o_sec", {"names": [h], "X": s["header"], "h": h, "text": _short(s["text"])},
                          [w for w in re.findall(r"[A-Za-z0-9]{4,}|[А-Яа-я]{5,}", s["text"])][:1] or [h]))

    general = _load("general") or []
    for g in general:
        h, text = g["header"], g["text"]
        if g["page"] == "license" or not ru(text):
            continue
        if h.endswith("?"):
            q = h.rstrip("?").lower()
            items.append(("frank_info", "q:" + q, "g_q", {"names": [q], "X": h, "qs": [q, q + "?", "скажи: " + q],
                                                        "text": _short(text)},
                          [w for w in re.findall(r"[A-Z][A-Za-z0-9]{2,}", text)][:1] or ["FRANK"]))
        elif g["page"] not in ("about",):
            hl = h.lower()
            where = "" if g["level"] == 1 else {"hecate_firmware": "в прошивке hecate",
                                                "archive": "в архиве frank"}.get(g["page"], "на frank")
            items.append(("frank_info", "sec:" + g["page"] + ":" + hl, "g_sec",
                          {"names": [hl], "X": h, "h": hl, "where": where, "text": _short(text)},
                          [w for w in re.findall(r"[A-Z][A-Za-z0-9-]{2,}", text) if w != "FRANK"][:1] or [hl]))
        if g["firmware"]:
            hl = h.lower()
            items.append(("frank_info", "fw:" + hl, "g_fw", {"names": [hl], "X": h, "h": hl, "ids": _list(g["firmware"])},
                          g["firmware"][:1]))

    about = next((x["text"] for x in general if x["page"] == "about" and x["level"] == 1), "") or \
        next((x["text"] for x in general if x["page"] == "about"), "")
    lic = next((x["text"] for x in general if x["page"] == "license" and ru(x["text"])), "")
    name_s = next((s for s in re.split(r"(?<=[.!?])\s+", about) if "Франкенштейн" in s), "")
    fixed = {"about": _short(about, 360), "name": name_s, "license": lic}
    for cat, qs, a, keys in FIXED:
        txt = a.format(**fixed)
        if txt.strip():
            items.append((cat, "fixed:" + qs[0], "fixed", {"names": [qs[0]], "X": qs[0], "qs": qs, "text": txt}, keys))
    for qs, a in SELF:
        items.append(("frank_self", "self:" + qs[0], "self", {"names": [qs[0]], "X": qs[0], "qs": qs, "text": a},
                      [re.findall(r"FRANK|RP2350|PSRAM|Афина|Матвеев", a)[0]]))
    return items


def _templates(rel):
    for tab in (B, F, O, G):
        if rel in tab:
            return tab[rel]
    return None


def frank_qa(seed=1, reps=32, release=False):
    """gen_frank.frank_qa's splits and shapes, on the Russian facts"""
    rng = random.Random(seed + 41)
    items = _facts()
    split = {}
    for tab in (B, F, O, G):
        for rel, (qs, _) in tab.items():
            qs = qs[:]
            rng.shuffle(qs)
            k = max(1, round(len(qs) * 0.2)) if len(qs) >= 3 else 0
            split[rel] = (qs[k:], qs[:k])

    def fill(t, kw, x):
        return t.format(**dict(kw, x=x)).strip()

    convs, evals, by_ent = [], [], {}
    late = []                   # --release: held-out facts and wordings, taught after the eval draw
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
            answers = [fill(a, kw, kw["X"]) for a in _templates(rel)[1]]
            qfn = lambda t, kw=kw: fill(t, kw, crng.choice(kw["names"]))
        if rel not in ("self", "fixed") and crng.random() < 0.05:
            evals.append({"cat": cat, "kind": "combo", "q": qfn(crng.choice(tr)).lower(), "keys": keys})
            if release:
                late.append((cat, ent, tr + ev, answers, qfn))
            continue
        if release and ev:
            late.append((cat, ent, ev, answers, qfn))
        for t in ev:
            evals.append({"cat": cat, "kind": "wording", "q": qfn(t).lower(), "keys": keys})
        evals.append({"cat": cat, "kind": "taught", "q": qfn(crng.choice(tr)).lower(), "keys": keys})
        for _ in range(reps):
            by_ent.setdefault(ent, []).append((cat, (qfn(crng.choice(tr)), crng.choice(answers))))
    rrng = random.Random(seed + 44)
    for cat, ent, qs, answers, qfn in late:
        for _ in range(max(4, reps // 4)):
            t = rrng.choice(qs)
            by_ent.setdefault(ent, []).append((cat, (qfn(t), rrng.choice(answers))))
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
    rng = random.Random(3)
    for c, ts in rng.sample(convs, 25):
        for u, b in ts:
            print(c, "|", u, "->", b[:160])
