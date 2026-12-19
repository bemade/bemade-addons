# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Generators of the « Les fractions » cards (task 135): each shipped card's question with
fresh fractions, the distractors made the same way as the card's (the fraction upside down,
the digits run together, the wrong place value…) and, where the card has one, its hint
written for the numbers shown.

Choices are listed in a stable order (smallest first, or sorted labels): the lesson screen
shuffles them anyway.
"""
from fractions import Fraction
from math import gcd

from .core import register

NAMES = {"f": ["Léa", "Emma", "Zoé", "Jasmine"], "m": ["Noah", "Samuel", "Olivier"]}
NUMBERS = ["zéro", "un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf", "dix", "onze", "douze"]
ORDINALS = {2: ("demi", "demis"), 3: ("tiers", "tiers"), 4: ("quart", "quarts")}
SMALLER = "plus petite que %s"
EQUAL = "égale à %s"
BIGGER = "plus grande que %s"


def _ordinal(den, plural):
    if den in ORDINALS:
        return ORDINALS[den][1 if plural else 0]
    word = {5: "cinquième", 6: "sixième", 7: "septième", 8: "huitième", 9: "neuvième", 10: "dixième",
            11: "onzième", 12: "douzième"}[den]
    return word + "s" if plural else word


def words(num, den):
    """3/5 → « trois cinquièmes », 1/2 → « un demi »."""
    return "%s %s" % (NUMBERS[num], _ordinal(den, num > 1))


def _frac(a, b):
    return "%s/%s" % (a, b)


def _opts(right, wrongs, k=3):
    """``right`` + the first distinct wrong labels, ``k`` options in all, sorted."""
    labels = [right]
    for w in wrongs:
        if w and w not in labels:
            labels.append(w)
        if len(labels) == k:
            break
    return [(lb, lb == right) for lb in sorted(labels, key=_sort_key)]


def _sort_key(label):
    try:
        a, b = label.split("/")
        return (0, int(a) / int(b), label)
    except ValueError:
        return (1, 0, label)


def _proper(rng, dmin=2, dmax=12, num_min=1):
    den = rng.randint(dmin, dmax)
    return rng.randint(min(num_min, den - 1), den - 1), den


def _decimal(value_hundredths):
    """37 → « 0,37 », 5 → « 0,05 », 130 → « 1,3 », 50 → « 0,5 »."""
    units, rest = divmod(value_hundredths, 100)
    if rest == 0:
        return str(units)
    digits = "%02d" % rest
    return "%s,%s" % (units, digits.rstrip("0"))


def _hundredths(a, b):
    """a/b in hundredths (b divides 100)."""
    return a * (100 // b)


def _reduce(a, b):
    g = gcd(a, b)
    return a // g, b // g


# ----------------------------------------------------------------------------- reading
@register("math_fractions.parts")
def parts(rng, p):
    """« 3 parts sur 8 » s'écrit…"""
    a, b = _proper(rng, 3, 12)
    other = b - 1 if b - 1 > a else b + 1
    return {"prompt": "« %s parts sur %s » s'écrit…" % (a, b) if a > 1 else "« 1 part sur %s » s'écrit…" % b,
            "options": _opts(_frac(a, b), [_frac(b, a), _frac(a, other)])}


@register("math_fractions.written")
def written(rng, p):
    """« trois cinquièmes » s'écrit…"""
    a, b = _proper(rng, 3, 12, num_min=2)
    return {"prompt": "« %s » s'écrit…" % words(a, b),
            "options": _opts(_frac(a, b), [_frac(b, a), _frac(1, b), _frac(a, b - 1 if b - 1 > a else b + 1)])}


@register("math_fractions.read")
def read(rng, p):
    """« 4/9 se lit… »: the right name; the card's mistakes (the denominator said as a
    number, the fraction read upside down, another fraction's name)."""
    if p.get("small") and rng.random() < 0.5:
        b = rng.randint(2, 4)
    else:
        b = rng.randint(2, 12)
    a = rng.randint(1, b - 1)
    right = words(a, b)
    wrongs = ["%s %s" % (NUMBERS[a], NUMBERS[b]),
              words(a, b + 1 if b < 12 else b - 1)]
    if b <= 12 and a > 1:
        wrongs.insert(1, "%s %s" % (NUMBERS[b], _ordinal(a, True)))
    return {"prompt": "%s se lit…" % _frac(a, b), "options": _opts(right, wrongs)}


@register("math_fractions.term")
def term(rng, p):
    """« Dans 5/6, le dénominateur est… » (or the numerator)."""
    a, b = _proper(rng, 3, 12)
    which = p.get("which", "den")
    right = b if which == "den" else a
    label = "dénominateur" if which == "den" else "numérateur"
    return {"prompt": "Dans %s, le %s est…" % (_frac(a, b), label),
            "options": [(str(x), x == right) for x in sorted({a, b})]}


SHARES = [
    # (sentence: whole cut in b parts, the eater, the question; the whole's name)
    ("Une pizza est coupée en {b} parts égales.", "la pizza", "parts"),
    ("Un gâteau est coupé en {b} parts égales.", "du gâteau", "parts"),
    ("Une tarte est coupée en {b} morceaux égaux.", "la tarte", "morceaux"),
    ("Une barre de chocolat a {b} carrés.", "la barre", "carrés"),
    ("Un ruban est coupé en {b} bouts égaux.", "du ruban", "bouts"),
]
WHOLE = {"la pizza": "de la pizza", "du gâteau": "du gâteau", "la tarte": "de la tarte",
         "la barre": "de la barre", "du ruban": "du ruban"}
VERB = {"la pizza": "mange", "du gâteau": "mange", "la tarte": "mange", "la barre": "mange", "du ruban": "prend"}
VERB_PC = {"mange": "mangé", "prend": "pris"}


@register("math_fractions.story")
def story(rng, p):
    """A whole cut in equal parts; ``ask=eaten`` (what was taken), ``left`` (what is left) or
    ``all`` (every part taken). « Quelle fraction… a-t-elle mangée » agrees with « fraction »."""
    ask = p.get("ask", "eaten")
    sentence, whole, unit = SHARES[rng.randrange(len(SHARES))]
    b = rng.randint(3, 12)
    gender = "f" if rng.random() < 0.5 else "m"
    name = NAMES[gender][rng.randrange(len(NAMES[gender]))]
    pron = "elle" if gender == "f" else "il"
    v = VERB[whole]
    pp = VERB_PC[v] + "e"
    start = sentence.format(b=b)
    if ask == "all":
        prompt = "%s On %s les %s %s. Quelle fraction %s a été %s ?" % (start, v, b, unit, WHOLE[whole], pp)
        return {"prompt": prompt, "options": _opts(_frac(b, b), [_frac(1, b), _frac(0, b)])}
    a = rng.randint(1, b - 1)
    if ask == "left":
        prompt = "%s %s en %s %s. Quelle fraction %s reste-t-il ?" % (start, name, v, a, WHOLE[whole])
        return {"prompt": prompt, "options": _opts(_frac(b - a, b), [_frac(a, b), _frac(b - a, a)])}
    prompt = "%s %s en %s %s. Quelle fraction %s a-t-%s %s ?" % (start, name, v, a, WHOLE[whole], pron, pp)
    return {"prompt": prompt, "options": _opts(_frac(a, b), [_frac(b, a), _frac(a, b + 1)])}


SHAPES = [("Un disque", "du disque"), ("Un rectangle", "du rectangle"), ("Un carré", "du carré"),
          ("Une bande de papier", "de la bande"), ("Un cercle", "du cercle"), ("Un drapeau", "du drapeau")]


@register("math_fractions.equal_parts")
def equal_parts(rng, p):
    """A whole cut in parts, most often not equal: is one part 1/n? (Equal parts: yes.)"""
    shape, of = SHAPES[rng.randrange(len(SHAPES))]
    n = rng.randint(2, 8)
    cut = "coupé" if shape.startswith("Un ") else "coupée"
    if rng.random() < 0.3:
        prompt = "%s est %s en %s parts égales et une part est coloriée. A-t-on colorié %s %s ?" % (
            shape, cut, NUMBERS[n], _frac(1, n), of)
        return {"prompt": prompt, "options": [("Non, les parts doivent être égales", False),
                                              ("Oui, une part sur %s" % NUMBERS[n], True)]}
    prompt = "%s est %s en %s parts pas égales et une part est coloriée. A-t-on colorié %s %s ?" % (
        shape, cut, NUMBERS[n], _frac(1, n), of)
    return {"prompt": prompt, "options": [("Non, les parts doivent être égales", True),
                                          ("Oui, une part sur %s" % NUMBERS[n], False)]}


@register("math_fractions.denominator_says")
def denominator_says(rng, p):
    """« Le dénominateur dit… » / « Le numérateur dit… », with an example fraction."""
    a, b = _proper(rng, 3, 12)
    cut = "en combien de parts égales on coupe le tout"
    take = "combien de parts on prend"
    if rng.random() < 0.5:
        prompt = rng.choice(["Le dénominateur dit…", "Dans %s, le %s du bas dit…" % (_frac(a, b), "nombre"),
                             "Dans %s, le dénominateur (%s) dit…" % (_frac(a, b), b)])
        right, wrong = cut, take
    else:
        prompt = rng.choice(["Le numérateur dit…", "Dans %s, le nombre du haut dit…" % _frac(a, b),
                             "Dans %s, le numérateur (%s) dit…" % (_frac(a, b), a)])
        right, wrong = take, cut
    return {"prompt": prompt, "options": [(cut, cut == right), (take, take == right)]}


# ----------------------------------------------------------------------------- comparing
PHRASES = ["{f}, comparée à {r}, est…", "Compare {f} à {r} : elle est…", "Si on compare {f} à {r}, elle est…"]


def _compare(rng, f, ref, rel, hint):
    prompt = rng.choice(PHRASES).format(f=f, r=ref)
    labels = [SMALLER % ref, EQUAL % ref, BIGGER % ref]
    right = {"lt": 0, "eq": 1, "gt": 2}[rel]
    return {"prompt": prompt, "options": [(lb, i == right) for i, lb in enumerate(labels)], "hint": hint}


@register("math_fractions.half")
def half(rng, p):
    """Compare a/b to 1/2 (``rel`` lt / eq / gt)."""
    rel = p["rel"]
    while True:
        b = rng.randint(3, 16) if rel != "eq" else rng.randrange(4, 31, 2)
        a = rng.randint(1, b - 1)
        if (rel == "lt" and 2 * a < b) or (rel == "eq" and 2 * a == b) or (rel == "gt" and 2 * a > b):
            break
    hint = ("Le double de %s, c'est %s. Plus que %s : plus grande que 1/2 ; égal à %s : égale ; moins : plus petite."
            % (a, 2 * a, b, b))
    return _compare(rng, _frac(a, b), "1/2", rel, hint)


@register("math_fractions.one")
def one(rng, p):
    """Compare a/b to 1 (``rel`` lt / eq / gt)."""
    rel = p["rel"]
    b = rng.randint(2, 12)
    a = {"lt": rng.randint(1, b - 1) if b > 1 else 1, "eq": b, "gt": rng.randint(b + 1, 2 * b + 3)}[rel]
    hint = "Compare le numérateur (%s) au dénominateur (%s)." % (a, b)
    return _compare(rng, _frac(a, b), "1", rel, hint)


@register("math_fractions.value")
def value(rng, p):
    """« 0/7 vaut… » (``kind=zero``) or « 9/9 vaut… » (``kind=whole``)."""
    b = rng.randint(2, 12)
    f = _frac(0, b) if p["kind"] == "zero" else _frac(b, b)
    right = "0" if p["kind"] == "zero" else "1"
    prompt = rng.choice(["%s vaut…", "Combien vaut %s ?", "%s est égale à…"]) % f
    wrongs = ["1", str(b)] if right == "0" else [str(b), "0"]
    return {"prompt": prompt, "options": _opts(right, wrongs)}


# ----------------------------------------------------------------------------- of a number
STORIES = {
    "billes": "{name} donne {f} de ses {n} billes. Combien de billes donne-t-{pron} ?",
    "bonbons": "Dans un sac, {f} des {n} bonbons sont rouges. Combien de bonbons sont rouges ?",
    "pages": "{name} a lu {f} de son livre de {n} pages. Combien de pages a-t-{pron} lues ?",
    "eleves": "Une classe de {n} élèves. {f} de ces élèves ont un chat. Combien d'élèves ont un chat ?",
    "cartes": "{name} a {n} cartes de hockey. {pron_cap} en échange {f}. Combien de cartes échange-t-{pron} ?",
    "pommes": "Un panier contient {n} pommes. {f} des pommes sont vertes. Combien de pommes sont vertes ?",
}


def _of_hint(a, b, n):
    q = n // b
    hint = "%s assiettes : %s ÷ %s = %s dans chaque assiette. J'en prends %s" % (b, n, b, q, a)
    return hint + (" : %s × %s." % (a, q) if a > 1 else ".")


@register("math_fractions.of")
def of(rng, p):
    """« 3/4 de 24 »: ``unit`` (numerator 1) or not; ``dmax`` the largest denominator;
    ``story`` a word problem (a key of ``STORIES``, or ``any``)."""
    dmax = int(p.get("dmax", 10))
    if p.get("unit"):
        b, a = rng.randint(2, dmax), 1
    else:
        b = rng.randint(3, dmax)
        a = rng.choice([x for x in range(2, b) if gcd(x, b) == 1])
    q = rng.randint(2, int(p.get("qmax", 9)))
    n = b * q
    f = _frac(a, b)
    if p.get("story"):
        key = p["story"] if p["story"] != "any" else rng.choice(sorted(STORIES))
        gender = "f" if rng.random() < 0.5 else "m"
        pron = "elle" if gender == "f" else "il"
        prompt = STORIES[key].format(name=rng.choice(NAMES[gender]), f=f, n=n, pron=pron, pron_cap=pron.capitalize())
    else:
        prompt = "%s de %s" % (f, n)
    return {"prompt": prompt, "answer": str(a * q), "hint": _of_hint(a, b, n)}


# ----------------------------------------------------------------------------- equivalent, reduced
@register("math_fractions.equivalent")
def equivalent(rng, p):
    """« 2/3 = ?/12 » (``missing=num``) or « 2/3 = 6/? » (``missing=den``); ``to=100``: a
    fraction made into hundredths."""
    if p.get("to") == "100":
        b = rng.choice([2, 4, 5, 10, 20, 25])
        a = rng.choice([x for x in range(1, b) if gcd(x, b) == 1])
        k = 100 // b
    else:
        a, b = _reduce(*_proper(rng, 2, 10))
        k = rng.randint(2, int(p.get("kmax", 6)))
    if p.get("missing") == "den":
        return {"prompt": "%s = %s/?" % (_frac(a, b), a * k), "answer": str(b * k),
                "hint": "%s × %s = %s, alors %s × %s." % (a, k, a * k, b, k)}
    return {"prompt": "%s = ?/%s" % (_frac(a, b), b * k), "answer": str(a * k),
            "hint": "%s × %s = %s, alors %s × %s." % (b, k, b * k, a, k)}


@register("math_fractions.reduce")
def reduce_(rng, p):
    """« 6/8 = 3/? » (``missing=den``) or « 9/12 = ?/4 » (``missing=num``); ``from=100``:
    hundredths reduced to a unit fraction (« 20/100 = 1/? »)."""
    if p.get("from") == "100":
        b = rng.choice([2, 4, 5, 10, 20, 25, 50])
        a, k = 1, 100 // b
        if rng.random() < 0.4 and b in (4, 5, 10, 20, 25):
            a = rng.choice([x for x in range(2, b) if gcd(x, b) == 1])
        if a == 1:
            return {"prompt": "%s = 1/?" % _frac(a * k, 100), "answer": str(b),
                    "hint": "%s ÷ %s = 1, alors 100 ÷ %s." % (k, k, k)}
        return {"prompt": "%s = ?/%s" % (_frac(a * k, 100), b), "answer": str(a),
                "hint": "100 ÷ %s = %s, alors %s ÷ %s." % (k, b, a * k, k)}
    a, b = _reduce(*_proper(rng, 2, 10))
    k = rng.randint(2, 6)
    if p.get("missing") == "num":
        return {"prompt": "%s = ?/%s" % (_frac(a * k, b * k), b), "answer": str(a),
                "hint": "%s ÷ %s = %s, alors %s ÷ %s." % (b * k, k, b, a * k, k)}
    return {"prompt": "%s = %s/?" % (_frac(a * k, b * k), a), "answer": str(b),
            "hint": "%s ÷ %s = %s, alors %s ÷ %s." % (a * k, k, a, b * k, k)}


@register("math_fractions.simplest")
def simplest(rng, p):
    """« 12/16 en plus simple expression »: the reduced fraction; a half-way reduction, the
    fraction upside down or a wrong numerator as distractors."""
    while True:
        a, b = _reduce(*_proper(rng, 2, 9))
        k = rng.choice([2, 3, 4, 5, 6])
        if a * k <= 40 and b * k <= 40:
            break
    wrongs = []
    for d in (2, 3):
        if k % d == 0 and k != d:
            wrongs.append(_frac(a * k // d, b * k // d))
    if a > 1:
        wrongs.append(_frac(b, a))
    wrongs += [_frac(a + 1, b) if a + 1 < b else None, _frac(a, b + 1), _frac(a * k, b)]
    return {"prompt": "%s en plus simple expression" % _frac(a * k, b * k),
            "options": _opts(_frac(a, b), [w for w in wrongs if w and w != _frac(a, b)])}


@register("math_fractions.irreducible")
def irreducible(rng, p):
    """« Laquelle est irréductible ? »: one irreducible fraction, two that reduce."""
    a, b = _reduce(*_proper(rng, 3, 12))
    while a == 1 and rng.random() < 0.7:
        a, b = _reduce(*_proper(rng, 3, 12))
    right = _frac(a, b)
    wrongs = []
    while len(wrongs) < 2:
        c, d = _reduce(*_proper(rng, 2, 6))
        k = rng.randint(2, 3)
        w = _frac(c * k, d * k)
        if w not in wrongs:
            wrongs.append(w)
    return {"prompt": rng.choice(["Laquelle est irréductible ?", "Laquelle ne peut plus être simplifiée ?"]),
            "options": _opts(right, wrongs)}


# ----------------------------------------------------------------------------- ordering
@register("math_fractions.pick")
def pick_one(rng, p):
    """« Laquelle est la plus grande / petite ? »: ``same=den`` (same denominator),
    ``same=num`` (same numerator) or ``same=related`` (one denominator a multiple of the
    other); ``n`` fractions; ``which=max|min``."""
    n, which, same = int(p.get("n", 3)), p.get("which", "max"), p["same"]
    for _try in range(50):
        if same == "den":
            b = rng.randint(n + 2, 12)
            fr = [(a, b) for a in rng.sample(range(1, b), n)]
        elif same == "num":
            a = rng.randint(1, 4)
            fr = [(a, b) for b in rng.sample(range(a + 1, 13), n)]
        else:
            b = rng.randint(2, 6)
            m = rng.choice([2, 3]) if b <= 4 else 2
            big = b * m
            fr = [(rng.randint(1, b - 1), b)]
            while len(fr) < n:
                f = (rng.randint(1, big - 1), big)
                if all(f[0] * x[1] != x[0] * f[1] for x in fr):
                    fr.append(f)
        values = [x[0] / x[1] for x in fr]
        if len(set(values)) == n:
            break
    target = (max if which == "max" else min)(range(n), key=lambda i: values[i])
    labels = [_frac(*f) for f in fr]
    prompt = "Laquelle est la plus grande ?" if which == "max" else "Laquelle est la plus petite ?"
    return {"prompt": prompt, "options": _opts(labels[target], [lb for i, lb in enumerate(labels) if i != target], k=n)}


@register("math_fractions.order")
def order(rng, p):
    """« Quel ordre est juste ? »: three fractions in increasing order (``same=den``,
    ``unit``: unit fractions, ``related``: related denominators), against the reverse order
    and one swap."""
    same = p["same"]
    for _try in range(50):
        if same == "den":
            b = rng.randint(5, 12)
            fr = [(a, b) for a in rng.sample(range(1, b), 3)]
        elif same == "unit":
            fr = [(1, b) for b in rng.sample(range(2, 13), 3)]
        else:
            b = rng.choice([2, 3, 4, 5])
            m = rng.choice([2, 3]) if b <= 4 else 2
            fr = [(rng.randint(1, b - 1), b)] + [(rng.randint(1, b * m - 1), b * m) for _i in range(2)]
            if rng.random() < 0.5:
                fr[1] = _reduce(*fr[1]) if fr[1][1] != b * m else fr[1]
        if len({x[0] / x[1] for x in fr}) == 3:
            break
    fr.sort(key=lambda x: x[0] / x[1])
    labels = [_frac(*f) for f in fr]
    right = " < ".join(labels)
    wrongs = [" < ".join(reversed(labels)), " < ".join([labels[1], labels[0], labels[2]]),
              " < ".join([labels[0], labels[2], labels[1]])]
    rng.shuffle(wrongs)
    return {"prompt": "Quel ordre est juste ?", "options": _opts(right, wrongs)}


# ----------------------------------------------------------------------------- decimals, percent
def _decimal_pool(kind):
    if kind == "simple":
        pool = [(1, 2), (1, 4), (3, 4), (1, 5), (2, 5), (3, 5), (4, 5)]
        pool += [(a, 20) for a in range(1, 20, 2) if a % 5]
        return pool
    if kind == "tenth":
        return [(a, 10) for a in range(1, 40) if a % 10]
    return [(a, 100) for a in range(1, 100) if a % 10]


@register("math_fractions.to_decimal")
def to_decimal(rng, p):
    """« 3/4 = … »: the decimal; the card's mistakes (the denominator's digits after the
    comma, the digits run together, a place value off by ten)."""
    pool = _decimal_pool(p["kind"])
    a, b = pool[rng.randrange(len(pool))]
    h = _hundredths(a, b) if b != 100 else a
    right = _decimal(h)
    if b == 10:
        wrongs = ["0,0%s" % a if a < 10 else "0,%s" % a, str(a)]
    elif b == 100:
        wrongs = [_decimal(h * 10), "0,0%02d" % a if a < 100 else "0,%s" % a]
    else:
        wrongs = ["0,%s" % b, "%s,%s" % (a, b)]
    return {"prompt": "%s = …" % _frac(a, b), "options": _opts(right, wrongs)}


@register("math_fractions.to_percent")
def to_percent(rng, p):
    """« 3/4 en pourcentage »: the percentage; the card's mistakes (the digits run together,
    the denominator times ten, the numerator alone)."""
    dens = [int(x) for x in p.get("dens", "2,4,5,10,20,25").split(",")]
    b = rng.choice(dens)
    a = rng.choice([x for x in range(1, b) if gcd(x, b) == 1])
    pc = a * 100 // b
    cands = [int("%s%s" % (a, b)), b * 10, a, a * 10, 100 - pc]
    wrongs = ["%s %%" % c for c in cands if 0 < c < 100 and c != pc]
    return {"prompt": "%s en pourcentage" % _frac(a, b), "options": _opts("%s %%" % pc, wrongs)}


@register("math_fractions.decimal_to_percent")
def decimal_to_percent(rng, p):
    """« 0,4 en pourcentage »: tenths and hundredths."""
    h = rng.randint(1, 99)
    d = _decimal(h)
    wrongs = []
    if h % 10 == 0:
        wrongs.append("%s %%" % (h // 10))
    else:
        wrongs.append("%s %%" % _decimal(h * 10))
    wrongs.append("%s %%" % d)
    return {"prompt": "%s en pourcentage" % d, "options": _opts("%s %%" % h, wrongs)}


@register("math_fractions.decimal_to_fraction")
def decimal_to_fraction(rng, p):
    """« 0,25 en fraction »: the fraction in its simplest form; the digits over ten, the
    fraction upside down."""
    pool = [(1, 2), (1, 4), (3, 4), (1, 5), (2, 5), (3, 5), (4, 5)] + [(a, 20) for a in range(1, 20, 2) if a % 5] \
        + [(a, 10) for a in (1, 3, 7, 9)] + [(a, 25) for a in range(1, 25) if a % 5]
    a, b = pool[rng.randrange(len(pool))]
    h = _hundredths(a, b)
    d = _decimal(h)
    digits = d.split(",")[1]
    wrongs = ["%s/10" % int(digits) if len(digits) == 2 else "%s/100" % digits,
              _frac(b, a) if a > 1 else None, _frac(a, b + 1)]
    return {"prompt": "%s en fraction" % d, "options": _opts(_frac(a, b), wrongs)}


@register("math_fractions.percent_to_fraction")
def percent_to_fraction(rng, p):
    """« 60 % en fraction »: the simplest fraction; the percent over a hundred with a
    digit dropped, the tens upside down."""
    b = rng.choice([2, 4, 5, 10, 20, 25])
    a = rng.randint(1, b - 1)
    a, b = _reduce(a, b)
    pc = a * 100 // b
    wrongs = []
    if pc % 10 == 0:
        wrongs += ["%s/100" % (pc // 10), _frac(1, pc // 10) if pc // 10 > 1 else None]
    else:
        wrongs += ["%s/10" % pc, _frac(b, a) if a > 1 else None]
    wrongs.append(_frac(b, a) if a > 1 else _frac(a, b * 2))
    return {"prompt": "%s %% en fraction" % pc, "options": _opts(_frac(a, b), wrongs)}


# ----------------------------------------------------------------------------- tiles (task 137)
# Ordering and matching cards: the learner moves tiles. Every label of a card is unique, and
# the values of an ordering card are all different (never two equivalent fractions).
ASC, DESC = "du plus petit au plus grand", "du plus grand au plus petit"


def _direction(rng):
    return rng.random() < 0.5


def _ordered(fracs, ascending):
    """Labels of ``(a, b)`` fractions in value order."""
    return [_frac(a, b) for a, b in sorted(fracs, key=lambda f: f[0] / f[1], reverse=not ascending)]


def _distinct_values(fracs):
    return len({Fraction(a, b) for a, b in fracs}) == len(fracs)


def _same_den(rng):
    b = rng.randint(5, 12)
    return [(a, b) for a in rng.sample(range(1, b), 4)], \
        "Même dénominateur : compare les numérateurs. Plus le numérateur est grand, plus la fraction est grande."


def _same_num(rng):
    a = rng.randint(1, 4)
    dens = rng.sample(range(a + 1, 13), 4)
    return [(a, b) for b in dens], \
        ("Même numérateur : plus le dénominateur est grand, plus les parts sont petites. %s/%s est plus "
         "petite que %s/%s." % (a, max(dens), a, min(dens)))


ZONES = ("zero", "below", "half", "above", "one", "over")


def _in_zone(rng, zone):
    """A fraction of the zone: 0, under ½, ½, between ½ and 1, 1, over 1 (denominator 2 to 12)."""
    while True:
        b = rng.randint(2, 12)
        if zone == "zero":
            return 0, b
        if zone == "half":
            if b % 2 == 0:
                return b // 2, b
            continue
        if zone == "one":
            return b, b
        if zone == "over":
            return rng.randint(b + 1, 2 * b - 1) if b > 2 else 3, b
        pool = [a for a in range(1, b) if (2 * a < b if zone == "below" else 2 * a > b)]
        if pool:
            return rng.choice(pool), b


def _benchmarks(rng):
    for _try in range(50):
        zones = sorted(rng.sample(ZONES, 4), key=ZONES.index)
        fracs = [_in_zone(rng, z) for z in zones]
        if len({f[1] for f in fracs}) >= 3 and _distinct_values(fracs):
            return fracs, ("Compare chaque fraction à 1/2 et à 1 : double le numérateur et compare-le au "
                           "dénominateur. Le numérateur égal au dénominateur : la fraction vaut 1.")
    raise ValueError("no benchmark set")


COMMON = {8: [2, 4, 8], 10: [2, 5, 10], 12: [2, 3, 4, 6, 12]}


def _mixed(rng):
    """Four fractions whose denominators divide 8, 10 or 12 (at least 3 different ones), all
    of different values: the hint puts them on the common denominator."""
    for _try in range(100):
        common = rng.choice(sorted(COMMON))
        nums = rng.sample(range(1, common), 4)
        fracs = []
        for n in nums:
            dens = [d for d in COMMON[common] if (n * d) % common == 0]
            d = rng.choice(dens)
            fracs.append((n * d // common, d))
        if len({f[1] for f in fracs}) >= 3:
            shown = ", ".join("%s = %s/%s" % (_frac(*f), f[0] * common // f[1], common)
                              for f in sorted(fracs, key=lambda f: f[0] / f[1]) if f[1] != common)
            return fracs, "Mets-les toutes sur %s : %s." % (common, shown)
    raise ValueError("no mixed set")


FAMILIES = {"den": _same_den, "num": _same_num, "bench": _benchmarks, "mixed": _mixed}


@register("math_fractions.order_tiles")
def order_tiles(rng, p):
    """Ordering card: four fractions to put in order (``family`` den / num / bench / mixed),
    from the smallest or from the largest."""
    fracs, hint = FAMILIES[p.get("family", "den")](rng)
    ascending = _direction(rng)
    return {"prompt": "Range ces fractions %s." % (ASC if ascending else DESC),
            "order": _ordered(fracs, ascending), "hint": hint}


FDP_FRACTIONS = [(1, 2), (1, 4), (3, 4), (1, 5), (2, 5), (3, 5), (4, 5), (1, 10), (3, 10), (7, 10), (9, 10),
                 (1, 20), (3, 20), (7, 20), (9, 20), (11, 20), (1, 25), (2, 25), (3, 25)]


def _pct(h):
    return "%s %%" % h


@register("math_fractions.order_fdp")
def order_fdp(rng, p):
    """Ordering card: a fraction, a decimal and a percentage (and one more of any form), all
    of different values, to put in order."""
    forms = ["frac", "dec", "pct", rng.choice(["frac", "dec", "pct"])]
    rng.shuffle(forms)
    tiles, used = [], set()
    for form in forms:
        while True:
            if form == "frac":
                a, b = rng.choice(FDP_FRACTIONS)
                h, label = _hundredths(a, b), _frac(a, b)
            else:
                h = rng.randint(1, 99) if rng.random() < 0.3 else rng.randrange(5, 100, 5)
                label = _decimal(h) if form == "dec" else _pct(h)
            if h not in used:
                used.add(h)
                tiles.append((h, label))
                break
    ascending = _direction(rng)
    tiles.sort(reverse=not ascending)
    shown = ", ".join("%s = %s" % (label, _pct(h)) for h, label in tiles if not label.endswith("%"))
    return {"prompt": "Range ces nombres %s." % (ASC if ascending else DESC),
            "order": [label for _h, label in tiles],
            "hint": "Écris-les tous en pourcentage : %s." % shown}


@register("math_fractions.match_fdp")
def match_fdp(rng, p):
    """Matching card: four fractions, each with its decimal (``to=decimal``) or its
    percentage (``to=percent``)."""
    to = p.get("to", "decimal")
    fracs = rng.sample(FDP_FRACTIONS, 4)
    pairs = []
    for a, b in fracs:
        h = _hundredths(a, b)
        pairs.append((_frac(a, b), _decimal(h) if to == "decimal" else _pct(h)))
    a, b = fracs[0]
    k = 100 // b
    if to == "decimal":
        prompt = "Associe chaque fraction à son nombre décimal."
        hint = "Ramène la fraction sur 100 : %s = %s/100 = %s." % (_frac(a, b), a * k, _decimal(a * k))
    else:
        prompt = "Associe chaque fraction à son pourcentage."
        hint = "Ramène la fraction sur 100 : %s = %s/100 = %s." % (_frac(a, b), a * k, _pct(a * k))
    return {"prompt": prompt, "pairs": pairs, "hint": hint}


@register("math_fractions.match_equivalent")
def match_equivalent(rng, p):
    """Matching card: four fractions of different values, each with an equivalent one —
    multiplied (« 2/3 ↔ 8/12 ») or reduced (« 6/8 ↔ 3/4 »), the kind drawn per card."""
    reduce_ = rng.random() < 0.5
    for _try in range(100):
        bases = set()
        while len(bases) < 4:
            bases.add(_reduce(*_proper(rng, 2, 9)))
        pairs = []
        for a, b in sorted(bases):
            k = rng.randint(2, 5 if b <= 5 else 3)
            pairs.append(((_frac(a * k, b * k), _frac(a, b)) if reduce_ else (_frac(a, b), _frac(a * k, b * k)), k))
        labels = [x for (l, r), _k in pairs for x in (l, r)]
        if len(set(labels)) == len(labels):
            break
    (left, right), k = pairs[0]
    if reduce_:
        prompt = "Associe chaque fraction à sa fraction réduite."
        hint = "Divise le haut et le bas par le même nombre : %s, ÷ %s, donne %s." % (left, k, right)
    else:
        prompt = "Associe chaque fraction à une fraction équivalente."
        hint = "Multiplie le haut et le bas par le même nombre : %s, × %s, donne %s." % (left, k, right)
    return {"prompt": prompt, "pairs": [pair for pair, _k in pairs], "hint": hint}


# ----------------------------------------------------------------------------- drawn cards (task 142)
SHAPE_NAMES = {"bar": "de la bande", "circle": "du disque", "grid": "du rectangle"}
SHAPE_WORDS = {"bar": "la bande est coupée", "circle": "le disque est coupé", "grid": "le rectangle est coupé"}
GRIDS = {4: (2, 2), 6: (2, 3), 8: (2, 4), 9: (3, 3), 10: (2, 5)}  # a grid only where the parts make a rectangle
EQUIV_BASES = [(1, 2), (1, 3), (2, 3), (1, 4), (3, 4), (1, 5), (2, 5), (3, 5), (4, 5)]


def _shape_fraction(rng, kind):
    """A proper fraction a/b (b from 2 to 10) a ``kind`` shape can show."""
    if kind == "any":
        kind = rng.choice(list(SHAPE_NAMES))
    b = rng.choice(sorted(GRIDS)) if kind == "grid" else rng.randint(2, 10)
    return kind, rng.randint(1, b - 1), b


@register("math_fractions.shade")
def shade(rng, p):
    """Shading card: « Colorie 3/8 de la bande. » (``shape`` bar / circle / grid / any). Any
    parts count: only their number is judged."""
    kind, a, b = _shape_fraction(rng, p.get("shape", "bar"))
    return {"prompt": "Colorie %s %s." % (_frac(a, b), SHAPE_NAMES[kind]),
            "shade": [(kind, GRIDS[b] if kind == "grid" else b, a)],
            "hint": "Le bas (%d) : %s en %d parts égales. Le haut (%d) : j'en colorie %d." % (
                b, SHAPE_WORDS[kind], b, a, a)}


@register("math_fractions.shade_equivalent")
def shade_equivalent(rng, p):
    """Shading card, two strips: « Colorie 2/4 de la bande du haut et 1/2 de la bande du
    bas. » Both must be right; the same length ends up coloured."""
    a, b = rng.choice(EQUIV_BASES)
    k = rng.choice([k for k in (2, 3, 4, 5) if b * k <= 12])
    small, big = (a, b), (a * k, b * k)
    top, bottom = (big, small) if rng.random() < 0.5 else (small, big)
    return {"prompt": "Colorie %s de la bande du haut et %s de la bande du bas." % (_frac(*top), _frac(*bottom)),
            "shade": [("bar", top[1], top[0]), ("bar", bottom[1], bottom[0])],
            "hint": "%s et %s sont équivalentes (× %d en haut et en bas) : colorie la même longueur sur les "
                    "deux bandes." % (_frac(*small), _frac(*big), k)}


@register("math_fractions.shaded_read")
def shaded_read(rng, p):
    """« Quelle fraction est coloriée ? » under a drawn strip, disc or grid (choices). The
    wrong choices are the classic mix-ups: the fraction upside down (b/a), the parts left
    white ((b−a)/b) and coloured over white (a/(b−a))."""
    kind, a, b = _shape_fraction(rng, "any")
    if kind == "bar":
        figure = "bar n=%d shade=%d" % (b, a)
    elif kind == "circle":
        figure = "circle parts=%d shade=%d" % (b, a)
    else:
        figure = "grid r=%d c=%d shade=%d" % (GRIDS[b] + (a,))
    return {"prompt": "Quelle fraction est coloriée ?", "figure": figure,
            "options": _opts(_frac(a, b), [_frac(b, a), _frac(b - a, b), _frac(a, b - a)], k=4),
            "hint": "%d parts égales en tout (le bas), %d coloriées (le haut) : %s." % (b, a, _frac(a, b))}


def _bonds(k, adj=""):
    """« 1 bond », « 3 bonds », « 1 grand bond », « 3 grands bonds »."""
    if adj:
        return "%d %s bond" % (k, adj) if k == 1 else "%d %ss bonds" % (k, adj)
    return "%d bond" % k if k == 1 else "%d bonds" % k


def _line(n, at, labels):
    return {"n": n, "at": at, "labels": labels}


@register("math_fractions.line_place")
def line_place(rng, p):
    """Number line card: « Place 3/8 sur la droite. » ``kind=simple``: a/b on a 0–1 line cut
    in b (``upto=2``: a 0–2 line, fractions past 1 too); ``kind=multiple``: a/b on a line cut
    in a multiple of b (1/4 on eighths); ``kind=equiv``: a fraction that is not reduced (3/6),
    the hint names the simpler one (1/2)."""
    kind = p.get("kind", "simple")
    if kind == "equiv":
        while True:
            b = rng.randint(4, 10)
            a = rng.randint(2, b - 2)
            if gcd(a, b) > 1:
                break
        r = _reduce(a, b)
        if r == (1, 2):
            hint = "%s = 1/2 : c'est au milieu de la droite, entre 0 et 1." % _frac(a, b)
        else:
            hint = "%s = %s : coupe la droite en %d parts égales et avance de %s ; c'est aussi %s de 1/%d." % (
                _frac(a, b), _frac(*r), r[1], _bonds(r[0]), _bonds(a), b)
        return {"prompt": "Place %s sur la droite." % _frac(a, b), "line": _line(b, a, {0: "0", b: "1"}),
                "hint": hint}
    if kind == "multiple":
        b = rng.randint(2, 5)
        k = rng.choice([k for k in (2, 3, 4) if b * k <= 12])
        a = rng.randint(1, b - 1)
        n = b * k
        return {"prompt": "Place %s sur la droite." % _frac(a, b), "line": _line(n, a * k, {0: "0", n: "1"}),
                "hint": "%s = %s : chaque petit bond vaut 1/%d, avance de %s." % (_frac(a, b), _frac(a * k, n), n, _bonds(a * k))}
    if p.get("upto") == "2":
        b = rng.randint(2, 6)
        a = rng.choice([x for x in range(1, 2 * b) if x != b])
        return {"prompt": "Place %s sur la droite." % _frac(a, b),
                "line": _line(2 * b, a, {0: "0", b: "1", 2 * b: "2"}),
                "hint": "Ici 1 = %s : chaque bond vaut 1/%d, avance de %s depuis 0." % (_frac(b, b), b, _bonds(a))}
    b = rng.randint(2, 10)
    a = rng.randint(1, b - 1)
    return {"prompt": "Place %s sur la droite." % _frac(a, b), "line": _line(b, a, {0: "0", b: "1"}),
            "hint": "La droite de 0 à 1 est coupée en %d parts égales : avance de %s depuis 0." % (b, _bonds(a))}


@register("math_fractions.line_decimal")
def line_decimal(rng, p):
    """Number line card with a decimal: « Place 0,3 sur la droite. » ``step=10``: tenths on a
    line from 0 to 1 or from 1 to 2 cut in 10; ``step=4``: 0,25 / 0,5 / 0,75 on a line cut
    in 4; ``step=100``: hundredths on a 0–1 line of 100 small steps (0,5 labelled; ``tenths``:
    only whole tenths, 0,7 = 0,70)."""
    step = int(p.get("step", "10"))
    start = rng.choice([0, 1]) if step in (10, 4) else 0
    if step == 100:
        k = rng.choice([x for x in range(10 if p.get("tenths") else 5, 100, 10 if p.get("tenths") else 5) if x != 50])
        value = _decimal(k)
        tens, units = divmod(k, 10)
        if units:
            hint = "%s = %d centièmes : %s de 0,1, puis %s de 0,01." % (value, k, _bonds(tens, "grand"),
                                                                 _bonds(units, "petit"))
        else:
            hint = "%s = %s0 = %d centièmes : %s de 0,1." % (value, value, k, _bonds(tens, "grand"))
        return {"prompt": "Place %s sur la droite." % value,
                "line": _line(100, k, {0: "0", 50: "0,5", 100: "1"}), "hint": hint}
    labels = {0: str(start), step: str(start + 1)}
    if step == 4:
        k = rng.randint(1, 3)
        value = _decimal(start * 100 + 25 * k)
        return {"prompt": "Place %s sur la droite." % value, "line": _line(4, k, labels),
                "hint": "%s = %d + %s : la droite est coupée en 4 parts égales, avance de %s depuis %d." % (
                    value, start, _frac(k, 4), _bonds(k), start) if start else
                "%s = %s : la droite est coupée en 4 parts égales, avance de %s depuis 0." % (value, _frac(k, 4), _bonds(k))}
    k = rng.randint(1, 9)
    value = _decimal(start * 100 + 10 * k)
    return {"prompt": "Place %s sur la droite." % value, "line": _line(10, k, labels),
            "hint": "%s : de %d à %d il y a 10 bonds égaux de 0,1, avance de %s depuis %d." % (
                value, start, start + 1, _bonds(k), start)}
