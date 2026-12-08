# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Generators of the « La géométrie » cards (task 135).

A figure card keeps its question and its answer; the figure is drawn again turned and sized
differently (and, where the answer allows it, another figure with the same answer: any
pentagon for « un pentagone », either isosceles triangle for « isocèle »). Every figure is
checked against ``figures.facts`` before it is shown, so a version never claims what its
drawing does not show. The radius / diameter and the « how many » cards draw fresh numbers
or solids.
"""
import math

from .core import register

try:
    from ..models import figures
except ImportError:  # outside Odoo (tools/variety_check.py): the drawing module is plain Python
    import importlib.util
    import os
    _spec = importlib.util.spec_from_file_location(
        "homeschool_practice_figures", os.path.join(os.path.dirname(os.path.dirname(__file__)), "models", "figures.py"))
    figures = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(figures)

TRI_OPTIONS = {
    # answer: (figure kinds drawing it, the other options of the card)
    "équilatéral": (["equilateral"], ["scalène", "rectangle"]),
    "isocèle": (["isosceles", "isosceles-obtuse"], ["équilatéral", "scalène"]),
    "scalène": (["scalene", "obtuse"], ["isocèle", "équilatéral"]),
    "rectangle": (["right"], ["équilatéral", "isocèle"]),
    "rectangle et isocèle": (["right-isosceles"], ["rectangle et scalène", "équilatéral"]),
}
QUAD_KINDS = {
    "carré": ["square"], "rectangle": ["rectangle"], "losange": ["rhombus"], "parallélogramme": ["parallelogram"],
    "trapèze": ["trapezoid", "isosceles-trapezoid", "right-trapezoid"], "quadrilatère (aucun autre nom)": ["any"],
}
POLY_NAMES = {3: "un triangle", 4: "un quadrilatère", 5: "un pentagone", 6: "un hexagone", 7: "un heptagone",
              8: "un octogone"}
# non-convex polygons (an arrow, an L, a notch, a dart…) — checked by ``figures.facts``
CONCAVE = [
    [(0, 0), (3, 0), (3, 1), (1, 1), (1, 2.5), (0, 2.5)],
    [(0, 0), (1.5, 0.8), (3, 0), (1.5, 2.4)],
    [(0, 0), (3, 0), (3, 2), (1.5, 1), (0, 2)],
    [(0, 0), (2, 0), (2, 0.8), (3, 0.8), (3, 1.8), (0, 1.8)],
    [(0, 1), (1.2, 1.4), (1.6, 2.6), (2, 1.4), (3.2, 1), (2, 0.6), (1.6, -0.6), (1.2, 0.6)],
    [(0, 0), (1, 0.6), (2, 0), (2, 2), (0, 2)],
    [(0, 0), (3, 0), (3, 2.4), (2, 2.4), (2, 1), (1, 1), (1, 2.4), (0, 2.4)],
]


def _turn(rng, step=5):
    return rng.randrange(0, 360, step)


def _size(rng, lo=0.6, hi=1.0):
    return round(rng.choice([lo + 0.05 * i for i in range(int(round((hi - lo) / 0.05)) + 1)]), 2)


def _num(x):
    return ("%.2f" % x).rstrip("0").rstrip(".")


def _pts(points):
    return "/".join("%s,%s" % (_num(x), _num(y)) for x, y in points)


def _sorted_opts(right, wrongs):
    labels = [right] + [w for w in wrongs if w != right]
    return [(lb, lb == right) for lb in sorted(labels)]


def _random_convex(rng, n):
    """A convex polygon with ``n`` sides, not regular (points on an ellipse, uneven)."""
    while True:
        angles = sorted(rng.uniform(0, 2 * math.pi) for _i in range(n))
        gaps = [(angles[(i + 1) % n] - angles[i]) % (2 * math.pi) for i in range(n)]
        if min(gaps) > 0.6:
            break
    rx, ry = rng.uniform(1.2, 1.8), rng.uniform(0.9, 1.4)
    return [(round(rx * math.cos(a), 2), round(ry * math.sin(a), 2)) for a in angles]


def _polygon_spec(rng, n):
    """A polygon with ``n`` sides: regular, or an uneven convex one."""
    if rng.random() < 0.5:
        spec = "regular n=%s rot=%s s=%s" % (n, _turn(rng), _size(rng, 0.65, 0.9))
    else:
        spec = "poly pts=%s rot=%s s=%s" % (_pts(_random_convex(rng, n)), _turn(rng), _size(rng, 0.7, 0.95))
    assert figures.facts(spec)["sides"] == n
    return spec


# ----------------------------------------------------------------------------- polygons
@register("math_geometry.open_line")
def open_line(rng, p):
    """« Cette ligne est… »: an open broken line (2 to 4 segments)."""
    k = rng.randint(3, 5)
    pts = [(i * 1.0, rng.choice([0.0, 1.2]) if i % 2 == 0 else rng.choice([1.2, 1.6, 0.4])) for i in range(k)]
    pts = [(x, 0.0 if i % 2 == 0 else y) for i, (x, y) in enumerate(pts)]
    spec = "open pts=%s rot=%s s=%s" % (_pts(pts), rng.randrange(-20, 25, 5), _size(rng, 0.7, 0.9))
    return {"prompt": "Cette ligne est…", "figure": spec,
            "options": _sorted_opts("une ligne brisée ouverte", ["une ligne brisée fermée", "une ligne courbe"])}


@register("math_geometry.is_polygon")
def is_polygon(rng, p):
    """« Cette figure est-elle un polygone ? »: ``case=polygon`` (yes), ``semidisk`` (a
    curved side), ``open`` (not closed)."""
    case = p["case"]
    if case == "polygon":
        spec = _polygon_spec(rng, rng.randint(3, 8))
        right, wrongs = "Oui, une ligne brisée fermée", ["Non, elle n'est pas fermée", "Non, elle a un côté courbe"]
    elif case == "semidisk":
        spec = "semidisk rot=%s s=%s" % (_turn(rng, 10), _size(rng, 0.7, 0.9))
        right, wrongs = "Non, un de ses côtés est courbe", ["Oui, elle est fermée", "Oui, elle a 2 côtés"]
    else:
        k = rng.randint(4, 6)
        pts = _random_convex(rng, k + 1)[:k]
        spec = "open pts=%s rot=%s s=%s" % (_pts(pts), _turn(rng), _size(rng, 0.75, 0.95))
        right = "Non, la ligne n'est pas fermée"
        wrongs = ["Oui, elle a seulement des segments", "Oui, elle a %s sommets" % k]
    f = figures.facts(spec)
    assert f["polygon"] == (case == "polygon")
    return {"prompt": "Cette figure est-elle un polygone ?", "figure": spec, "options": _sorted_opts(right, wrongs)}


@register("math_geometry.count_sides")
def count_sides(rng, p):
    """« Combien de côtés (sommets) a ce polygone ? » (keypad)."""
    n = rng.randint(int(p.get("lo", 3)), int(p.get("hi", 8)))
    if rng.random() < 0.25 and n in (5, 6, 8):
        pts = CONCAVE[{6: 0, 5: 2, 8: 4}[n]]
        spec = "poly pts=%s rot=%s s=%s" % (_pts(pts), _turn(rng, 10), _size(rng, 0.7, 0.9))
    else:
        spec = _polygon_spec(rng, n)
    f = figures.facts(spec)
    what = p.get("what", "côtés")
    return {"prompt": "Combien de %s a ce polygone ?" % what, "figure": spec, "answer": str(f["sides"])}


@register("math_geometry.convex")
def convex(rng, p):
    """« Ce polygone est… » convexe / non convexe."""
    if p["convex"] == "1":
        spec = _polygon_spec(rng, rng.randint(3, 8))
    else:
        pts = CONCAVE[rng.randrange(len(CONCAVE))]
        spec = "poly pts=%s rot=%s s=%s" % (_pts(pts), _turn(rng, 10), _size(rng, 0.7, 0.9))
    f = figures.facts(spec)
    right = "convexe" if f["convex"] else "non convexe"
    assert (right == "convexe") == (p["convex"] == "1")
    return {"prompt": "Ce polygone est…", "figure": spec,
            "options": [(lb, lb == right) for lb in ("convexe", "non convexe")]}


@register("math_geometry.polygon_name")
def polygon_name(rng, p):
    """« Quel est ce polygone ? »: 4 to 8 sides."""
    n = rng.choice([4, 5, 6, 8] if not p.get("all") else [3, 4, 5, 6, 7, 8])
    spec = _polygon_spec(rng, n)
    right = POLY_NAMES[figures.facts(spec)["sides"]]
    near = [POLY_NAMES[m] for m in (n - 1, n + 1, n - 2, n + 2, n - 3) if m in POLY_NAMES and m != 7]
    return {"prompt": "Quel est ce polygone ?", "figure": spec, "options": _sorted_opts(right, near[:2])}


@register("math_geometry.name_from_sides")
def name_from_sides(rng, p):
    """« Un polygone qui a 6 côtés s'appelle… » (no figure)."""
    n = rng.choice([3, 4, 5, 6, 8])
    phrase = rng.choice(["Un polygone qui a %s côtés s'appelle…", "Un polygone à %s côtés s'appelle…",
                         "Un polygone qui a %s sommets s'appelle…", "Un polygone de %s côtés est…",
                         "Comment appelle-t-on un polygone qui a %s côtés ?"])
    others = [POLY_NAMES[m] for m in (3, 4, 5, 6, 8) if m != n]
    rng.shuffle(others)
    return {"prompt": phrase % n, "options": _sorted_opts(POLY_NAMES[n], others[:2])}


# ----------------------------------------------------------------------------- triangles, quadrilaterals
@register("math_geometry.triangle")
def triangle(rng, p):
    """« Quel est ce triangle ? »: ``name`` (a key of ``TRI_OPTIONS``, ``_`` for spaces)."""
    name = p["name"]
    kinds, wrongs = TRI_OPTIONS[name]
    kind = rng.choice(kinds)
    spec = "tri kind=%s rot=%s s=%s" % (kind, _turn(rng), _size(rng, 0.6, 0.95))
    names = figures.facts(spec)["triangle"]
    assert all(part in names for part in name.split(" et "))
    out = {"prompt": "Ce triangle est…" if " et " in name else "Quel est ce triangle ?", "figure": spec,
           "options": _sorted_opts(name, wrongs)}
    if name == "scalène":
        out["hint"] = "Aucun petit trait : aucun côté n'est égal à un autre."
    return out


@register("math_geometry.quad")
def quad(rng, p):
    """« Quel est le nom le plus précis de ce quadrilatère ? »: ``name`` the answer,
    ``wrongs`` the card's other options (``,``-separated, ``_`` for spaces)."""
    name = p["name"]
    kind = rng.choice(QUAD_KINDS[name])
    spec = "quad kind=%s rot=%s s=%s" % (kind, _turn(rng), _size(rng, 0.6, 0.95))
    best = figures.most_specific(figures.facts(spec)["quad"])
    assert best == name.split(" ")[0], (best, name)
    out = {"prompt": "Quel est le nom le plus précis de ce quadrilatère ?", "figure": spec,
           "options": _sorted_opts(name, p["wrongs"].split(","))}
    if name == "carré" and int(spec.split("rot=")[1].split()[0]) % 90:
        out["hint"] = "Un carré penché reste un carré : 4 côtés égaux et 4 angles droits."
    if name.startswith("quadrilatère"):
        out["hint"] = "Aucune marque : pas de côtés parallèles, pas de côtés égaux, pas d'angle droit."
    return out


# ----------------------------------------------------------------------------- circle
CIRCLE = {
    "center": ("le centre", ["le rayon", "le disque", "le diamètre"]),
    "radius": ("le rayon", ["le diamètre", "le centre", "la circonférence"]),
    "diameter": ("le diamètre", ["le rayon", "la circonférence", "le disque"]),
    "circumference": ("la circonférence", ["le disque", "le diamètre", "le rayon"]),
    "disk": ("le disque", ["la circonférence", "le centre", "le rayon"]),
    "angle": ("un angle au centre", ["le rayon", "le diamètre"]),
}


@register("math_geometry.circle_part")
def circle_part(rng, p):
    """« Comment s'appelle la partie en orange ? »"""
    right, wrongs = CIRCLE[p["mark"]]
    wrongs = list(wrongs)
    rng.shuffle(wrongs)
    spec = "circle mark=%s rot=%s s=%s" % (p["mark"], _turn(rng), _size(rng, 0.65, 1.0))
    return {"prompt": "Comment s'appelle la partie en orange ?", "figure": spec,
            "options": _sorted_opts(right, wrongs[:2])}


@register("math_geometry.radius")
def radius(rng, p):
    """Radius → diameter (``ask=diameter``) or diameter → radius (``ask=radius``); ``figure``:
    the circle drawn with the given length on it."""
    unit = rng.choice(p.get("units", "cm,m,mm").split(","))
    r = rng.randint(2, 30)
    if p["ask"] == "diameter":
        prompt = "Le rayon mesure %s %s. Le diamètre mesure ___ %s." % (r, unit, unit)
        mark, label, answer = "radius", r, 2 * r
    else:
        prompt = "Le diamètre mesure %s %s. Le rayon mesure ___ %s." % (2 * r, unit, unit)
        mark, label, answer = "diameter", 2 * r, r
    out = {"prompt": prompt, "answer": str(answer)}
    if p.get("figure"):
        out["figure"] = "circle mark=%s rot=%s label=%s_%s s=%s" % (mark, _turn(rng), label, unit, _size(rng, 0.7, 0.9))
    return out


# ----------------------------------------------------------------------------- angles, lines
@register("math_geometry.angle")
def angle(rng, p):
    """« Cet angle est… »: ``kind`` droit / aigu / obtus."""
    kind = p["kind"]
    deg = {"droit": 90, "aigu": rng.randrange(20, 76, 5), "obtus": rng.randrange(105, 166, 5)}[kind]
    spec = "angle deg=%s rot=%s s=%s" % (deg, _turn(rng), _size(rng, 0.65, 1.0))
    assert figures.facts(spec)["angle"] == kind
    return {"prompt": "Cet angle est…", "figure": spec,
            "options": _sorted_opts(kind, [k for k in ("droit", "aigu", "obtus") if k != kind])}


@register("math_geometry.lines")
def lines(rng, p):
    """« Ces deux droites sont… » parallèles / perpendiculaires; ``kind=secant``: « Ces
    droites sont-elles perpendiculaires ? » (no)."""
    kind = p["kind"]
    if kind == "secant":
        deg = rng.choice(list(range(30, 76, 5)) + list(range(105, 151, 5)))
        spec = "lines kind=secant deg=%s rot=%s s=%s" % (deg, _turn(rng), _size(rng, 0.7, 1.0))
        return {"prompt": "Ces droites sont-elles perpendiculaires ?", "figure": spec, "options": _sorted_opts(
            "Non, elles se croisent sans angle droit",
            ["Oui, elles se croisent à angle droit", "Non, elles sont parallèles"])}
    spec = "lines kind=%s rot=%s s=%s" % (kind, _turn(rng), _size(rng, 0.65, 1.0))
    right = figures.facts(spec)["lines"]
    return {"prompt": "Ces deux droites sont…", "figure": spec,
            "options": [(lb, lb == right) for lb in ("parallèles", "perpendiculaires")]}


# ----------------------------------------------------------------------------- solids
SOLID_NAMES = {"cube": "un cube", "box": "un prisme", "prism3": "un prisme", "prism6": "un prisme",
               "pyramid4": "une pyramide", "pyramid3": "une pyramide", "cylinder": "un cylindre",
               "cone": "un cône", "sphere": "une boule"}
NAMED = {  # solid: (subject, gender) for « Un cube a ___ faces. »
    "cube": "Un cube", "box": "Un prisme à base rectangulaire", "prism3": "Un prisme à base triangulaire",
    "prism6": "Un prisme à base hexagonale", "pyramid4": "Une pyramide à base carrée",
    "pyramid3": "Une pyramide à base triangulaire",
}
COUNT_WORDS = {"faces": "faces", "edges": "arêtes", "vertices": "sommets"}


def _de(word):
    """« de faces », « d'arêtes »."""
    return "d'" + word if word[0] in "aeéiou" else "de " + word


def _solid_spec(rng, kind):
    view = " view=left" if rng.random() < 0.5 else ""
    return "solid kind=%s%s s=%s" % (kind, view, _size(rng, 0.6, 0.95))


@register("math_geometry.solid_name")
def solid_name(rng, p):
    """« Quel est ce solide ? »: ``family=flat`` (cube, prisms, pyramids) or ``round``."""
    kinds = ["cylinder", "cone", "sphere"] if p["family"] == "round" else ["cube", "box", "prism3", "prism6",
                                                                           "pyramid4", "pyramid3"]
    kind = rng.choice(kinds)
    right = SOLID_NAMES[kind]
    pool = sorted(set(SOLID_NAMES.values()) - {right} - ({"un prisme"} if kind == "cube" else set()))
    rng.shuffle(pool)
    return {"prompt": "Quel est ce solide ?", "figure": _solid_spec(rng, kind), "options": _sorted_opts(right, pool[:2])}


@register("math_geometry.solid_count")
def solid_count(rng, p):
    """How many faces / edges / vertices: ``what`` (faces, edges, vertices or ``any``);
    ``named=1``: « Un cube a ___ arêtes. » (the solid named), else « Combien de … a ce
    solide ? »; ``figure=0``: no drawing."""
    kind = rng.choice(sorted(NAMED))
    what = p.get("what", "any")
    if what == "any":
        what = rng.choice(sorted(COUNT_WORDS))
    counts = dict(zip(("faces", "edges", "vertices"), figures.solid_counts(kind)))
    word = COUNT_WORDS[what]
    if p.get("named"):
        prompt = rng.choice(["%s a ___ %s." % (NAMED[kind], word),
                             "Combien %s a %s ?" % (_de(word), NAMED[kind][0].lower() + NAMED[kind][1:])])
    else:
        prompt = "Combien %s a ce solide ?" % _de(word)
    out = {"prompt": prompt, "answer": str(counts[what])}
    if p.get("figure", "1") == "1":
        out["figure"] = _solid_spec(rng, kind)
    return out


@register("math_geometry.curved")
def curved(rng, p):
    """« Lequel de ces solides a une surface courbe ? »"""
    right = rng.choice(["le cylindre", "le cône", "la boule"])
    flat = ["le cube", "la pyramide", "le prisme", "le prisme à base triangulaire", "la pyramide à base carrée"]
    while True:
        wrongs = rng.sample(flat, 2)
        if not (wrongs[0].split()[1] == wrongs[1].split()[1]):  # never two prisms or two pyramids
            break
    phrase = rng.choice(["Lequel de ces solides a une surface courbe ?", "Lequel de ces solides n'a pas que des faces planes ?",
                         "Lequel de ces solides a une partie arrondie ?"])
    return {"prompt": phrase, "options": _sorted_opts(right, wrongs)}


# ----------------------------------------------------------------------------- matching (task 137)
# Term ↔ short definition (8 words at most), from the deck's own terms, a few wordings per
# definition. A definition may also fit a more precise term (« 4 angles droits » fits the
# square too): a card is then still solved one way only, since every term must get a
# definition that fits it, and the hint says to start with the most precise one.
TERMS = {
    "polygons": {
        "un polygone": ["une ligne brisée fermée", "une figure fermée faite de segments"],
        "un triangle": ["un polygone à 3 côtés", "il a 3 côtés et 3 sommets"],
        "un quadrilatère": ["un polygone à 4 côtés", "il a 4 côtés et 4 sommets"],
        "un pentagone": ["un polygone à 5 côtés", "il a 5 côtés et 5 sommets"],
        "un hexagone": ["un polygone à 6 côtés", "il a 6 côtés et 6 sommets"],
        "un octogone": ["un polygone à 8 côtés", "il a 8 côtés et 8 sommets"],
        "un sommet": ["le point où deux côtés se rejoignent", "un coin du polygone"],
    },
    "triangles": {
        "équilatéral": ["3 côtés égaux", "ses 3 côtés ont la même longueur"],
        "isocèle": ["exactement 2 côtés égaux", "seulement 2 côtés de même longueur"],
        "scalène": ["aucun côté égal", "3 côtés de longueurs différentes"],
        "rectangle": ["un angle droit", "il a un coin carré"],
        "rectangle et isocèle": ["un angle droit et 2 côtés égaux", "un coin carré et 2 côtés égaux"],
    },
    "quads": {
        "carré": ["4 côtés égaux et 4 angles droits", "4 angles droits, tous ses côtés égaux"],
        "rectangle": ["4 angles droits", "ses 4 angles sont droits"],
        "losange": ["4 côtés égaux", "ses 4 côtés ont la même longueur"],
        "parallélogramme": ["2 paires de côtés parallèles", "ses côtés opposés sont parallèles"],
        "trapèze": ["une seule paire de côtés parallèles", "seulement 2 côtés parallèles"],
    },
    "circle": {
        "le centre": ["le point au milieu du cercle", "le point d'où partent tous les rayons"],
        "le rayon": ["du centre jusqu'au cercle", "un segment du centre au cercle"],
        "le diamètre": ["traverse le cercle en passant par le centre", "deux rayons bout à bout"],
        "la circonférence": ["la longueur du tour du cercle", "la mesure du contour du cercle"],
        "le disque": ["la surface à l'intérieur du cercle", "le cercle et tout son intérieur"],
        "un angle au centre": ["un angle dont le sommet est le centre", "son sommet est au centre du cercle"],
    },
    "angles": {
        "un angle droit": ["comme le coin d'une feuille", "il mesure 90 degrés"],
        "un angle aigu": ["plus petit qu'un angle droit", "plus fermé qu'un angle droit"],
        "un angle obtus": ["plus grand qu'un angle droit", "plus ouvert qu'un angle droit"],
        "des droites parallèles": ["elles ne se croisent jamais", "toujours à la même distance"],
        "des droites perpendiculaires": ["elles se croisent à angle droit", "elles forment 4 angles droits"],
    },
}
PROMPTS = ["Associe chaque mot à sa définition.", "Relie chaque mot à ce qu'il veut dire."]
HINTS = {
    "polygons": "Compte les côtés : tri- 3, quadri- 4, penta- 5, hexa- 6, octo- 8.",
    "triangles": "Regarde les côtés égaux et l'angle droit. Commence par la définition la plus précise.",
    "quads": "Commence par la définition la plus précise (le carré), puis élimine.",
    "circle": "Le rayon va du centre au cercle. Le diamètre, c'est 2 rayons bout à bout.",
    "angles": "Compare avec le coin d'une feuille : c'est un angle droit.",
}


@register("math_geometry.match_terms")
def match_terms(rng, p):
    """Matching card: four terms of a bank (``bank`` polygons / triangles / quads / circle
    / angles), each with its definition in one of its wordings."""
    bank = TERMS[p.get("bank", "polygons")]
    terms = rng.sample(sorted(bank), 4)
    return {"prompt": rng.choice(PROMPTS), "pairs": [(t, rng.choice(bank[t])) for t in terms],
            "hint": HINTS[p.get("bank", "polygons")]}
