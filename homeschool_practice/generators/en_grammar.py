# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Generators of the « English grammar » cards (task 135): irregular plurals, the
possessive 's, past tense -ed spelling, irregular past verbs, capitals and end marks. Word
lists in ``data/en_*.csv`` (the forms written out, the wrong spellings the cards offer, a
sentence frame per word so each sentence makes sense). « One idea per sentence » has
authored versions instead (``data/variety/english_grammar_variants.csv``). Hints in
English, like the cards."""
import csv
import functools
import os
import re

from .core import options, pick, register

DATA = os.path.join(os.path.dirname(__file__), "data")
NUMBERS = ["two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]
NAMES = ["Léa", "Noah", "Emma", "Samuel", "Zoé", "Olivier", "Jasmine", "Julie"]
SUBJECTS = ["I", "We", "My sister", "My brother", "The kids"] + NAMES
TIMES = ["", "Yesterday, ", "Last week, ", "This morning, ", "On Saturday, ", "After school, "]
KEEP_CAPITAL = set(NAMES) | {"I", "Dad", "Mom", "Grandma", "Grandpa"}


@functools.lru_cache(maxsize=None)
def _table(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return tuple(csv.DictReader(f, delimiter=";"))


def _cap(s):
    return s[0].upper() + s[1:]


def _sentence(rng, frame):
    """A past-tense frame with its subject (``{S}``) and an optional time phrase in front."""
    if not frame.startswith("{S}"):
        return frame  # a frame with its own subject (« The frog … ») is shown as written
    time = pick(rng, TIMES)
    subject = pick(rng, SUBJECTS)
    if time and subject.split()[0] not in KEEP_CAPITAL:
        subject = subject[0].lower() + subject[1:]
    return _cap(time + frame.replace("{S}", subject))


# --------------------------------------------------------------------- irregular plurals
PLURAL_HINTS = {
    "a2e": "{s} → {p} (the a changes to e).",
    "oo2ee": "{s} → {p} (oo → ee).",
    "special": "{s} → {p}. Never {w}.",
    "same": "{s} stays {p}: one {s}, two {p}.",
    "ves": "-f → -ves: {s} → {p}.",
}


@register("en_grammar.plural")
def plural(rng, p):
    """``rule``: a2e (man → men), oo2ee (foot → feet), special (child → children, mouse →
    mice), same (sheep), ves (wolf → wolves). The word's own frame or « One …, three ___. »;
    the singular in brackets when the sentence doesn't say it before the blank."""
    row = pick(rng, [r for r in _table("en_plurals.csv") if r["rule"] == p["rule"]])
    s, pl = row["singular"], row["plural"]
    if rng.random() < 0.35:
        prompt = "One %s, %s ___." % (s, pick(rng, NUMBERS))
    else:
        prompt = pick(rng, row["frames"].split("|"))
        if not re.search(r"\b%s\b" % re.escape(s), prompt.split("___")[0], re.IGNORECASE):
            prompt += " (%s)" % s
    wrongs = row["wrongs"].split("|")
    rng.shuffle(wrongs)
    hint = PLURAL_HINTS[p["rule"]]
    if p["rule"] == "ves" and s.endswith("fe"):
        hint = "-fe → -ves: {s} → {p}."
    return {"prompt": prompt, "options": options(rng, pl, wrongs[:2]),
            "hint": hint.format(s=s, p=pl, w=wrongs[0])}


# --------------------------------------------------------------------- possessive 's
THINGS = ["dog", "bike", "hat", "book", "kite", "ball", "coat", "backpack", "drawing", "pencil", "skateboard",
          "scarf", "lunch box", "sled"]
FAMILY_THINGS = ["book", "bike", "hat", "coat", "car", "phone", "room", "scarf", "cup", "boots", "garden", "bag"]
FAMILY = ["brother", "sister", "mom", "dad", "cousin", "aunt", "uncle", "friend", "grandma", "grandpa"]
ANIMAL_THINGS = {
    "dog": ["bone", "ball", "bed", "collar", "bowl"],
    "dragon": ["wings", "cave", "tail", "treasure", "eggs"],
    "cat": ["name", "bowl", "toy", "bed", "tail"],
    "baby": ["toy", "bottle", "blanket", "crib", "hat"],
    "bird": ["nest", "feathers", "eggs", "song"],
    "horse": ["saddle", "tail", "barn", "carrot"],
    "teacher": ["desk", "car", "pen", "bag"],
}
SENTENCES = ["That is {O} {t}.", "I like {O} {t}.", "{O} {t} is new.", "Where is {O} {t}?",
             "{O} {t} is on the table.", "I found {O} {t}."]


@register("en_grammar.poss")
def possessive(rng, p):
    """``form``: name (« The hat of Noah → ___ hat. »), family (« … of my sister → my ___ »),
    the (« … of the dog → the ___ bone. ») or sentence (pick the sentence with 's on the
    owner). One owner, like the cards."""
    form = p["form"]
    if form == "name":
        n, t = pick(rng, NAMES), pick(rng, THINGS)
        return {"prompt": "The %s of %s → ___ %s." % (t, n, t),
                "options": options(rng, n + "'s", [n + "s", n]),
                "hint": "Add 's to the owner: %s's %s." % (n, t)}
    if form == "family":
        r, t = pick(rng, FAMILY), pick(rng, FAMILY_THINGS)
        wrongs = [r + "s", r + "s'", r]
        rng.shuffle(wrongs)
        return {"prompt": "The %s of my %s → my ___ %s." % (t, r, t),
                "options": options(rng, r + "'s", wrongs[:2]), "hint": "One %s → %s's." % (r, r)}
    if form == "the":
        a = pick(rng, sorted(ANIMAL_THINGS))
        t = pick(rng, ANIMAL_THINGS[a])
        wrongs = ["babys", "babies", "babies'"] if a == "baby" else [a + "s'", a + "s", a]
        rng.shuffle(wrongs)
        return {"prompt": "The %s of the %s → the ___ %s." % (t, a, t),
                "options": options(rng, a + "'s", wrongs[:2]), "hint": "One %s → %s's." % (a, a)}
    # sentence: the right one, the owner without the apostrophe, 's on the thing, no 's at all
    if rng.random() < 0.7:
        owner = pick(rng, NAMES)
        t = pick(rng, [x for x in THINGS if x != "lunch box"])
        right_o, bare, no_apos = owner + "'s", owner, owner + "s"
    else:
        a = pick(rng, ["dog", "cat", "dragon", "baby"])
        t = pick(rng, [x for x in ANIMAL_THINGS[a] if not x.endswith("s")])
        right_o, bare, no_apos = "the %s's" % a, "the %s" % a, "the %ss" % a
    frame = pick(rng, SENTENCES)

    def make(o, thing):
        return _cap(frame.replace("{O}", o).replace("{t}", thing))
    wrongs = [make(no_apos, t), make(bare, t + "'s"), make(bare, t)]
    rng.shuffle(wrongs)
    return {"prompt": "Pick the right sentence.", "options": options(rng, make(right_o, t), wrongs[:2]),
            "hint": "'s goes on the owner (%s), not on the thing." % right_o[:-2]}


# --------------------------------------------------------------------- past tense -ed
ED_HINTS = {
    "add": "Most verbs add -ed: {v} → {p}.",
    "e": "Ends in -e → add -d: {v} → {p}.",
    "double": "Short verb, vowel + consonant → double it: {v} → {p}.",
    "ied": "Consonant + y → -ied: {v} → {p}.",
    "vy": "Vowel + y → just add -ed: {v} → {p}.",
}


def _ed(v, rule):
    """The past form and the wrong spellings (each one breaks the rule)."""
    if rule == "e":
        return v + "d", [v[:-1] + v[-2] + "ed", v + "ed", v[:-1] + "d"]
    if rule == "double":
        # hop / plan + -ed would be another real verb (hoped, planed): not offered
        single = v + v[-1] + "d" if v in ("hop", "plan") else v + "ed"
        return v + v[-1] + "ed", [v + "d", single]
    if rule == "ied":
        return v[:-1] + "ied", [v + "ed", v + "ied"]
    if rule == "vy":
        return v + "ed", [v[:-1] + "ied", v + "d"]
    if v[-1] in "td":
        return v + "ed", [v + "d" if v[-1] == "t" else v + "t", v + v[-1] + "ed"]
    return v + "ed", [v + "t", v + "d"]


@register("en_grammar.ed")
def past_ed(rng, p):
    """``rule``: add (jump → jumped), e (like → liked), double (stop → stopped), ied (cry →
    cried), vy (play → played). A sentence frame per verb; the wrong options break the rule."""
    row = pick(rng, [r for r in _table("en_past_regular.csv") if r["rule"] == p["rule"]])
    v = row["verb"]
    past, wrongs = _ed(v, p["rule"])
    rng.shuffle(wrongs)
    prompt = "%s (%s)" % (_sentence(rng, pick(rng, row["frames"].split("|"))), v)
    return {"prompt": prompt, "options": options(rng, past, wrongs[:2]),
            "hint": ED_HINTS[p["rule"]].format(v=v, p=past)}


# --------------------------------------------------------------------- irregular past
@register("en_grammar.irr")
def past_irregular(rng, p):
    """``verb``: the card's verb (go → went), in a new sentence each time."""
    row = next(r for r in _table("en_past_irregular.csv") if r["verb"] == p["verb"])
    wrongs = row["wrongs"].split("|")
    rng.shuffle(wrongs)
    prompt = "%s (%s)" % (_sentence(rng, pick(rng, row["frames"].split("|"))), row["verb"])
    return {"prompt": prompt, "options": options(rng, row["past"], wrongs[:2]),
            "hint": "%s → %s." % (row["verb"], row["past"])}


# --------------------------------------------------------------------- capitals and end marks
STATEMENTS = [
    "my dog is big", "the dragon lives in a cave", "we have a red car", "the sun is hot",
    "my cat sleeps on the bed", "the bus is late", "this book is funny", "our garden has big flowers",
    "the snow is deep", "my brother plays the drums", "the castle is very old", "the frog sits on a rock",
    "we eat soup on Fridays", "the bird sings in the tree", "my sister has a blue bike",
    "the river is cold", "the kids build a fort", "our teacher reads us a story", "the moon is bright tonight",
    "the puppy chews a shoe", "the baker sells fresh bread", "my grandpa grows tomatoes",
    "the wind blows the leaves", "the lake is frozen", "the dragon has green wings", "my socks are wet",
    "the soup is too hot", "a spider is on the wall", "the train goes very fast", "this cake smells good",
    "the cows are in the barn", "my uncle has a big truck",
]
QUESTIONS = [
    "where is the cave", "is it cold today", "can you help me", "what time is it", "do dragons eat fish",
    "where are my boots", "who wants a cookie", "are you ready", "can we go outside", "why is the sky blue",
    "how old is your sister", "what is your name", "do you like pizza", "is the store open",
    "when does the movie start", "can I play too", "where does the bus stop", "does your dog bite",
    "how many cats do you have", "what did you eat for lunch", "is it your birthday", "can birds sleep in trees",
    "who took my pencil", "are the cookies ready", "where do bears sleep", "is the water warm",
    "can you see the moon", "what is in the box", "do you have a pet", "why is the baby crying",
    "how far is the lake", "who is at the door",
]
I_SENTENCES = [
    "I see a red dragon", "I like snow days", "I have two cats", "I can ride a bike", "I am ten years old",
    "I love my grandma", "I read before bed", "I want a puppy", "I am hungry", "I play soccer on Mondays",
    "I found a shiny rock", "I can swim fast", "I have a new coat", "I like math", "I made a card",
    "I hear a bird",
]
I_LATER = [
    "today I am ten years old", "now I can read", "tomorrow I will visit my aunt", "yesterday I lost a tooth",
    "my friend and I like dragons", "after lunch I play outside", "on Sundays I help my dad",
    "this year I am in grade four", "at night I read a book", "every day I walk my dog",
    "my sister and I share a room", "in winter I go skating", "after school I eat a snack",
    "my dad and I build a fort",
]
PLACES = ["Canada", "Montreal", "Quebec", "Toronto", "Ottawa", "Vancouver", "France", "Mexico", "Halifax", "Florida"]
PLACE_FRAMES = ["we live in {P}", "my aunt lives in {P}", "we drove to {P}", "my cousins live in {P}",
                "we went to {P} last summer", "the plane flies to {P}"]
NAME_PLACE_FRAMES = ["{N} lives in {P}", "{N} went to {P}", "{N} visited {P} last summer", "{N} was born in {P}"]
PREDICATES = ["play hockey", "like dragons", "ride bikes", "build a snowman", "read comics", "bake cookies",
              "walk to school", "play chess"]
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
DAY_FRAMES = ["on {D}, {N} has a test", "on {D}, {N} goes swimming", "{N} plays hockey on {D}",
              "on {D}, {N} visits Grandma", "{N} has piano on {D}"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December"]
MONTH_FRAMES = ["my birthday is in {M}", "school starts in {M}", "it snows a lot in {M}",
                "we go camping in {M}", "the leaves fall in {M}"]

CAPS_HINTS = {
    "period": "Capital at the start, period at the end.",
    "question": "A question ends with a question mark.",
}


def _fill(frame, **slots):
    """Fill a lower-case frame; its first letter is a capital, unless a slot opens it (the
    slot keeps the case it was given: a wrong option may write a name in small letters)."""
    out = frame
    for k, v in slots.items():
        out = out.replace("{%s}" % k, v)
    return out if frame.startswith("{") else _cap(out)


@register("en_grammar.caps")
def capitals(rng, p):
    """``kind``: period (capital + period), question (? at the end), i (the word I), names
    (« Zoé and Olivier »), names_i (« Noah and I »), place, day, month. One right sentence,
    and two with one mistake each, like the cards."""
    k = p["kind"]
    if k == "period":
        s = pick(rng, STATEMENTS)
        return {"prompt": "Pick the right sentence.",
                "options": options(rng, _cap(s) + ".", [_cap(s), s + "."]), "hint": CAPS_HINTS[k]}
    if k == "question":
        s = pick(rng, QUESTIONS)
        wrongs = [s + "?", _cap(s) + ".", _cap(s)]
        rng.shuffle(wrongs)
        return {"prompt": "Pick the right sentence.", "options": options(rng, _cap(s) + "?", wrongs[:2]),
                "hint": CAPS_HINTS[k]}
    if k == "i":
        if rng.random() < 0.5:
            s = pick(rng, I_SENTENCES)
            wrongs, hint = [s, "i" + s[1:] + "."], "The word I is always a capital."
        else:
            s = _cap(pick(rng, I_LATER))
            wrongs = [s[0].lower() + s[1:] + ".", s.replace(" I ", " i ") + "."]
            hint = "Capital at the start. The word I is always a capital."
        return {"prompt": "Pick the right sentence.", "options": options(rng, s + ".", wrongs), "hint": hint}
    if k in ("names", "names_i"):
        a, pred = pick(rng, NAMES), pick(rng, PREDICATES)
        if k == "names_i":
            s = "%s and I %s." % (a, pred)
            wrongs = ["%s and I %s." % (a.lower(), pred), "%s and i %s." % (a, pred)]
            hint = "Names and the word I always take a capital."
        else:
            b = pick(rng, [n for n in NAMES if n != a])
            s = "%s and %s %s." % (a, b, pred)
            wrongs = ["%s and %s %s." % (a, b.lower(), pred), "%s and %s %s." % (a.lower(), b, pred)]
            hint = "Names of people always take a capital."
        return {"prompt": "Pick the right sentence.", "options": options(rng, s, wrongs), "hint": hint}
    if k == "place":
        pl = pick(rng, PLACES)
        if rng.random() < 0.5:
            n, f = pick(rng, NAMES), pick(rng, NAME_PLACE_FRAMES)
            s = _fill(f, N=n, P=pl) + "."
            wrongs = [_fill(f, N=n.lower(), P=pl) + ".", _fill(f, N=n, P=pl.lower()) + "."]
            hint = "Names of people and places take a capital."
        else:
            f = pick(rng, PLACE_FRAMES)
            s = _fill(f, P=pl) + "."
            wrongs = [_fill(f, P=pl.lower()) + ".", f.replace("{P}", pl) + "."]
            hint = "Names of places take a capital."
        return {"prompt": "Pick the right sentence.", "options": options(rng, s, wrongs), "hint": hint}
    if k == "day":
        d, n, f = pick(rng, DAYS), pick(rng, NAMES), pick(rng, DAY_FRAMES)
        s = _fill(f, D=d, N=n) + "."
        wrongs = [_fill(f, D=d, N=n.lower()) + ".", _fill(f, D=d.lower(), N=n) + "."]
        return {"prompt": "Pick the right sentence.", "options": options(rng, s, wrongs),
                "hint": "Days of the week and names take a capital."}
    m, f = pick(rng, MONTHS), pick(rng, MONTH_FRAMES)
    s = _fill(f, M=m) + "."
    wrongs = [_fill(f, M=m.lower()) + ".", f.replace("{M}", m) + "."]
    return {"prompt": "Pick the right sentence.", "options": options(rng, s, wrongs), "hint": "Months take a capital."}
