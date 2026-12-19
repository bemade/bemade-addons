# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""The generator registry: a practice item may name a generator (``item.generator``) and
its settings (``item.generator_params``); each showing then draws a fresh *version* of the
item (task 135).

A generator is a plain function ``fn(rng, params) -> dict`` registered under a key::

    @register("conv.length")
    def length(rng, p):
        ...
        return {"prompt": "3 m = ___ cm", "answer": "300", "hint": "1 m = 100 cm : 3 × 100."}

The returned dict holds ``prompt``, and either ``answer`` (digits: a keypad card),
``options`` (a list of ``(label, correct)``: a choices card, exactly one correct),
``order`` (the labels in their right order: an ordering card, task 137), ``pairs`` (a list
of ``(left, right)``: a matching card, task 137), ``line`` (a number line: ``{"n": 8, "at": 3,
"labels": {0: "0", 8: "1"}}``, task 142) or ``shade`` (shapes to shade: ``[("bar", 8, 3)]``,
task 142) or ``words`` (a sentence to tap in: ``[("Le petit chien", True), ("dort.", False)]``,
the segments to tap flagged, task 143), plus optional ``hint`` (else the item's) and ``figure``
(a figure spec, ``figures.render``).

Ordering and matching cards keep their answer in one string (the shown tiles are drawn from
it): ``a|b|c|d`` in the right order, ``l1=r1|l2=r2|…`` sorted by the left label.
Number line and shading cards (task 142) keep their drawing in the answer too, as words:
``line n=8 at=3 0=0 8=1`` (``n`` equal intervals, the right tick ``at``, the labelled ticks
``tick=label``) and ``shade bar:8:3 circle:4:2`` (one word per shape: ``bar`` and ``circle``
cut in ``n`` equal parts, ``grid`` of ``rows``x``cols`` cells, and how many parts to shade).
The learner sends the tick index (``3``), or the parts he shaded, shape by shape
(``0,1,5|2``): any parts count, only their number is judged.
« Tap the words » cards (task 143) keep their sentence in the answer, the words to tap in
square brackets: ``words [Le petit chien de Léa] dort sur le divan.`` The sentence is cut
in tiles (``tokenize``): one tile per word, an elided word is its own tile (« l' » +
« école »), punctuation sticks to the word before it and is never a tile. The learner sends
the indexes of the tiles he tapped (``0,1,2``); right is exactly the expected set.
``params`` is the item's settings parsed by ``parse_params`` (``key=value`` words). Plain
Python, no Odoo import: the sample sheet (``tools/variant_sample.py``) runs without a
server.
"""
import hashlib
import random
import re

REGISTRY = {}


class GeneratorError(ValueError):
    """A generator returned something a card can't show."""


def register(key):
    def wrap(fn):
        if key in REGISTRY:
            raise GeneratorError("generator %s registered twice" % key)
        REGISTRY[key] = fn
        return fn
    return wrap


def parse_params(text):
    """``"from=m to=cm big=1"`` → ``{"from": "m", "to": "cm", "big": "1"}``; ``_`` in a value
    stands for a space. A word without ``=`` is a flag (value ``"1"``)."""
    out = {}
    for word in (text or "").split():
        k, _sep, v = word.partition("=")
        out[k] = v.replace("_", " ") if _sep else "1"
    return out


def nbsp(text):
    """French typography: no line break inside « » nor before ? ! : % (a lone « at the end of a
    line on the iPad), nor inside a number (« 3 000 »)."""
    text = re.sub(r"(?<=\d) (?=\d{3}(?!\d))", " ", text)
    return re.sub(r"« ", "« ", re.sub(r" ([»?!:%;])", " \\1", text))


def group(n):
    """3000 → « 3 000 » (French digit grouping; non-breaking after ``nbsp``)."""
    s = str(n)
    if len(s) <= 4:
        return s
    out = []
    while s:
        out.insert(0, s[-3:])
        s = s[:-3]
    return " ".join(out)


def options(rng, right, wrongs, k=None, order=None):
    """A choices list: ``right`` plus distinct ``wrongs`` (never equal to the right one,
    never empty), at most ``k`` options in all. ``order``: a fixed list giving the display
    order (« a » before « à »); else the right one lands at a random place."""
    seen = {right}
    picked = []
    for w in wrongs:
        if w and w not in seen:
            seen.add(w)
            picked.append(w)
    if k:
        picked = picked[:k - 1]
    labels = [right] + picked
    if order:
        labels = sorted(labels, key=lambda lb: order.index(lb) if lb in order else len(order))
    else:
        labels = picked[:]
        labels.insert(rng.randrange(len(picked) + 1), right)
    return [(lb, lb == right) for lb in labels]


TILE_MODES = ("order", "match")
# every card played on a board (« Vérifier », a miss corrected on the spot, task 137): the
# tile cards and the drawn ones, number line and shading (task 142)
DRAW_MODES = ("line", "shade")
# « tap the words » (task 143): the sentence's word tiles, the group or class asked lit up
WORD_MODES = ("words",)
BOARD_MODES = TILE_MODES + DRAW_MODES + WORD_MODES
SEP, PAIR = "|", "="
SHAPES = ("bar", "circle", "grid")
LINE_MAX = 100  # intervals; past 20 the screen shows minor ticks and a tap snaps to the nearest
# A number line is visual estimation, not calculation (owner UAT, 2026-12-19): a tick within 2 % of
# the line's length of the right one is right. That is ±2 ticks on a line of 100 (0,28 to 0,32 for
# 0,3) and nothing on a line under 50 intervals, where 2 % is less than one tick: those stay exact.
LINE_TOLERANCE = 0.02


def line_tolerance(n):
    """How many ticks either side of the right one also count as right on a line of ``n``."""
    return int(n * LINE_TOLERANCE + 1e-9)
SHADE_MAX = 24  # parts in one shape: each part stays finger-sized
WORDS_MAX = 24  # tiles in one sentence: they wrap on two or three lines and stay finger-sized
# an elided word, its own tile: l'école → « l' » + « école » (« aujourd'hui » stays one word)
ELISION = re.compile(r"^((?:qu|jusqu|lorsqu|puisqu|[cdjlmnst])['’])(.+)$", re.IGNORECASE)
PUNCT = re.compile(r"^(.*?)([.,;:!?…»)]*)$")


def line_answer(n, at, labels):
    """The answer of a number line card: ``line n=8 at=3 0=0 8=1`` (labels: tick → text)."""
    words = ["line", "n=%d" % int(n), "at=%d" % int(at)]
    words += ["%d=%s" % (int(t), str(labels[t]).replace(" ", "_").replace("\u00a0", "_")) for t in sorted(labels)]
    return " ".join(words)


def parse_line(text):
    """``line n=8 at=3 0=0 8=1`` → ``{"n": 8, "at": 3, "labels": {0: "0", 8: "1"}}``; ``None``
    when it is not a number line answer."""
    words = (text or "").split()
    if not words or words[0] != "line":
        return None
    out = {"n": 0, "at": -1, "labels": {}}
    try:
        for word in words[1:]:
            key, sep, value = word.partition("=")
            if not sep:
                return None
            if key in ("n", "at"):
                out[key] = int(value)
            elif key.isdigit():
                out["labels"][int(key)] = value.replace("_", " ")
            else:
                return None
    except ValueError:
        return None
    return out


def shade_answer(shapes):
    """The answer of a shading card: ``shade bar:8:3 grid:2x4:3`` from ``[(kind, size, want)]``
    (``size``: the number of parts, or ``(rows, cols)`` for a grid)."""
    words = ["shade"]
    for kind, size, want in shapes:
        if kind == "grid":
            size = "%dx%d" % tuple(size)
        words.append("%s:%s:%d" % (kind, size, int(want)))
    return " ".join(words)


def parse_shade(text):
    """``shade bar:8:3 grid:2x4:3`` → ``[{"kind", "parts", "rows", "cols", "want"}]``; ``None``
    when it is not a shading answer."""
    words = (text or "").split()
    if not words or words[0] != "shade":
        return None
    out = []
    try:
        for word in words[1:]:
            kind, size, want = word.split(":")
            if kind == "grid":
                rows, cols = (int(x) for x in size.split("x"))
            else:
                rows, cols = 1, int(size)
            out.append({"kind": kind, "parts": rows * cols, "rows": rows, "cols": cols, "want": int(want)})
    except ValueError:
        return None
    return out


def parse_shaded(given, count):
    """The parts a learner shaded, ``0,1,5|2`` → ``[[0, 1, 5], [2]]``; ``None`` when it is
    not ``count`` shapes of comma-separated part numbers."""
    groups = (given or "").strip().split(SEP)
    if len(groups) != count:
        return None
    out = []
    for g in groups:
        parts = [p.strip() for p in g.split(",") if p.strip()]
        if not all(p.isdigit() for p in parts):
            return None
        out.append([int(p) for p in parts])
    return out


def valid_given(mode, answer, given):
    """A number line / shading answer the board could have sent: a tick on the line, parts
    of the shapes shown (each once). Other modes: always True (judged as they are)."""
    given = (given or "").strip()
    if mode == "line":
        line = parse_line(answer)
        return bool(line) and given.isdigit() and int(given) <= line["n"]
    if mode == "shade":
        shapes = parse_shade(answer) or []
        got = parse_shaded(given, len(shapes))
        return bool(shapes) and got is not None and all(
            len(set(parts)) == len(parts) and all(p < s["parts"] for p in parts) for parts, s in zip(got, shapes))
    if mode == "words":  # tiles of the sentence, each once (nothing tapped is an answer: a wrong one)
        w = parse_words(answer)
        got = parse_tapped(given)
        return bool(w) and got is not None and len(set(got)) == len(got) and all(i < len(w["tiles"]) for i in got)
    return True


def draw_problems(mode, answer):
    """What is wrong with a number line or shading answer (empty: nothing)."""
    if mode == "line":
        line = parse_line(answer)
        if not line:
            return ["not a number line: %r" % answer]
        n, at, labels = line["n"], line["at"], line["labels"]
        problems = []
        if not 2 <= n <= LINE_MAX:
            problems.append("a number line has 2 to %d intervals: %r" % (LINE_MAX, answer))
        if not 0 <= at <= n:
            problems.append("the right tick is not on the line: %r" % answer)
        if 0 not in labels or n not in labels or any(t > n for t in labels):
            problems.append("both ends are labelled, and only ticks of the line: %r" % answer)
        if at in labels:
            problems.append("the right tick is labelled (a giveaway): %r" % answer)
        if any(not lb.strip() for lb in labels.values()):
            problems.append("empty label: %r" % answer)
        return problems
    shapes = parse_shade(answer)
    if not shapes or len(shapes) > 2:
        return ["a shading card has 1 or 2 shapes: %r" % answer]
    problems = []
    for s in shapes:
        if s["kind"] not in SHAPES:
            problems.append("unknown shape %s: %r" % (s["kind"], answer))
        if not 2 <= s["parts"] <= SHADE_MAX or s["rows"] < 1 or (s["kind"] != "grid" and s["rows"] != 1):
            problems.append("a shape has 2 to %d parts: %r" % (SHADE_MAX, answer))
        if not 1 <= s["want"] <= s["parts"]:
            problems.append("parts to shade out of the shape: %r" % answer)
    return problems


def tokenize(text):
    """A « tap the words » answer body → ``(tiles, want)``: the tiles as shown (punctuation
    stuck to the word before it), and the indexes of the tiles inside ``[…]``. ``None`` when
    the brackets do not pair or a mark has no word before it."""
    tiles, want, inside = [], [], False
    for m in re.finditer(r"\[|\]|\s+|[^\[\]\s]+", text or ""):
        chunk = m.group()
        if chunk == "[" or chunk == "]":
            if inside == (chunk == "["):
                return None
            inside = chunk == "["
            continue
        if chunk.isspace():
            continue
        parts = []
        while True:  # l'école → l' + école; qu'il → qu' + il
            e = ELISION.match(chunk)
            if not e:
                parts.append(chunk)
                break
            parts.append(e.group(1))
            chunk = e.group(2)
        for part in parts:
            word, mark = PUNCT.match(part).groups()
            if not word:  # a mark on its own (« vas-tu ? »): it goes with the word before
                if not tiles:
                    return None
                tiles[-1][1] += ("\u00a0" if mark[:1] in "?!:;»" else "") + mark
                continue
            tiles.append([word, mark])
            if inside:
                want.append(len(tiles) - 1)
    if inside:
        return None
    return tiles, want


def words_answer(tiles, want):
    """``[[word, mark]…]`` and the indexes to tap → ``words [Le petit chien] dort.`` (one
    bracket around each run of tiles to tap; no space after an elided word)."""
    want = set(want)
    out = []
    for i, (word, mark) in enumerate(tiles):
        on = i in want
        opens = on and not (i - 1 in want and not tiles[i - 1][1])
        closes = on and not (i + 1 in want and not mark)
        glue = i and tiles[i - 1][0].endswith(("'", "’")) and not tiles[i - 1][1]
        out.append(("" if glue or not i else " ") + ("[" if opens else "") + word + ("]" if closes else "") + mark)
    return "words " + "".join(out)


def parse_words(text):
    """``words [Le chien] dort.`` → ``{"tiles": ["Le", "chien", "dort."], "want": [0, 1]}``;
    ``None`` when it is not a « tap the words » answer."""
    head, _sep, body = (text or "").strip().partition(" ")
    if head != "words":
        return None
    got = tokenize(body)
    if not got:
        return None
    tiles, want = got
    return {"tiles": [w + m for w, m in tiles], "words": [w for w, _m in tiles], "want": sorted(set(want))}


def segments_answer(segments):
    """A generator's ``words``: ``[(text, tap)]`` → the answer (the segments joined by a space,
    those to tap in brackets)."""
    return "words " + " ".join("[%s]" % t if on else t for t, on in segments if t)


def parse_tapped(given):
    """``0,3,4`` → ``[0, 3, 4]``; ``""`` → ``[]`` (nothing tapped); ``None`` when not indexes."""
    parts = [p.strip() for p in (given or "").split(",") if p.strip()]
    if not all(p.isdigit() for p in parts):
        return None
    return [int(p) for p in parts]


def words_problems(answer):
    """What is wrong with a « tap the words » answer (empty: nothing)."""
    w = parse_words(answer)
    if not w:
        return ["not a tap-the-words answer (brackets?): %r" % answer]
    problems = []
    if not 3 <= len(w["tiles"]) <= WORDS_MAX:
        problems.append("a sentence of 3 to %d words: %r" % (WORDS_MAX, answer))
    if not w["want"]:
        problems.append("no word to tap: %r" % answer)
    elif len(w["want"]) == len(w["tiles"]):
        problems.append("every word is to tap (a giveaway): %r" % answer)
    if re.search(r"\{\w*\}|None|  ", answer):
        problems.append("unfilled slot in the sentence: %r" % answer)
    return problems


def mode_of(version):
    """The answer mode a version is for: ``choices`` (it has options), ``match`` (an answer
    of ``l=r`` pairs), ``order`` (an answer of ``|``-separated labels) or ``keypad``."""
    if version.get("options"):
        return "choices"
    answer = str(version.get("answer") or "")
    head = answer.split(" ", 1)[0]
    if head in DRAW_MODES + WORD_MODES:  # « line n=… » / « shade bar:… » (task 142), « words … » (task 143)
        return head
    if SEP in answer and PAIR in answer:
        return "match"
    if SEP in answer:
        return "order"
    return "keypad"


def order_answer(labels):
    """The answer string of an ordering card: its labels in their right order."""
    return SEP.join(labels)


def match_answer(pairs):
    """The answer string of a matching card: its pairs sorted by the left label."""
    return SEP.join("%s%s%s" % (left, PAIR, right) for left, right in sorted(pairs, key=lambda p: p[0]))


def parse_order(text):
    return [part.strip() for part in (text or "").split(SEP)] if text else []


def parse_pairs(text):
    """``"a=1|b=2"`` → ``[("a", "1"), ("b", "2")]`` (in the written order); a part without
    ``=`` gives ``(part, "")``."""
    out = []
    for part in (text or "").split(SEP) if text else []:
        left, _sep, right = part.partition(PAIR)
        out.append((left.strip(), right.strip()))
    return out


def canonical(mode, text):
    """An ordering or matching answer as stored: French spacing in every label, the pairs
    sorted by their left label. Other modes: ``text`` unchanged."""
    if mode == "order":
        return order_answer([nbsp(lb) for lb in parse_order(text)])
    if mode == "match":
        return match_answer([(nbsp(a), nbsp(b)) for a, b in parse_pairs(text)])
    if mode == "line" and parse_line(text):  # never through nbsp: « 100=1 » is not a number to group
        line = parse_line(text)
        return line_answer(line["n"], line["at"], line["labels"])
    if mode == "words" and parse_words(text):  # one bracket per run, single spaces
        return words_answer(*tokenize(text.strip().partition(" ")[2]))
    if mode == "shade" and parse_shade(text):
        return shade_answer([(s["kind"], (s["rows"], s["cols"]) if s["kind"] == "grid" else s["parts"], s["want"])
                             for s in parse_shade(text)])
    return text


def parts_right(mode, answer, given):
    """The indices of the parts placed right: the slots of an ordering card, the left labels
    (in the answer's order) of a matching card. ``[]`` for other modes."""
    if mode == "order":
        want, got = parse_order(answer), parse_order(given)
        return [i for i, lb in enumerate(want) if i < len(got) and got[i] == lb]
    if mode == "match":
        got = dict(parse_pairs(given))
        return [i for i, (left, right) in enumerate(parse_pairs(answer)) if got.get(left) == right]
    if mode in DRAW_MODES + WORD_MODES and not valid_given(mode, answer, given):
        return []
    if mode == "line":  # one part: the tick
        line = parse_line(answer)
        return [0] if abs(int(given.strip()) - line["at"]) <= line_tolerance(line["n"]) else []
    if mode == "shade":  # the shapes with the right NUMBER of parts shaded (any parts count)
        shapes = parse_shade(answer)
        got = parse_shaded(given, len(shapes))
        return [i for i, (parts, s) in enumerate(zip(got, shapes)) if len(parts) == s["want"]]
    if mode == "words":  # the tiles tapped that belong to the group asked
        return sorted(set(parse_tapped(given)) & set(parse_words(answer)["want"]))
    return []


def tiles_correct(mode, answer, given):
    """All or nothing: every part right (and nothing more)."""
    if mode == "order":
        return bool(given) and parse_order(given) == parse_order(answer)
    if mode == "match":
        return bool(given) and sorted(parse_pairs(given)) == sorted(parse_pairs(answer))
    if mode == "line":
        return len(parts_right(mode, answer, given)) == 1
    if mode == "shade":
        shapes = parse_shade(answer) or []
        return bool(shapes) and len(parts_right(mode, answer, given)) == len(shapes)
    if mode == "words":  # exactly the group: a word missing or one too many is a miss
        w = parse_words(answer)
        return bool(w) and valid_given(mode, answer, given) and sorted(set(parse_tapped(given))) == w["want"]
    return False


def tile_problems(mode, answer):
    """What is wrong with a board card's answer: ordering, matching, number line or shading
    (empty: nothing)."""
    if mode in DRAW_MODES:
        return draw_problems(mode, answer)
    if mode in WORD_MODES:
        return words_problems(answer)
    problems = []
    if mode == "order":
        labels = parse_order(answer)
        if len(labels) < 3:
            problems.append("an ordering card has 3 tiles or more: %r" % answer)
        if any(not lb or PAIR in lb for lb in labels):
            problems.append("empty tile or « = » in a tile: %r" % answer)
        if len(set(labels)) != len(labels):
            problems.append("duplicate tile: %r" % answer)
    else:
        pairs = parse_pairs(answer)
        if len(pairs) < 3:
            problems.append("a matching card has 3 pairs or more: %r" % answer)
        if any(not left or not right or PAIR in right for left, right in pairs):
            problems.append("empty or broken pair: %r" % answer)
        if len({p[0] for p in pairs}) != len(pairs) or len({p[1] for p in pairs}) != len(pairs):
            problems.append("duplicate label in a pair: %r" % answer)
        if [p[0] for p in pairs] != sorted(p[0] for p in pairs):
            problems.append("pairs not sorted by their left label: %r" % answer)
    return problems


def check(version):
    """The problems of a version (empty list: the card can be shown)."""
    problems = []
    prompt = version.get("prompt") or ""
    if not prompt.strip():
        problems.append("empty prompt")
    if re.search(r"\{\w*\}|None|  ", prompt):
        problems.append("unfilled slot in prompt: %r" % prompt)
    opts = version.get("options")
    mode = mode_of(version)
    if mode in DRAW_MODES:
        problems += draw_problems(mode, version.get("answer"))
    elif mode in WORD_MODES:
        problems += words_problems(version.get("answer"))
    elif mode in TILE_MODES:
        problems += tile_problems(mode, version.get("answer"))
        if re.search(r"\{\w*\}|None", str(version.get("answer"))):
            problems.append("unfilled slot in a tile: %r" % version.get("answer"))
    elif opts:
        labels = [lb for lb, _ok in opts]
        if len(labels) < 2:
            problems.append("fewer than two choices")
        if len(set(labels)) != len(labels):
            problems.append("duplicate choice: %r" % labels)
        if any(not (lb or "").strip() or re.search(r"\{\w*\}|None", lb) for lb in labels):
            problems.append("empty choice: %r" % labels)
        if sum(1 for _lb, ok in opts if ok) != 1:
            problems.append("not exactly one right choice: %r" % opts)
    else:
        if not re.fullmatch(r"\d+", str(version.get("answer") or "")):
            problems.append("keypad answer is not digits: %r" % version.get("answer"))
    return problems


def realize(key, params, rng):
    """Draw one version of generator ``key`` with ``params`` (a string or a dict). Returns a
    normalized dict: ``prompt``, ``answer``, ``options`` (``[]`` for keypad), ``hint``,
    ``figure``. Raises ``GeneratorError`` when the key is unknown or the version is broken."""
    fn = REGISTRY.get(key)
    if not fn:
        raise GeneratorError("unknown generator %s" % key)
    p = parse_params(params) if isinstance(params, str) or params is None else dict(params)
    v = dict(fn(rng, p))
    if v.get("order"):
        v["answer"] = order_answer([nbsp(lb) for lb in v.pop("order")])
    elif v.get("pairs"):
        v["answer"] = match_answer([(nbsp(a), nbsp(b)) for a, b in v.pop("pairs")])
    elif v.get("line"):
        line = v.pop("line")
        v["answer"] = line_answer(line["n"], line["at"], line["labels"])
    elif v.get("shade"):
        v["answer"] = shade_answer(v.pop("shade"))
    elif v.get("words"):
        v["answer"] = canonical("words", segments_answer(v.pop("words")))
    problems = check(v)
    if problems:
        raise GeneratorError("%s %s: %s" % (key, params, "; ".join(problems)))
    opts = [(nbsp(lb), ok) for lb, ok in v.get("options") or []]
    mode = mode_of(v)
    answer = next(lb for lb, ok in opts if ok) if opts else str(v["answer"])
    return {
        "prompt": nbsp(v["prompt"]), "answer": answer, "options": opts, "mode": mode,
        "hint": nbsp(v["hint"]) if v.get("hint") else "", "figure": v.get("figure") or "",
    }


def version_key(version):
    """A short stable id of what was shown (two identical cards share it, whatever the order
    of their choices)."""
    labels = sorted(lb for lb, _ok in version.get("options") or [])  # the order shown doesn't matter
    raw = "%s|%s|%s|%s" % (version["prompt"], version["answer"], "|".join(labels), version.get("figure") or "")
    return "g:" + hashlib.sha1(raw.encode()).hexdigest()[:12]


def variety(key, params, draws=400, seed=0):
    """How many distinct versions ``draws`` draws give (the variety report)."""
    rng = random.Random("variety/%s/%s/%s" % (key, params, seed))
    return len({version_key(realize(key, params, rng)) for _i in range(draws)})


def pick(rng, seq):
    return seq[rng.randrange(len(seq))]
