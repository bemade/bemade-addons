# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Generators of the « Grammaire » cards (task 135): « Le verbe », « Le sujet », « Nom,
déterminant ou adjectif », « Accords dans le GN ». Also the small sentence builder the other
French grammar generators of this set share (``clause``): a subject (a noun group, a first
name or a pronoun), a verb that this subject can do, and a complement that suits the verb
(an object the verb takes, or a place written for that verb)."""
import re

from . import fr
from .core import pick, register

NAMES = [("Léa", "f"), ("Noah", "m"), ("Zoé", "f"), ("Emma", "f"), ("Samuel", "m"), ("Olivier", "m"),
         ("Jasmine", "f"), ("Julie", "f")]

# Verbs used without an object: the subjects that make sense, the places written for them.
# A place is (text, head noun); « {poss} » is the possessive of the subject (son lit, leur lit).
INTRANS = {
    "jouer": ("person pet", [("dans le parc", "parc"), ("dans le jardin", "jardin"), ("dans la cour", "cour"),
                             ("dans la neige", "neige"), ("sur la plage", "plage")]),
    "chanter": ("person bird", [("dans la cuisine", "cuisine"), ("dans le jardin", "jardin"),
                                ("dans la forêt", "forêt")]),
    "danser": ("person", [("dans le salon", "salon"), ("sur la scène", "scène"), ("dans la cuisine", "cuisine")]),
    "marcher": ("person pet big wild", [("dans la forêt", "forêt"), ("sur le trottoir", "trottoir", "person"),
                                  ("vers l'école", "école", "person"), ("dans le parc", "parc"),
                                  ("dans le champ", "champ", "animal")]),
    "sauter": ("person pet", [("dans la piscine", "piscine"), ("sur le trampoline", "trampoline"),
                              ("dans les flaques", "flaques")]),
    "patiner": ("person", [("sur le lac", "lac"), ("sur la patinoire", "patinoire")]),
    "nager": ("person", [("dans le lac", "lac"), ("dans la piscine", "piscine"), ("dans la rivière", "rivière")]),
    "dormir": ("person pet", [("dans {poss} lit", "lit"), ("sur le divan", "divan"), ("dans la tente", "tente")]),
    "courir": ("person pet big wild", [("dans le parc", "parc"), ("dans la cour", "cour", "person pet"),
                                 ("sur la plage", "plage", "person pet"), ("dans le champ", "champ"),
                                 ("dans la forêt", "forêt", "animal")]),
    "travailler": ("adult", [("dans le jardin", "jardin"), ("dans la cuisine", "cuisine"),
                             ("dans le garage", "garage")]),
    "plonger": ("person", [("dans le lac", "lac"), ("dans la piscine", "piscine")]),
    "crier": ("person", [("dans la cour", "cour"), ("dans le gymnase", "gymnase")]),
    "arriver": ("person", [("à l'école", "école"), ("à la maison", "maison"), ("au chalet", "chalet")]),
    "rêver": ("person pet", [("dans {poss} lit", "lit")]),
    "glisser": ("person", [("sur la glace", "glace"), ("dans la côte", "côte")]),
}
TIME_STARTS = [("Le soir", "soir"), ("Ce matin", "matin"), ("Samedi", "Samedi"), ("Après l'école", "école"),
               ("Dimanche", "Dimanche"), ("Cet après-midi", "après-midi"), ("Pendant la récréation", "récréation"),
               ("En hiver", "hiver")]
FUTURE_STARTS = [("Demain", "Demain"), ("Samedi prochain", "Samedi"), ("Ce soir", "soir"),
                 ("La semaine prochaine", "semaine"), ("Bientôt", "Bientôt")]
POSS_OK = {"family", "pet"}
POSS_WORDS = {"ami", "amie", "voisin", "voisine"}
SUBJ_DETS = ("def", "def", "poss1", "poss3", "dem", "indef")


def det_ok(noun, det):
    """A possessive only before what one « has » (family, friends, pets, things — not a
    profession, a building, a place or a wild animal)."""
    if not det.startswith("poss"):
        return True
    if noun.cats & {"person"}:
        return bool(noun.cats & POSS_OK) or noun.sing in POSS_WORDS
    return not noun.cats & {"wild", "big", "bird", "small", "building", "place", "plant", "event"} \
        or bool(noun.cats & {"pet"})


def fix_det(rng, noun, det):
    return det if det_ok(noun, det) else pick(rng, ["def", "def", "dem", "indef"])


def _poss(person, gender="m", number="s"):
    return fr.determiner("poss%d" % (person + 1), gender, number, "b")


def subject(rng, cats, number=None, name=True, pronoun=False, dets=SUBJ_DETS, adj=False, persons=range(6)):
    """A subject: ``text``, ``head`` (the noun or name), ``gender``, ``number``, ``person``,
    ``cats``, ``kind`` (gn / name / pronoun). ``cats``: the categories it may be (a set)."""
    if pronoun:
        person = pick(rng, list(persons))
        gender = pick(rng, "mf")
        text = fr.subject_pronoun(person, gender)
        return {"text": text, "head": text, "gender": gender, "number": "p" if person >= 3 else "s",
                "person": person, "cats": {"person", "kid", "animate"}, "kind": "pronoun"}
    if name and "person" in cats and (number in (None, "s")) and rng.random() < 0.35:
        n, g = pick(rng, NAMES)
        return {"text": n, "head": n, "gender": g, "number": "s", "person": 2,
                "cats": {"person", "kid", "animate"}, "kind": "name"}
    pool = [n for n in fr.nouns() if n.cats & cats and not n.cats & {"body"}]
    noun = pick(rng, pool)
    number = number or ("p" if rng.random() < 0.4 else "s")
    a = None
    if adj:
        adjs = [x for x in fr.adjectives() if not x.pre and _fits(x, noun)]
        a = pick(rng, adjs) if adjs else None
    det = fix_det(rng, noun, pick(rng, dets))
    if noun.cats & {"family"} and not det.startswith("poss"):
        det = pick(rng, ["poss1", "poss3"])
    gn = fr.GN(noun, number, det, a)
    return {"text": gn.text, "head": gn.noun_form, "gender": noun.gender, "number": number,
            "person": gn.person, "cats": fr.subject_cats(noun), "kind": "gn", "gn": gn}


def obj_group(rng, v, subj, number=None, adj_chance=0.3, dets=None):
    """An object the verb takes, as a GN agreed (the possessive follows the subject)."""
    want = OBJ_OVERRIDE.get(v.inf, v.obj) if "person" in subj.get("cats", {"person"}) \
        else ANIMAL_VERBS.get(v.inf, v.obj)
    pool = [n for n in fr.nouns() if n.cats & want and n.sing != subj.get("head") and not n.cats & {"body"}
            and (v.inf, n.sing) not in OBJ_NOT]
    noun = pick(rng, pool)
    number = number or ("p" if rng.random() < 0.35 else "s")
    if "person" not in subj.get("cats", {"person"}):
        dets = ["def", "indef"]
    det = fix_det(rng, noun, pick(rng, dets or ["def", "indef", "poss%d" % (subj["person"] + 1)]))
    a = None
    colors = [x for x in fr.adjectives() if "color" in x.cats and _fits(x, noun)]
    if rng.random() < adj_chance and colors:
        a = pick(rng, colors)
    return fr.GN(noun, number, det, a)


def conj(v, tense, subj):
    """The verb conjugated for the subject (compound tenses agreed with « être »)."""
    if tense in fr.COMPOUND:
        return fr.compound(v, tense, subj["person"], subj["gender"])
    return fr.conjugate(v, tense, subj["person"])


def with_subj(subj, form):
    return fr.with_subject(subj["text"], form)


ANIMAL_VERBS = {"manger": {"fruit", "vegetable", "sweet"}, "attraper": {"ball"}, "chercher": {"ball", "toy"},
                "trouver": {"ball", "toy"}, "regarder": {"bird", "vehicle"}}
# objects narrower than the shared lexicon's frames, for this set's sentences
OBJ_OVERRIDE = {"finir": {"dish", "sweet"}, "porter": {"clothing", "container"}, "construire": {"building"},
                "bâtir": {"building"}, "tenir": {"toy", "ball", "container", "school"}, "remplir": {"container"},
                "laver": {"clothing", "vehicle", "door"}, "nettoyer": {"room", "vehicle"},
                "rendre": {"toy", "school", "read", "ball"}, "jeter": {"ball"},
                "trouver": {"toy", "clothing", "school", "ball", "nature"}, "chercher": {"toy", "clothing", "school", "ball", "nature"},
                "oublier": {"toy", "clothing", "school"}, "ramasser": {"toy", "school", "ball"},
                "préférer": {"fruit", "sweet", "toy"}, "prendre": {"fruit", "sweet", "toy", "school", "ball", "vehicle"},
                "goûter": {"fruit", "sweet", "dish", "vegetable"}, "préparer": {"dish", "sweet"},
                "réparer": {"vehicle", "toy", "door"}, "apporter": {"toy", "sweet", "fruit", "school", "read"}}
SKIP_VERBS = ("écouter", "aider", "appeler", "faire", "lever", "jeter", "promener", "essuyer")


def transitive_verbs(subj):
    cats = subj["cats"]
    if "person" not in cats:
        return [v for v in fr.verbs() if v.inf in ANIMAL_VERBS and v.subj & cats]
    return [v for v in fr.verbs() if v.obj and v.subj & cats and v.inf not in SKIP_VERBS]


def intrans_verbs(subj):
    cats = subj["cats"]
    return [v for v, (who, _cps) in INTRANS.items() if set(who.split()) & cats]


def place(rng, inf, subj):
    who = INTRANS[inf][0]
    places = [pl for pl in INTRANS[inf][1] if set((pl[2] if len(pl) > 2 else who).split()) & subj["cats"]]
    text, head = pick(rng, places)[:2]
    if "{poss}" in text:
        text = text.replace("{poss}", _poss(subj["person"]))
    return text, head


def any_verb(inf):
    """A verb of the shared lexicon, or a regular -er verb this set adds (glisser, donner…)."""
    try:
        return fr.verb(inf)
    except StopIteration:
        row = {"inf": inf, "group": "er", "stem": "", "aux": "avoir", "subj": "person", "obj": "", "tags": ""}
        return fr.Verb(row, {})


def clause(rng, tense="present", subj=None, transitive=None, cats=("person", "animal")):
    """A simple clause: subject + verb + complement. Returns a dict with ``subj``, ``verb``
    (the form written), ``comp`` (the complement's text), ``comp_head`` (its head noun),
    ``text`` (no capital, no final mark), ``transitive``."""
    subj = subj or subject(rng, set(cats))
    if transitive is None:
        transitive = rng.random() < 0.6
    verbs = transitive_verbs(subj)
    if not intrans_verbs(subj):
        transitive = True
    if transitive and verbs:
        v = pick(rng, verbs)
        o = obj_group(rng, v, subj)
        comp, head = o.text, o.noun_form
    else:
        transitive = False
        inf = pick(rng, intrans_verbs(subj))
        v = any_verb(inf)
        comp, head = place(rng, inf, subj)
    form = conj(v, tense, subj)
    return {"subj": subj, "verb": form, "verb_obj": v, "comp": comp, "comp_head": head,
            "text": "%s %s" % (with_subj(subj, form), comp), "transitive": transitive}


def sentence(text, mark="."):
    return fr.capitalize(fr.clean(text)) + mark


def order(opts, sentence_text):
    """Options listed in the order they appear in the sentence (like the cards)."""
    def pos(label):
        m = re.search(r"(?<!\w)%s(?!\w)" % re.escape(label), sentence_text)
        return m.start() if m else len(sentence_text)
    return sorted(opts, key=lambda o: pos(o[0]))


def word_options(right, wrongs, text):
    seen, out = {right}, [(right, True)]
    for w in wrongs:
        if w and w not in seen:
            seen.add(w)
            out.append((w, False))
    return order(out, text)


# ----------------------------------------------------------------------------- Le verbe
@register("fr_grammaire.verb")
def verb_pick(rng, p):
    """« Le verbe : « Mon chien court dans le parc. » » — options: the subject's noun, the verb,
    the complement's noun. ``kind``: plain | cp (a time complement first) | futur (« Demain, »).
    ``subj=pronoun``: a personal pronoun as the subject."""
    kind = p.get("kind", "plain").replace(" ", "_")
    tense = "futur" if kind == "futur" else "present"
    subj = subject(rng, {"person"}, pronoun=True) if p.get("subj") == "pronoun" else \
        subject(rng, {"person", "animal"}, number=p.get("number"))
    c = clause(rng, tense, subj=subj)
    text = c["text"]
    first = c["subj"]["head"]
    if kind == "cp":
        cp, first = pick(rng, TIME_STARTS)
        text = "%s, %s" % (cp, text)
    elif kind == "futur":
        cp, first = pick(rng, FUTURE_STARTS)
        text = "%s, %s" % (cp, text)
    s = sentence(text)
    if first == subj["text"] and s.startswith(fr.capitalize(first)):
        first = fr.capitalize(first)
    return {"prompt": "Le verbe : « %s »" % s,
            "options": word_options(c["verb"], [first, c["comp_head"]], s)}


# ----------------------------------------------------------------------------- Le sujet
COORD_SECOND = [("leur chien", "nos chiens"), ("leur chat", "notre chat"), ("leurs amis", "nos amis"),
                ("leur cousin", "notre cousin"), ("leurs voisins", "nos voisins")]


@register("fr_grammaire.subject")
def subject_pick(rng, p):
    """« Le sujet : « Mes cousins arrivent demain. » » — options: the subject group, the verb
    (or its group) and the complement. ``kind``: gn | pronoun (Il, Elle…) | cp (a complement
    first, then the subject) | coord (two subjects joined by « et »)."""
    kind = p.get("kind", "gn").replace(" ", "_")
    if kind == "pronoun":
        subj = subject(rng, {"person"}, pronoun=True, persons=[2, 2, 5, 3])
    elif kind == "coord":
        first = subject(rng, {"person"}, number="p", name=False, dets=("def", "poss3"))
        second = pick(rng, COORD_SECOND)[0]
        subj = dict(first, text="%s et %s" % (first["text"], second), number="p", person=5)
    else:
        subj = subject(rng, {"person", "animal"}, adj=rng.random() < 0.3)
    for _t in range(50):
        c = clause(rng, subj=subj, transitive=False if kind == "coord" else None)
        if c["comp"].lower() != subj["text"].lower():
            break
    subj_text = subj["text"]
    if kind == "cp":
        cp, _h = pick(rng, TIME_STARTS)
        s = sentence("%s, %s" % (cp, c["text"]))
        opts = [(cp, False), (subj_text, True), (c["comp"], False)]
    else:
        s = sentence(c["text"])
        opts = [(fr.capitalize(subj_text), True), (c["verb"], False), (c["comp"], False)]
    return {"prompt": "Le sujet : « %s »" % s, "options": opts}


# ----------------------------------------------------------------------------- nom, dét., adj.
CLASSES = ["déterminant", "nom", "adjectif"]


# Which nouns each adjective may describe (noun categories), so a version never says
# « une gomme rapide »: written per adjective, not guessed.
_OBJ = {"toy", "ball", "school", "clothing", "vehicle", "container", "house"}
_ANIMATE = {"person", "pet"}
ADJ_NOUNS = {
    "petit": _OBJ | {"animal", "kid", "building", "plant", "fruit", "sweet", "vegetable"}, "grand": _OBJ | {"person", "animal", "building", "plant", "place"},
    "gros": _OBJ | {"animal", "fruit", "vegetable", "plant"}, "joli": _OBJ | {"plant", "building", "bird"},
    "beau": _OBJ | {"plant", "building", "animal", "outside"}, "nouveau": _OBJ | {"building", "read"},
    "vieux": _OBJ | {"person", "animal", "building", "plant", "read"}, "long": {"clothing", "read", "vehicle"},
    "rond": {"ball", "sweet"}, "rouge": _OBJ | {"plant", "fruit"}, "jaune": _OBJ | {"plant", "fruit"},
    "vert": _OBJ | {"plant", "fruit"}, "bleu": _OBJ, "noir": _OBJ | {"pet", "big", "bird"}, "blanc": _OBJ | {"pet", "big", "bird"},
    "gris": _OBJ | {"pet", "big", "wild", "small"}, "brun": _OBJ | {"pet", "big", "wild"}, "mauve": _OBJ | {"plant"},
    "neuf": {"toy", "ball", "school", "clothing", "vehicle", "container"}, "propre": {"clothing", "house", "room", "vehicle", "container"},
    "sale": {"clothing", "house", "room", "vehicle", "container", "pet"}, "mouillé": {"clothing", "pet", "ball", "school"},
    "sec": {"clothing", "plant"}, "lourd": {"container", "toy", "clothing"},
    "léger": {"container", "toy", "clothing", "ball"}, "doux": {"clothing", "pet"}, "chaud": {"dish", "clothing"},
    "froid": {"dish"}, "mûr": {"fruit"}, "cuit": {"vegetable", "dish"}, "cru": {"vegetable"}, "frais": {"fruit", "vegetable", "sweet"},
    "délicieux": {"food"}, "bon": {"food"}, "content": _ANIMATE, "heureux": _ANIMATE, "joyeux": {"person"},
    "fatigué": _ANIMATE | {"big"}, "malade": _ANIMATE | {"big"}, "triste": _ANIMATE, "surpris": {"person"},
    "inquiet": {"person"}, "fier": {"person"}, "gentil": _ANIMATE, "sage": {"kid", "pet"}, "prudent": {"person"},
    "sérieux": {"person"}, "curieux": _ANIMATE | {"wild"}, "mignon": {"kid", "pet"}, "drôle": _ANIMATE | {"read", "toy"},
    "rapide": {"person", "animal", "vehicle"}, "lent": {"person", "animal", "vehicle"}, "calme": _ANIMATE | {"big", "outside"},
    "prêt": {"person"}, "amical": {"person", "pet"}, "génial": {"toy", "read", "event"}, "spécial": {"toy", "read", "event"},
    "ancien": {"building", "read", "house"}, "plein": {"container"}, "vide": {"container", "room"},
}
ADJ_NOT = {"cahier": {"vieux"}, "sandwich": {"cuit", "cru"}, "biscuit": {"cru"}}
OBJ_NOT = {("ouvrir", "verre"), ("ouvrir", "sac")} | {(v, n) for v in ("bâtir", "construire", "dessiner", "voir")
                                                for n in ("hôpital", "bibliothèque", "école")}


def _fits(adj, noun):
    """An adjective that can describe this noun (``ADJ_NOUNS``; adjectives other forks add to
    the lexicon are left out until they are listed here)."""
    cats = ADJ_NOUNS.get(adj.ms)
    if not cats or adj.ms in ADJ_NOT.get(noun.sing, ()):
        return False
    return bool(noun.cats & cats)


def _plain_nouns(animate=None):
    pool = [n for n in fr.nouns() if not n.cats & {"body", "abstract", "event", "weather"}]
    if animate is not None:
        pool = [n for n in pool if bool(n.cats & fr.ANIMATE) == animate]
    return pool


@register("fr_grammaire.word_class")
def word_class(rng, p):
    """« Dans « une grande maison », « maison » est… » déterminant | nom | adjectif.
    ``target``: det | noun | adj — the word asked about."""
    target = p.get("target", "noun")
    for _try in range(200):
        noun = pick(rng, _plain_nouns())
        adjs = [x for x in fr.adjectives() if _fits(x, noun)]
        if not adjs:
            continue
        a = pick(rng, adjs)
        number = "p" if rng.random() < 0.4 else "s"
        det = fix_det(rng, noun, pick(rng, ["def", "indef", "dem", "poss1", "poss3", "poss6"]))
        if a.pre and det == "indef" and number == "p":
            continue  # « de grandes maisons »: kept out, « de » would confuse here
        if a.pre and number == "s" and noun.gender == "m" and noun.elide and a.mv != a.ms:
            continue  # bel, vieil, nouvel: correct, but not what this card is about
        gn = fr.GN(noun, number, det, a)
        break
    word = {"det": gn.det, "noun": gn.noun_form, "adj": gn.adj_form}[target]
    answer = {"det": "déterminant", "noun": "nom", "adj": "adjectif"}[target]
    return {"prompt": "Dans « %s », « %s » est…" % (gn.text, word),
            "options": [(c, c == answer) for c in CLASSES]}


# ----------------------------------------------------------------------------- accords dans le GN
def _gender_word(g):
    return "féminin" if g == "f" else "masculin"


def _number_word(n):
    return "pluriel" if n == "p" else "singulier"


def _adj_hint(noun_word, gender, number, adj, right):
    if adj.fs == adj.ms and gender == "f" and number == "s":
        return "« %s » finit déjà par « e » : au féminin, il ne change pas." % adj.ms
    return "Le nom « %s » est %s et %s, alors « %s »." % (noun_word, _gender_word(gender), _number_word(number), right)


def _tempting(adj, noun, number, wrong):
    """The wrong form shown: the other gender (``wrong=gender``) or the other number."""
    right = adj.form(noun.gender, number)
    if wrong == "gender":
        other = adj.form("m" if noun.gender == "f" else "f", number)
    else:
        other = adj.form(noun.gender, "s" if number == "p" else "p")
    return other if other != right else None


@register("fr_grammaire.gn_agree")
def gn_agree(rng, p):
    """« Accords dans le GN »: write the adjective or the determiner agreed with the noun.
    ``kind``: adj_pre (une ___ amie) | adj_post (des fleurs ___, 2 forms) | adj_post3 (3 forms) |
    adj_e (an adjective ending in e: no change in the feminine) | det_gender (un / une) |
    det_number (mon / mes, cette / ces). ``number`` / ``gender``: fix the noun's."""
    kind = p.get("kind", "adj_post").replace(" ", "_")
    if kind == "det_gender":
        noun = pick(rng, [n for n in _plain_nouns() if not n.elide and (not p.get("gender") or n.gender == p["gender"])])
        det = pick(rng, ["indef", "def", "dem"])
        m, f = fr.DETERMINERS[det][0], fr.DETERMINERS[det][1]
        right = f if noun.gender == "f" else m
        hint = "Le nom « %s » est %s." % (noun.sing, _gender_word(noun.gender))
        return {"prompt": "___ %s" % noun.sing, "options": [(m, m == right), (f, f == right)], "hint": hint}
    if kind == "det_number":
        number = p.get("number") or "p"
        det = pick(rng, ["poss1", "poss2", "poss3", "dem"])
        noun = pick(rng, [n for n in _plain_nouns() if not n.elide and n.plur != n.sing and det_ok(n, det)])
        sing = fr.DETERMINERS[det][1 if noun.gender == "f" else 0]
        plur = fr.DETERMINERS[det][2]
        right = plur if number == "p" else sing
        hint = "Le nom « %s » est %s." % (noun.form(number), _number_word(number))
        return {"prompt": "___ %s" % noun.form(number), "options": [(sing, sing == right), (plur, plur == right)],
                "hint": hint}
    for _try in range(500):
        noun = pick(rng, _plain_nouns())
        number = p.get("number") or ("p" if rng.random() < 0.5 else "s")
        if p.get("gender") and noun.gender != p["gender"]:
            continue
        adjs = [a for a in fr.adjectives() if _fits(a, noun)]
        if kind == "adj_pre":
            adjs = [a for a in adjs if a.pre and not (noun.gender == "m" and noun.elide and a.mv != a.ms)]
        else:
            adjs = [a for a in adjs if not a.pre]
        if kind == "adj_e":
            number = "s"
            if noun.gender != "f":
                continue
            adjs = [a for a in adjs if a.fs == a.ms]
        elif kind == "adj_post3":
            adjs = [a for a in adjs if len(a.forms()) >= 3]
        if not adjs:
            continue
        adj = pick(rng, adjs)
        right = adj.form(noun.gender, number)
        others = [f for f in adj.forms() if f != right]
        if kind == "adj_pre":
            det = pick(rng, ["indef", "def", "dem"]) if number == "s" else fix_det(rng, noun, pick(rng, ["def", "dem", "poss1"]))
            d = fr.determiner(det, noun.gender, number, right)
            if d.endswith("'") or d == "cet" or not others:
                continue  # the determiner would give the hidden word away
            prompt = "%s ___ %s" % (d, noun.form(number))
            forms = [right, _tempting(adj, noun, number, p.get("wrong"))]
            if None in forms:
                continue
        else:
            det = fix_det(rng, noun, pick(rng, ["def", "indef", "poss1", "poss3"]))
            prompt = "%s ___" % fr.GN(noun, number, det).text
            if kind == "adj_post3":
                if len(others) < 2:
                    continue
                forms = [right] + others[:2] if rng.random() < 0.5 else [right] + others[-2:]
            elif kind == "adj_e":
                forms = [right, adj.form(noun.gender, "p")]
            else:
                forms = [right, _tempting(adj, noun, number, p.get("wrong"))]
            if None in forms or len(set(forms)) < len(forms):
                continue
        opts = [(f, f == right) for f in adj.forms() if f in forms]
        hint = _adj_hint(noun.form(number), noun.gender, number, adj, right)
        return {"prompt": prompt, "options": opts, "hint": hint}
    raise ValueError("no noun / adjective pair for %r" % p)


# ----------------------------------------------------------------------------- tap the words (task 143)
# The same sentences, shown as word tiles: the learner taps the group or the class asked.
# Each sentence is built from its parts, so the words to tap are known, never guessed from
# the text (``core.segments_answer``: ``[(text, tap)]``).
TAP_VERB = "Touche le verbe conjugué."
TAP_SUBJECT = "Touche tous les mots du sujet."
TAP_CLASS = {"noun": "Touche tous les noms.", "det": "Touche tous les déterminants.",
             "adj": "Touche tous les adjectifs."}
# verbs followed by an infinitive (« Léa aime patiner »): only the first one is conjugated
TWO_VERBS = ("aimer", "vouloir", "pouvoir", "devoir", "préférer")


def _kinds(p, default):
    """``kind=plain,cp``: one of the kinds listed, drawn for each version."""
    return [k for k in p.get("kind", default).replace(" ", ",").split(",") if k]


def _opening(rng, future=False):
    return pick(rng, FUTURE_STARTS if future else TIME_STARTS)[0]


def _lead(subj_text, first):
    """The subject as written: a capital when it opens the sentence (« je » → « Je »)."""
    return fr.capitalize(subj_text) if first else subj_text


@register("fr_grammaire.verb_words")
def verb_words(rng, p):
    """« Touche le verbe conjugué. » over « Mon chien court dans le parc. ». ``kind`` (one
    drawn per version, comma-separated): plain | cp (a time complement first) | futur
    (« Demain, ») | pronoun (je, tu, nous…) | two (« Léa aime patiner »: a conjugated verb
    and an infinitive; only the conjugated one is right)."""
    kind = pick(rng, _kinds(p, "plain"))
    if kind == "two":
        subj = subject(rng, {"person"}, pronoun=rng.random() < 0.4)
        inf = pick(rng, [i for i in intrans_verbs(subj) if "{poss}" not in INTRANS[i][1][0][0]])
        first = fr.conjugate(fr.verb(pick(rng, TWO_VERBS)), "present", subj["person"])
        rest = inf
        if rng.random() < 0.5:
            rest = "%s %s" % (inf, place(rng, inf, subj)[0])
        segments = _subject_verb(subj, first, True) + [(rest + ".", False)]
        return {"prompt": TAP_VERB, "words": segments,
                "hint": "Le verbe conjugué change avec le sujet (je veux, nous voulons). "
                        "« %s » est à l'infinitif : il ne change pas." % inf}
    future = kind == "futur"
    subj = subject(rng, {"person"}, pronoun=True) if kind == "pronoun" else subject(rng, {"person", "animal"})
    c = clause(rng, "futur" if future else "present", subj=subj)
    opening = _opening(rng, future) if kind in ("cp", "futur") else None
    segments = [(opening + ",", False)] if opening else []
    segments += _subject_verb(subj, c["verb"], True, first=not opening) + [(c["comp"] + ".", False)]
    return {"prompt": TAP_VERB, "words": segments}


def _subject_verb(subj, form, tap_verb, first=True):
    """The subject and the verb as segments (« je » + « aime » → « J' » + « aime »)."""
    text = _lead(subj["text"], first)
    if subj["text"].lower() == "je" and fr.starts_with_vowel(form):
        text = text[:-1] + "'"
    return [(text, not tap_verb), (form, tap_verb)]


def _long_subject(rng):
    """A subject with a complement of the noun: « Le petit chien de Léa », « Les amis de
    Noah » (the head noun is something one « has »: family, friends, pets)."""
    pool = [n for n in fr.nouns() if (n.cats & {"family", "pet"} or n.sing in POSS_WORDS) and not n.cats & {"body"}]
    noun = pick(rng, pool)
    number = "p" if rng.random() < 0.35 else "s"
    adjs = [x for x in fr.adjectives() if _fits(x, noun) and not (x.pre and noun.elide and noun.gender == "m")]
    a = pick(rng, adjs) if adjs and rng.random() < 0.5 else None
    gn = fr.GN(noun, number, "def", a)
    owner = pick(rng, [n for n, _g in NAMES])
    return {"text": "%s %s" % (gn.text, fr.contract("de", owner)), "head": gn.noun_form, "gender": noun.gender, "number": number,
            "person": gn.person, "cats": fr.subject_cats(noun), "kind": "gn", "gn": gn}


@register("fr_grammaire.subject_words")
def subject_words(rng, p):
    """« Touche tous les mots du sujet. » ``kind`` (one drawn per version): gn | pronoun |
    cp (a complement first, then the subject) | coord (two subjects joined by « et ») | long
    (« Le petit chien de Léa »)."""
    kind = pick(rng, _kinds(p, "gn"))
    if kind == "pronoun":
        subj = subject(rng, {"person"}, pronoun=True, persons=[2, 2, 5, 3, 4])
    elif kind == "coord":
        first = subject(rng, {"person"}, number="p", name=False, dets=("def", "poss3"))
        subj = dict(first, text="%s et %s" % (first["text"], pick(rng, COORD_SECOND)[0]), number="p", person=5)
    elif kind == "long":
        subj = _long_subject(rng)
    else:
        subj = subject(rng, {"person", "animal"}, adj=rng.random() < 0.3)
    for _t in range(50):
        c = clause(rng, subj=subj, transitive=False if kind == "coord" else None)
        if c["comp"].lower() != subj["text"].lower():
            break
    opening = _opening(rng) if kind == "cp" else None
    segments = [(opening + ",", False)] if opening else []
    segments += _subject_verb(subj, c["verb"], False, first=not opening) + [(c["comp"] + ".", False)]
    out = {"prompt": TAP_SUBJECT, "words": segments}
    if kind in ("long", "coord"):
        out["hint"] = "Encadre : « C'est… qui %s ? » Le sujet, c'est tout le groupe." % c["verb"]
    return out



def _gn_segments(gn):
    """A GN as tagged segments: determiner, adjective, noun in their written order."""
    out = [(gn.det, "det")] if gn.det else []
    if gn.adj_form and gn.adj and gn.adj.pre:
        out += [(gn.adj_form, "adj"), (gn.noun_form, "noun")]
    elif gn.adj_form:
        out += [(gn.noun_form, "noun"), (gn.adj_form, "adj")]
    else:
        out.append((gn.noun_form, "noun"))
    return out


def _place_segments(text):
    """« dans le parc » → preposition, determiner, noun; « vers l'école » too; ``None`` for a
    contracted article (« au chalet »: « au » is a preposition and a determiner at once)."""
    words = text.split()
    if any(w in ("au", "aux", "du", "des") for w in words):
        return None
    last = words[-1]
    if "'" in last:
        det, noun = last.split("'", 1)
        return [(w, "") for w in words[:-1]] + [(det + "'", "det"), (noun, "noun")]
    if len(words) < 3:
        return None
    return [(w, "") for w in words[:-2]] + [(words[-2], "det"), (last, "noun")]


# time complements opening a class card, tagged (« Samedi » alone is left out: a noun
# without its determiner reads like a name here)
TIME_TAGGED = [[("Le", "det"), ("soir", "noun")], [("Ce", "det"), ("matin", "noun")],
               [("Après", ""), ("l'", "det"), ("école", "noun")], [("Cet", "det"), ("après-midi", "noun")],
               [("Pendant", ""), ("la", "det"), ("récréation", "noun")], [("Chaque", "det"), ("matin", "noun")]]


@register("fr_grammaire.class_words")
def class_words(rng, p):
    """« Touche tous les noms / déterminants / adjectifs. » over a sentence of 2 or 3 words
    of that class (``target``: noun | det | adj). Every noun group is built from its
    determiner, noun and adjective, so each word's class is known. No first name, no
    pronoun, no contracted article (« au »): every word of the class is in a plain noun
    group."""
    target = p.get("target", "noun")
    for _try in range(300):
        want_adj = target == "adj"
        subj = subject(rng, {"person", "animal"}, name=False, adj=want_adj or rng.random() < 0.3)
        gn = subj["gn"]
        if want_adj and not gn.adj_form:
            continue
        if gn.det == "de":
            continue
        transitive = want_adj or rng.random() < 0.6
        verbs = transitive_verbs(subj)
        if transitive and verbs:
            v = pick(rng, verbs)
            obj = obj_group(rng, v, subj, adj_chance=1.0 if want_adj else 0.3)
            if want_adj and not obj.adj_form:
                continue
            if obj.det == "de":
                continue
            form = conj(v, "present", subj)
            rest = _gn_segments(obj)
        else:
            if not intrans_verbs(subj):
                continue
            inf = pick(rng, intrans_verbs(subj))
            form = conj(any_verb(inf), "present", subj)
            rest = _place_segments(place(rng, inf, subj)[0])
            if rest is None:
                continue
        tagged = []
        if rng.random() < 0.35:
            tagged += pick(rng, TIME_TAGGED)
            tagged[-1] = (tagged[-1][0] + ",", tagged[-1][1])
        tagged += _gn_segments(gn) + [(form, "")] + rest
        if not tagged[0][0][:1].isupper():
            tagged[0] = (fr.capitalize(tagged[0][0]), tagged[0][1])
        tagged[-1] = (tagged[-1][0] + ".", tagged[-1][1])
        count = sum(1 for _t, tag in tagged if tag == target)
        if not 2 <= count <= 3:
            continue
        return {"prompt": TAP_CLASS[target], "words": [(t, tag == target) for t, tag in tagged]}
    raise ValueError("no sentence with 2 or 3 words of class %s" % target)
