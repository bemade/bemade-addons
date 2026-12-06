# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""The French engine of the generators: word lists with their real forms, agreement and
conjugation from tables (task 135).

* Nouns (``data/fr_nouns.csv``): gender, the plural written out (chevaux, bijoux, choux,
  chandails…), elision (l'arbre, cet arbre), categories (person, animal, food…).
* Adjectives (``data/fr_adjectives.csv``): the four forms written out (doux, douce, doux,
  douces), the form before a vowel (bel, vieil, nouvel), placement (before / after the noun).
* Verbs (``data/fr_verbs.csv`` + ``data/fr_irregular.json``): regular -er / -ir / -re verbs
  conjugated from ending tables with their written stem changes (ç / ge before a and o; è,
  doubled consonant, y → i before a silent ending), the irregular verbs from full tables;
  the subject and object categories each verb takes, so sentences make sense.

Persons are ``0..5`` (je, tu, il/elle, nous, vous, ils/elles). Plain Python, no Odoo.
"""
import csv
import functools
import json
import os
import re

DATA = os.path.join(os.path.dirname(__file__), "data")
VOWELS = "aàâeéèêëiîïoôuùûüyœæh"

TENSES = ("present", "imparfait", "futur", "conditionnel", "subjonctif", "passe_compose",
          "plus_que_parfait", "futur_anterieur", "conditionnel_passe")
TENSE_NAMES = {
    "present": "présent", "imparfait": "imparfait", "futur": "futur simple",
    "conditionnel": "conditionnel présent", "subjonctif": "subjonctif présent",
    "passe_compose": "passé composé", "plus_que_parfait": "plus-que-parfait",
    "futur_anterieur": "futur antérieur", "conditionnel_passe": "conditionnel passé",
}
COMPOUND = {"passe_compose": "present", "plus_que_parfait": "imparfait",
            "futur_anterieur": "futur", "conditionnel_passe": "conditionnel"}
ENDINGS = {
    "present": {"er": ["e", "es", "e", "ons", "ez", "ent"],
                "ir": ["is", "is", "it", "issons", "issez", "issent"],
                "re": ["s", "s", "", "ons", "ez", "ent"]},
    "imparfait": ["ais", "ais", "ait", "ions", "iez", "aient"],
    "futur": ["ai", "as", "a", "ons", "ez", "ont"],
    "conditionnel": ["ais", "ais", "ait", "ions", "iez", "aient"],
    "subjonctif": ["e", "es", "e", "ions", "iez", "ent"],
}
MUTE = {0, 1, 2, 5}  # persons with a silent ending in the present and the subjunctive
PRONOUNS = [("je", "je"), ("tu", "tu"), ("il", "elle"), ("nous", "nous"), ("vous", "vous"), ("ils", "elles")]


def _read(name):
    with open(os.path.join(DATA, name), encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter=";"))


def starts_with_vowel(word):
    return bool(word) and word[0].lower() in VOWELS


# ----------------------------------------------------------------------------- nouns
class Noun:
    __slots__ = ("sing", "plur", "gender", "elide", "cats")

    def __init__(self, row):
        self.sing, self.plur, self.gender = row["noun"], row["plural"], row["gender"]
        self.elide = row["elide"] == "1"
        self.cats = set(row["cats"].split())

    def form(self, number):
        return self.plur if number == "p" else self.sing

    def __repr__(self):
        return "Noun(%s)" % self.sing


@functools.lru_cache(maxsize=None)
def nouns():
    return tuple(Noun(r) for r in _read("fr_nouns.csv"))


def noun(word):
    return next(n for n in nouns() if n.sing == word)


def nouns_in(*cats):
    """The nouns having any of ``cats``."""
    want = set(cats)
    return [n for n in nouns() if n.cats & want]


# ----------------------------------------------------------------------------- adjectives
class Adjective:
    __slots__ = ("ms", "fs", "mp", "fp", "mv", "pre", "cats")

    def __init__(self, row):
        self.ms, self.fs, self.mp, self.fp = row["ms"], row["fs"], row["mp"], row["fp"]
        self.mv = row["mv"] or row["ms"]
        self.pre = row["pos"] == "pre"
        self.cats = set(row["cats"].split())

    def form(self, gender, number, before_vowel=False):
        if number == "p":
            return self.fp if gender == "f" else self.mp
        if gender == "f":
            return self.fs
        return self.mv if before_vowel else self.ms

    def forms(self):
        """The distinct written forms (ms, fs, mp, fp order)."""
        out = []
        for f in (self.ms, self.fs, self.mp, self.fp):
            if f not in out:
                out.append(f)
        return out

    def __repr__(self):
        return "Adjective(%s)" % self.ms


@functools.lru_cache(maxsize=None)
def adjectives():
    return tuple(Adjective(r) for r in _read("fr_adjectives.csv"))


def adjective(word):
    return next(a for a in adjectives() if a.ms == word)


def adjectives_in(*cats):
    want = set(cats)
    return [a for a in adjectives() if a.cats & want]


def agree(adj, gender, number):
    """The adjective agreed with a noun of that gender and number (no elision form)."""
    return adj.form(gender, number)


def agree_many(adj, genders):
    """An adjective describing several nouns (« un foulard et une tuque rouges »): plural,
    masculine as soon as one noun is masculine."""
    return adj.fp if all(g == "f" for g in genders) else adj.mp


# ----------------------------------------------------------------------------- determiners
DETERMINERS = {
    # kind: (m sing, f sing, plural, m/f sing before a vowel)
    "def": ("le", "la", "les", "l'"),
    "indef": ("un", "une", "des", None),
    "dem": ("ce", "cette", "ces", "cet"),
    "poss1": ("mon", "ma", "mes", "mon"),
    "poss2": ("ton", "ta", "tes", "ton"),
    "poss3": ("son", "sa", "ses", "son"),
    "poss4": ("notre", "notre", "nos", None),
    "poss5": ("votre", "votre", "vos", None),
    "poss6": ("leur", "leur", "leurs", None),
}
DET_KIND_NAMES = {"def": "défini", "indef": "indéfini", "dem": "démonstratif",
                  "poss1": "possessif", "poss2": "possessif", "poss3": "possessif",
                  "poss4": "possessif", "poss5": "possessif", "poss6": "possessif"}


def determiner(kind, gender, number, next_word):
    """The determiner before ``next_word`` (the noun, or the adjective placed before it):
    « l' » / « cet » / « mon » before a vowel or a silent h (the elision flag of the noun
    is passed as ``next_word`` starting with a vowel)."""
    ms, fs, pl, vowel = DETERMINERS[kind]
    if number == "p":
        return pl
    if vowel and starts_with_vowel(next_word) and (gender == "m" or kind != "dem"):
        return vowel
    return fs if gender == "f" else ms


def join_det(det, word):
    return det + word if det.endswith("'") else "%s %s" % (det, word)


class GN:
    """A noun group: determiner (+ adjective) + noun (+ adjective), agreed."""

    def __init__(self, noun_, number="s", det="def", adj=None):
        self.noun, self.number, self.det_kind, self.adj = noun_, number, det, adj
        self.gender = noun_.gender
        n = noun_.form(number)
        # elision follows the word right after the determiner
        if adj and adj.pre:
            first_vowel = starts_with_vowel(adj.form(self.gender, number))
            a = adj.form(self.gender, number, before_vowel=noun_.elide)
            body, after_det = "%s %s" % (a, n), a
            vowel = first_vowel
        else:
            a = adj.form(self.gender, number) if adj else None
            body = "%s %s" % (n, a) if adj else n
            after_det = n
            vowel = noun_.elide
        self.adj_form = a
        self.noun_form = n
        if det:
            d = determiner(det, self.gender, number, "a" if vowel else "b")
            if det == "indef" and number == "p" and adj and adj.pre:
                d = "de"  # des + adjective before the noun → de (de grandes maisons)
            self.det = d
            self.text = join_det(d, body)
        else:
            self.det = ""
            self.text = body
        self.after_det = after_det

    @property
    def person(self):
        return 5 if self.number == "p" else 2

    def __str__(self):
        return self.text


def contract(prep, gn_text):
    """à / de + le / les → au, aux, du, des (« à le parc » is never written)."""
    for (p, art), out in {("à", "le "): "au ", ("à", "les "): "aux ",
                          ("de", "le "): "du ", ("de", "les "): "des "}.items():
        if prep == p and gn_text.startswith(art):
            return out + gn_text[len(art):]
    if prep == "de" and starts_with_vowel(gn_text):
        return "d'" + gn_text
    return "%s %s" % (prep, gn_text)


# ----------------------------------------------------------------------------- verbs
class Verb:
    __slots__ = ("inf", "group", "stem_class", "aux", "subj", "obj", "tags", "irr")

    def __init__(self, row, irregular):
        self.inf, self.group, self.stem_class = row["inf"], row["group"], row["stem"]
        self.aux = row["aux"]
        self.subj = set(filter(None, row["subj"].split("|")))
        self.obj = set(filter(None, row["obj"].split("|")))
        self.tags = set(row["tags"].split())
        self.irr = irregular.get(self.inf)

    def __repr__(self):
        return "Verb(%s)" % self.inf

    @property
    def transitive(self):
        return bool(self.obj)

    @property
    def pp(self):
        if self.irr:
            return self.irr["pp"]
        return {"er": self.inf[:-2] + "é", "ir": self.inf[:-2] + "i", "re": self.inf[:-2] + "u"}[self.group]

    def pp_agreed(self, gender, number):
        """The past participle agreed like an adjective (with « être »)."""
        pp = self.pp
        if gender == "f":
            pp += "e"
        if number == "p" and not pp.endswith("s"):
            pp += "s"
        return pp


def _expand_irregular(table):
    out = {}
    for inf, t in table.items():
        if inf.startswith("_"):
            continue
        if "like" in t:
            base, pre = table[t["like"]], t["prefix"]
            t = {k: ([pre + f if f else f for f in v] if isinstance(v, list) else pre + v)
                 for k, v in base.items()}
        out[inf] = t
    return out


@functools.lru_cache(maxsize=None)
def verbs():
    with open(os.path.join(DATA, "fr_irregular.json"), encoding="utf-8") as f:
        irregular = _expand_irregular(json.load(f))
    return tuple(Verb(r, irregular) for r in _read("fr_verbs.csv"))


def verb(inf):
    return next(v for v in verbs() if v.inf == inf)


def _fix_spelling(stem, ending):
    """ç and ge keep the soft sound before a and o (commençons, mangeait)."""
    if ending[:1] in ("a", "o"):
        if stem.endswith("c"):
            return stem[:-1] + "ç"
        if stem.endswith("g"):
            return stem + "e"
    return stem


def _changed_stem(v, stem):
    """The -er stem before a silent ending (and in the future): j'achète, j'appelle,
    il nettoie, je cède."""
    cls = v.stem_class
    if cls == "e_grave":
        i = stem.rfind("e")
        return stem[:i] + "è" + stem[i + 1:]
    if cls == "e_aigu":
        i = stem.rfind("é")
        return stem[:i] + "è" + stem[i + 1:]
    if cls == "double":
        return stem + stem[-1]
    if cls == "y":
        return stem[:-1] + "i"
    return stem


def _regular_stem(v):
    return v.inf[:-2]


def present(v, person):
    if v.irr:
        return v.irr["present"][person]
    stem = _regular_stem(v)
    ending = ENDINGS["present"][v.group][person]
    if v.group == "er" and person in MUTE:
        stem = _changed_stem(v, stem)
    return _fix_spelling(stem, ending) + ending


def _imparfait_stem(v):
    if v.irr:
        if "imparfait" in v.irr:
            return v.irr["imparfait"]
        return v.irr["present"][3][:-3]
    if v.group == "ir":
        return _regular_stem(v) + "iss"
    return _regular_stem(v)


def _futur_stem(v):
    if v.irr:
        return v.irr["futur"]
    if v.group == "er":
        stem = _regular_stem(v)
        if v.stem_class in ("e_grave", "double", "y"):
            stem = _changed_stem(v, stem)
        return stem + "er"
    if v.group == "ir":
        return v.inf
    return v.inf[:-1]


def subjonctif(v, person):
    if v.irr:
        return v.irr["subj"][person]
    if v.group == "ir":
        stem = _regular_stem(v) + "iss"
    else:
        stem = _regular_stem(v)
        if v.group == "er" and person in MUTE:
            stem = _changed_stem(v, stem)
    return stem + ENDINGS["subjonctif"][person]


def imperatif(v, person):
    """``person``: 1 (tu), 3 (nous), 4 (vous). Without the « s » of « tu » for -er verbs
    (Range !), with it for the others (Finis !). None when the verb has no imperative."""
    idx = {1: 0, 3: 1, 4: 2}[person]
    if v.irr and "imp" in v.irr:
        return v.irr["imp"][idx] if v.irr["imp"] else None
    form = present(v, person)
    if person == 1 and v.group == "er":
        form = form[:-1]
    return form


def conjugate(v, tense, person):
    """The conjugated verb alone (« mangeons », « avait fini »); a compound tense's
    participle is agreed by ``compound`` (it needs the subject's gender)."""
    if tense == "present":
        return present(v, person)
    if tense == "imparfait":
        stem = _imparfait_stem(v)
        ending = ENDINGS["imparfait"][person]
        return _fix_spelling(stem, ending) + ending
    if tense in ("futur", "conditionnel"):
        return _futur_stem(v) + ENDINGS[tense][person]
    if tense == "subjonctif":
        return subjonctif(v, person)
    if tense in COMPOUND:
        return compound(v, tense, person, "m")
    raise ValueError(tense)


def compound(v, tense, person, gender="m"):
    """Auxiliary in the simple tense + past participle; with « être » the participle agrees
    with the subject (elle est partie, ils sont allés)."""
    aux = verb(v.aux)
    number = "p" if person >= 3 else "s"
    pp = v.pp_agreed(gender, number) if v.aux == "être" else v.pp
    return "%s %s" % (conjugate(aux, COMPOUND[tense], person), pp)


def subject_pronoun(person, gender="m"):
    m, f = PRONOUNS[person]
    return f if gender == "f" else m


def with_subject(subject, form):
    """« je » + « aime » → « j'aime »; anything else is joined with a space."""
    if subject.lower() == "je" and starts_with_vowel(form):
        return subject[:-1] + "'" + form
    return "%s %s" % (subject, form)


def que(subject):
    """« que » + subject, elided before a vowel (qu'elle, qu'il, qu'on)."""
    return "qu'" + subject if starts_with_vowel(subject) else "que " + subject


def capitalize(text):
    return text[:1].upper() + text[1:] if text else text


def verbs_for(subj_cats, transitive=None):
    """Verbs whose subject may be a noun of ``subj_cats`` (a set)."""
    out = []
    for v in verbs():
        if not v.subj:
            continue
        if not (v.subj & subj_cats):
            continue
        if transitive is not None and v.transitive != transitive:
            continue
        out.append(v)
    return out


ANIMATE = {"person", "animal"}


def subject_cats(n):
    """The categories a verb frame checks for a subject noun."""
    return n.cats | ({"animate"} if n.cats & ANIMATE else set())


def clean(text):
    """Collapse spaces and stray spaces before punctuation (generator output)."""
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r" ([.,])", r"\1", text)
