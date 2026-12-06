# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Generators of the « Classes de mots » cards (task 135): determiners, pronouns, adverbs
(and the « -ment » rule), prepositions, conjunctions. Each generator keeps its card's rule,
question and options; the sentences come from the shared builder (``fr_grammaire``) or
from written frames below, agreed with the French engine."""
import csv
import functools
import os

from . import fr
from .core import pick, register
from .fr_grammaire import (INTRANS, NAMES, OBJ_NOT, any_verb, clause, conj, det_ok, intrans_verbs, obj_group,
                           order, place, sentence, subject, transitive_verbs, with_subj, word_options, _fits)

NUMERALS = ["deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf", "dix", "onze", "douze", "vingt"]
DEMS = ["ce", "cet", "cette", "ces"]
POSS = ["mon", "ma", "mes", "ton", "ta", "tes", "son", "sa", "ses", "notre", "nos", "votre", "vos", "leur", "leurs"]
KIND_NAMES = ["démonstratif", "possessif", "numéral"]
PEOPLE = [("Mon frère", "m"), ("Ma sœur", "f"), ("Papa", "m"), ("Maman", "f"), ("Notre voisine", "f"),
          ("L'enseignante", "f"), ("Mon cousin", "m")]


def _gender_word(g):
    return "féminin" if g == "f" else "masculin"


def _number_word(n):
    return "pluriel" if n == "p" else "singulier"


def _concrete(pred=None):
    out = [n for n in fr.nouns() if not n.cats & {"body", "abstract", "event", "weather"}]
    return [n for n in out if pred(n)] if pred else out


def _person3(rng, gender=None):
    """A name or a « Mon frère » subject (third person singular), with its gender."""
    if rng.random() < 0.6:
        pool = [x for x in NAMES if not gender or x[1] == gender]
    else:
        pool = [x for x in PEOPLE if not gender or x[1] == gender]
    return pick(rng, pool)


def _fixed(labels, right):
    return [(lb, lb == right) for lb in labels]


# ----------------------------------------------------------------------------- determiners
FEM_VOWEL = [
    ("école", ["aimer", "visiter"]), ("écharpe", ["chercher", "oublier", "perdre", "trouver", "laver"]),
    ("amie", ["aider", "inviter", "appeler", "attendre"]), ("orange", ["manger", "éplucher", "partager"]),
    ("histoire", ["raconter", "lire", "écrire"]), ("horloge", ["réparer", "regarder"]),
    ("idée", ["aimer", "expliquer", "partager"]), ("équipe", ["encourager", "aider"]),
    ("assiette", ["laver", "remplir", "essuyer"]), ("image", ["regarder", "dessiner", "colorier", "montrer"]),
    ("armoire", ["ouvrir", "ranger", "vider"]), ("auto", ["laver", "réparer"]), ("île", ["visiter", "dessiner"]),
    ("étoile", ["regarder", "dessiner"]), ("aventure", ["raconter", "écrire"]),
]


def _verb(inf):
    v = any_verb(inf)
    return v


@register("fr_classes.det_fill")
def det_fill(rng, p):
    """Fill in the determiner. ``kind``: cet (ce | cet | cette before a masculine noun with a
    vowel) | poss_vowel (mon / ton / son before a feminine noun with a vowel) | leur (leur |
    leurs) | contract (au | aux) | quel (Quel | Quels | Quelle | Quelles) | tout (Tout,
    Tous, Toutes…)."""
    kind = p.get("kind", "cet").replace(" ", "_")
    if kind == "cet":
        n = pick(rng, [x for x in _concrete() if x.gender == "m" and x.elide])
        r = rng.random()
        adjs = [a for a in fr.adjectives() if _fits(a, n)]
        if r < 0.6 and adjs:
            a = pick(rng, adjs)
            text = sentence("___ %s est %s%s" % (n.sing, pick(rng, ["", "très ", "vraiment "]), a.ms))
        elif r < 0.8:
            text = sentence("Regarde ___ %s" % n.sing, " !")
        else:
            s = subject(rng, {"person"}, pronoun=True, persons=[0, 1, 3, 4])
            text = sentence("%s ___ %s" % (fr.with_subject(s["text"], fr.conjugate(_verb("aimer"), "present", s["person"])), n.sing))
        labels = ["Ce", "Cet", "Cette"] if text.startswith("___") else ["ce", "cet", "cette"]
        return {"prompt": text, "options": _fixed(labels, labels[1])}
    if kind == "poss_vowel":
        noun, verbs = pick(rng, FEM_VOWEL)
        person = pick(rng, [0, 1, 2])
        if person == 2:
            name, g = _person3(rng)
            s = {"text": name, "person": 2, "gender": g}
        else:
            s = {"text": fr.subject_pronoun(person), "person": person, "gender": "m"}
        v = _verb(pick(rng, verbs))
        tense = pick(rng, ["present", "present", "passe_compose"])
        form = conj(v, tense, s)
        right = ["mon", "ton", "son"][person]
        wrong = ["ma", "ta", "sa"][person]
        hint = "Devant une voyelle, on dit « %s », même si le nom est féminin." % right
        return {"prompt": sentence("%s ___ %s" % (fr.with_subject(s["text"], form), noun)),
                "options": [(wrong, False), (right, True)], "hint": hint}
    if kind == "leur":
        if rng.random() < 0.4:
            g = pick(rng, "mf")
            s = {"text": fr.subject_pronoun(5, g), "person": 5, "gender": g, "number": "p",
                 "cats": {"person", "kid", "animate"}, "head": ""}
        else:
            s = subject(rng, {"person"}, number="p", name=False, dets=("def", "poss1", "dem"))
        number = pick(rng, "sp")
        for _t in range(100):
            v = pick(rng, transitive_verbs(s))
            o = obj_group(rng, v, s, number=number, adj_chance=0.2, dets=["poss6"])
            if o.det.startswith("leur"):
                break
        tense = pick(rng, ["present", "passe_compose"])
        form = conj(v, tense, s)
        right = "leurs" if number == "p" else "leur"
        rest = o.text.split(" ", 1)[1]
        hint = "« %s » est au %s : « %s »." % (o.noun_form, _number_word(number), right)
        return {"prompt": sentence("%s ___ %s" % (with_subj(s, form), rest)),
                "options": _fixed(["leur", "leurs"], right), "hint": hint}
    if kind == "contract":
        return _contract(rng)
    if kind == "quel":
        return _quel(rng)
    if kind == "tout":
        return _tout(rng)
    raise ValueError(kind)


GAMES_M = ["hockey", "soccer", "ballon", "baseball", "basketball", "tennis", "golf", "volleyball"]
GAMES_P = ["cartes", "billes", "échecs", "dés", "dames", "quilles", "devinettes"]
PLACES_M = ["parc", "chalet", "lac", "cinéma", "dépanneur", "marché", "musée", "zoo", "camp de jour"]
TO_PEOPLE = [("parler", ""), ("dire", " bonjour"), ("donner", " un dessin"), ("montrer", " son jardin")]


def _contract(rng):
    s = subject(rng, {"person"}, pronoun=rng.random() < 0.5)
    r = rng.random()
    when = pick(rng, ["", "", " ce soir", " samedi", " après l'école", " demain"])
    if r < 0.4:
        plural = rng.random() < 0.5
        game = pick(rng, GAMES_P if plural else GAMES_M)
        tense = "futur" if when.strip() in ("demain", "samedi") else "present"
        right = "aux" if plural else "au"
        text = "%s ___ %s%s" % (with_subj(s, conj(fr.verb("jouer"), tense, s)), game, when)
        hint = "à + les = aux" if plural else "à + le = au"
    elif r < 0.7:
        right = "au"
        tense = "futur" if when.strip() in ("demain", "samedi") else "present"
        text = "%s ___ %s%s" % (with_subj(s, conj(fr.verb("aller"), tense, s)), pick(rng, PLACES_M), when)
        hint = "à + le = au"
    else:
        inf, rest = pick(rng, TO_PEOPLE)
        n = pick(rng, [x for x in fr.nouns_in("person") if x.gender == "m" and not x.elide
                       and not x.cats & {"family"}])
        plural = rng.random() < 0.5
        right = "aux" if plural else "au"
        if rest == " son jardin":
            rest = " %s jardin" % fr.determiner("poss%d" % (s["person"] + 1), "m", "s", "j")
        text = "%s%s ___ %s" % (with_subj(s, conj(any_verb(inf), "present", s)), rest, n.form("p" if plural else "s"))
        hint = "à + les = aux" if plural else "à + le = au"
    return {"prompt": sentence(text), "options": _fixed(["au", "aux"], right), "hint": hint}


QUEL_VERBS = [("préférer", ("fruit", "sweet", "clothing", "toy")), ("choisir", ("clothing", "toy", "sweet", "read")),
              ("vouloir", ("fruit", "sweet", "toy", "clothing")), ("regarder", ("animal", "vehicle", "read")),
              ("chercher", ("clothing", "toy", "school")), ("lire", ("read",)), ("acheter", ("fruit", "clothing", "toy")),
              ("aimer", ("animal", "fruit", "sweet", "read"))]
QUEL = ["Quel", "Quels", "Quelle", "Quelles"]


def _quel(rng):
    inf, cats = pick(rng, QUEL_VERBS)
    n = pick(rng, [x for x in fr.nouns_in(*cats) if not x.cats & {"body"}])
    number = pick(rng, "sp")
    who = pick(rng, [(1, "tu"), (1, "tu"), (4, "vous")])
    form = fr.conjugate(any_verb(inf), "present", who[0])
    right = QUEL[(2 if n.gender == "f" else 0) + (1 if number == "p" else 0)]
    hint = "« %s » est %s et %s : « %s »." % (n.form(number), _gender_word(n.gender), _number_word(number), right)
    return {"prompt": "___ %s %s-%s ?" % (n.form(number), form, who[1]), "options": _fixed(QUEL, right), "hint": hint}


TOUT = ["Tout", "Toute", "Tous", "Toutes"]


def _tout(rng):
    r = rng.random()
    if r < 0.45:
        n = pick(rng, [x for x in fr.nouns_in("kid", "pet") if not x.elide and not x.cats & {"family"}])
        number = "p"
        pred = pick(rng, ["sont dehors", "sont prêt{e}s", "dorment déjà", "jouent dans la cour", "sont sage{e}s"])
        if "sage" in pred:
            pred = "sont sages"
    else:
        n = pick(rng, [x for x in _concrete(lambda x: x.cats & {"food", "clothing", "toy", "school", "room"})
                       if not x.elide and x.sing != x.plur])
        number = pick(rng, "sp")
        if n.cats & {"food"}:
            pp = "mangé"
        elif n.cats & {"room"}:
            pp = "nettoyé"
        else:
            pp = "rangé"
        pred = ("sont %s{e}s" if number == "p" else "est %s{e}") % pp
    pred = pred.replace("{e}", "e" if n.gender == "f" else "")
    det = "les" if number == "p" else fr.determiner("def", n.gender, "s", n.sing)
    right = TOUT[(1 if n.gender == "f" else 0) + (2 if number == "p" else 0)]
    wrong = [t for t in TOUT if t != right]
    drop = pick(rng, wrong)
    hint = "« %s » est %s et %s : « %s »." % (n.form(number), _gender_word(n.gender), _number_word(number), right)
    return {"prompt": sentence("___ %s %s %s" % (det, n.form(number), pred)),
            "options": [(t, t == right) for t in TOUT if t != drop], "hint": hint}


def _det_of(rng, kind):
    """A noun group whose determiner is of ``kind`` (dem / poss / num); returns (text, det)."""
    for _try in range(100):
        n = pick(rng, _concrete())
        if kind == "num":
            d = pick(rng, NUMERALS)
            return "%s %s" % (d, n.plur), d
        number = pick(rng, "sp")
        k = "dem" if kind == "dem" else pick(rng, ["poss1", "poss2", "poss3", "poss4", "poss5", "poss6"])
        if not det_ok(n, k):
            continue
        gn = fr.GN(n, number, k)
        return gn.text, gn.det
    raise ValueError(kind)


@register("fr_classes.det_kind")
def det_kind(rng, p):
    """« Dans « ces livres », « ces » est un déterminant… » démonstratif | possessif | numéral."""
    target = p.get("target", "dem")
    text, det = _det_of(rng, target)
    answer = {"dem": "démonstratif", "poss": "possessif", "num": "numéral"}[target]
    return {"prompt": "Dans « %s », « %s » est un déterminant…" % (text, det), "options": _fixed(KIND_NAMES, answer)}


@register("fr_classes.det_pick")
def det_pick(rng, p):
    """« Quel déterminant est possessif ? » — one determiner of each kind."""
    target = p.get("target", "poss")
    pools = {"dem": DEMS, "poss": POSS, "num": NUMERALS}
    words = {k: pick(rng, v) for k, v in pools.items()}
    answer = {"dem": "démonstratif", "poss": "possessif", "num": "numéral"}[target]
    opts = [(words[k], k == target) for k in ("dem", "poss", "num")]
    return {"prompt": "Quel déterminant est %s ?" % answer, "options": opts}


@register("fr_classes.det_plural")
def det_plural(rng, p):
    """« Au pluriel, « ce camion » devient… » — the determiner and the noun both change."""
    n = pick(rng, [x for x in _concrete() if x.sing != x.plur])
    kind = pick(rng, ["dem", "dem", "poss1", "poss3"])
    if not det_ok(n, kind):
        kind = "dem"
    sing = fr.GN(n, "s", kind)
    plur = fr.GN(n, "p", kind)
    wrong1 = "%s %s" % (sing.det, n.plur) if not sing.det.endswith("'") else "l'%s" % n.plur
    if n.plur not in (n.sing + "s", n.sing + "x"):
        wrong2 = "%s %ss" % (plur.det, n.sing)  # the regular plural that does not apply
    else:
        bogus = {"ce": "cets", "cet": "cets", "cette": "cettes", "mon": "mons", "ma": "mas", "son": "sons", "sa": "sas"}
        wrong2 = "%s %s" % (bogus.get(sing.det, sing.det + "s"), n.plur)
        if wrong2 == plur.text:
            wrong2 = "%ss %s" % (sing.det, n.plur)
    return {"prompt": "Au pluriel, « %s » devient…" % sing.text,
            "options": [(plur.text, True), (wrong1, False), (wrong2, False)]}


# ----------------------------------------------------------------------------- pronouns
GIVE = [("donner", ("toy", "school", "fruit", "sweet")), ("prêter", ("toy", "school", "clothing")),
        ("montrer", ("toy", "read", "school")), ("lancer", ("ball",)), ("raconter", ("histoire",)),
        ("rendre", ("toy", "school", "read"))]
STRESSED = ["moi", "toi", "lui", "elle", "nous", "vous", "eux", "elles"]
WITH = {"jouer": ["avec"], "danser": ["avec"], "marcher": ["avec", "derrière", "devant", "vers"],
        "courir": ["avec", "derrière", "vers"], "chanter": ["pour", "avec"], "travailler": ["avec", "pour"],
        "patiner": ["avec", "derrière"], "nager": ["avec", "vers"]}
POSS_PRON = {
    # person: (m s, f s, m p, f p)
    0: ("le mien", "la mienne", "les miens", "les miennes"), 1: ("le tien", "la tienne", "les tiens", "les tiennes"),
    2: ("le sien", "la sienne", "les siens", "les siennes"), 3: ("le nôtre", "la nôtre", "les nôtres", "les nôtres"),
    4: ("le vôtre", "la vôtre", "les vôtres", "les vôtres"), 5: ("le leur", "la leur", "les leurs", "les leurs"),
}


def _subj_for_pron(rng):
    if rng.random() < 0.5:
        name, g = pick(rng, NAMES)
        return {"text": name, "head": name, "gender": g, "number": "s", "person": 2,
                "cats": {"person", "kid", "animate"}}
    return subject(rng, {"person"}, name=False, dets=("poss1", "poss3", "def"))


@register("fr_classes.pron_pick")
def pron_pick(rng, p):
    """« Le pronom : « … » » — options: the pronoun and two other words of the sentence.
    ``kind``: subj (Elle chante…) | lui (Léa lui donne…) | me (Samuel me prête son vélo) |
    stressed (avec eux) | inverted (Viens-tu… ?) | possessive (le mien)."""
    kind = p.get("kind", "subj")
    if kind == "subj":
        s = subject(rng, {"person"}, pronoun=True, persons=[1, 2, 2, 3, 4, 5])
        c = clause(rng, subj=s, transitive=True)
        text = sentence(c["text"])
        pron = fr.capitalize(s["text"])
        return {"prompt": "Le pronom : « %s »" % text, "options": word_options(pron, [c["verb"], c["comp_head"]], text)}
    if kind in ("lui", "me"):
        s = _subj_for_pron(rng)
        inf, cats = pick(rng, GIVE)
        v = any_verb(inf)
        pron = pick(rng, ["lui", "leur"] if kind == "lui" else ["me", "te", "nous", "vous"])
        noun = pick(rng, [n for n in fr.nouns() if (n.cats & set(cats) or n.sing in cats) and not n.cats & {"body"}])
        det = pick(rng, ["indef", "poss%d" % (s["person"] + 1), "def"])
        gn = fr.GN(noun, pick(rng, "sp"), det)
        form = fr.conjugate(v, "present", s["person"])
        text = sentence("%s %s %s %s" % (s["text"], pron, form, gn.text))
        third = gn.det if kind == "me" and not gn.det.endswith("'") and gn.det not in ("un", "une", "des") else gn.noun_form
        first = s["head"] if s.get("head") else s["text"]
        return {"prompt": "Le pronom : « %s »" % text,
                "options": word_options(pron, [form if kind == "me" else first, third], text)}
    if kind == "stressed":
        s = subject(rng, {"person"}, dets=("poss1", "poss3", "def"))
        inf = pick(rng, [v for v in WITH if v in intrans_verbs(s)])
        prep = pick(rng, WITH[inf])
        pron = pick(rng, STRESSED)
        form = conj(any_verb(inf), "present", s)
        text = sentence("%s %s %s" % (with_subj(s, form), prep, pron))
        return {"prompt": "Le pronom : « %s »" % text, "options": word_options(pron, [s["head"], form], text)}
    if kind == "inverted":
        person, pron = pick(rng, [(1, "tu"), (1, "tu"), (4, "vous"), (3, "nous")])
        s = {"text": pron, "head": pron, "gender": "m", "number": "p" if person >= 3 else "s", "person": person,
             "cats": {"person", "kid", "animate"}}
        c = clause(rng, subj=s)
        verb = fr.capitalize(c["verb"])
        text = "%s-%s %s ?" % (verb, pron, c["comp"])
        return {"prompt": "Le pronom : « %s »" % text, "options": word_options(pron, [verb, c["comp_head"]], text)}
    if kind == "possessive":
        n = pick(rng, _concrete(lambda x: x.cats & {"toy", "clothing", "school", "container", "pet", "vehicle"}))
        number = pick(rng, "sp")
        person = pick(rng, range(6))
        gn = fr.GN(n, number, "dem")
        pron = POSS_PRON[person][(1 if n.gender == "f" else 0) + (2 if number == "p" else 0)]
        verb = "sont" if number == "p" else "est"
        text = sentence("%s %s %s" % (gn.text, verb, pron))
        det = fr.capitalize(gn.det)
        return {"prompt": "Le pronom : « %s »" % text, "options": [(det, False), (gn.noun_form, False), (pron, True)]}
    raise ValueError(kind)


@register("fr_classes.pron_or_det")
def pron_or_det(rng, p):
    """« Dans « Je la regarde. », « la » est… » déterminant | pronom. ``target``: pron | det."""
    target = p.get("target", "pron")
    s = subject(rng, {"person"}, pronoun=True)
    verbs = [v for v in transitive_verbs(s) if not fr.starts_with_vowel(v.inf)]
    v = pick(rng, verbs)
    o = obj_group(rng, v, s, adj_chance=0, dets=["def"])
    if fr.starts_with_vowel(o.noun_form):
        o = obj_group(rng, v, s, adj_chance=0, dets=["def"])
    form = fr.conjugate(v, "present", s["person"])
    word = o.det
    if target == "pron" or word.endswith("'"):
        word = {"m": "le", "f": "la"}[o.gender] if o.number == "s" else "les"
        text = sentence("%s %s %s" % (s["text"], word, form)) if not target == "det" else None
    if target == "det":
        if o.det.endswith("'"):
            o = fr.GN(pick(rng, [n for n in fr.nouns() if n.cats & v.obj and not n.elide]), pick(rng, "sp"), "def")
        word = o.det
        text = sentence("%s %s" % (fr.with_subject(s["text"], form), o.text))
    answer = "pronom" if target == "pron" else "déterminant"
    hint = "Est-ce que « %s » est suivi d'un nom ?" % word
    return {"prompt": "Dans « %s », « %s » est…" % (text, word),
            "options": _fixed(["déterminant", "pronom"], answer), "hint": hint}


@register("fr_classes.pron_replace")
def pron_replace(rng, p):
    """« « Le chat dort. » → « ___ dort. » » — il | elle | ils | elles for the subject."""
    r = rng.random()
    if r < 0.2:
        (a, ga), (b, gb) = rng.sample(NAMES, 2)
        g = "f" if ga == gb == "f" else "m"
        s = {"text": "%s et %s" % (a, b), "head": a, "gender": g, "number": "p", "person": 5,
             "cats": {"person", "kid", "animate"}}
    else:
        s = subject(rng, {"person", "pet", "bird"}, name=rng.random() < 0.3)
    c = clause(rng, subj=s, transitive=rng.random() < 0.3)
    rest = c["text"][len(s["text"]) + 1:]
    right = fr.capitalize(fr.subject_pronoun(s["person"], s["gender"]))
    others = [x for x in ["Il", "Elle", "Ils", "Elles"] if x != right]
    rng.shuffle(others)
    labels = [x for x in ["Il", "Elle", "Ils", "Elles"] if x == right or x in others[:2]]
    return {"prompt": "« %s » → « ___ %s. »" % (sentence(c["text"]), fr.clean(rest)),
            "options": [(x, x == right) for x in labels]}


@register("fr_classes.pron_person")
def pron_person(rng, p):
    """« Nous ___ au hockey. » — the verb takes the person of the pronoun."""
    for _try in range(50):
        s = subject(rng, {"person"}, pronoun=True)
        c = clause(rng, subj=s)
        if s["person"] == 0 and fr.starts_with_vowel(c["verb"]):
            continue
        v = c["verb_obj"]
        forms = [fr.conjugate(v, "present", k) for k in range(6)]
        wrongs = []
        for f in forms:
            if f != c["verb"] and f not in wrongs:
                wrongs.append(f)
        rng.shuffle(wrongs)
        if len(wrongs) < 2:
            continue
        opts = [(c["verb"], True)] + [(w, False) for w in wrongs[:2]]
        hint = "Le pronom « %s » donne sa personne au verbe." % s["text"]
        return {"prompt": sentence("%s ___ %s" % (fr.capitalize(s["text"]), c["comp"])),
                "options": sorted(opts, key=lambda o: forms.index(o[0])), "hint": hint}
    raise ValueError("pron_person")


TALK_TO = [("parler", ""), ("téléphoner", ""), ("écrire", " une lettre"), ("sourire", ""), ("répondre", ""),
           ("raconter", " une histoire"), ("dire", " bonjour")]


@register("fr_classes.pron_object")
def pron_object(rng, p):
    """« Zoé mange les pommes. → Zoé ___ mange. » (``kind=cd``: le / la / les) or « Olivier
    parle à sa sœur. → Olivier ___ parle. » (``kind=ci``: lui / leur)."""
    kind = p.get("kind", "cd")
    name, g = pick(rng, NAMES)
    s = {"text": name, "head": name, "gender": g, "number": "s", "person": 2, "cats": {"person", "kid", "animate"}}
    if kind == "cd":
        for _try in range(50):
            v = pick(rng, [x for x in transitive_verbs(s) if not fr.starts_with_vowel(x.inf)])
            o = obj_group(rng, v, s, adj_chance=0, dets=["def", "poss3"])
            if o.det != "l'" or o.number == "p":
                break
        form = fr.conjugate(v, "present", 2)
        right = "les" if o.number == "p" else ("la" if o.gender == "f" else "le")
        wrongs = [w for w in ["le", "la", "les"] if w != right]
        third = pick(rng, ["lui", "leur"])
        labels = sorted([right, pick(rng, wrongs), third], key=["le", "la", "les", "lui", "leur"].index)
        return {"prompt": "%s %s %s. → %s ___ %s." % (name, form, o.text, name, form),
                "options": [(x, x == right) for x in labels]}
    inf, rest = pick(rng, TALK_TO)
    v = any_verb(inf) if inf != "sourire" else None
    form = fr.conjugate(v, "present", 2) if v else "sourit"
    number = pick(rng, "sp")
    if number == "s" and rng.random() < 0.4:
        to = pick(rng, [n for n, _g in NAMES if n != name])
    else:
        n = pick(rng, [x for x in fr.nouns_in("family") if not x.elide])
        to = fr.GN(n, number, "poss3").text
    right = "leur" if number == "p" else "lui"
    cd = pick(rng, ["le", "la", "les"])
    labels = sorted([right, "leur" if right == "lui" else "lui", cd], key=["le", "la", "les", "lui", "leur"].index)
    return {"prompt": "%s %s%s à %s. → %s ___ %s%s." % (name, form, rest, to, name, form, rest),
            "options": [(x, x == right) for x in labels]}


LIKE = ["aime", "adore", "déteste", "préfère"]
HOBBIES = ["lire", "nager", "dessiner", "chanter", "patiner", "danser", "jouer dehors", "cuisiner", "courir",
           "glisser", "grimper", "bricoler", "jardiner", "tricoter"]


@register("fr_classes.cela")
def cela(rng, p):
    """« « Emma aime lire. » → « Emma aime ___. » » — « cela » replaces the infinitive."""
    name, g = pick(rng, NAMES)
    verb = pick(rng, LIKE)
    return {"prompt": "« %s %s %s. » → « %s %s ___. »" % (name, verb, pick(rng, HOBBIES), name, verb),
            "options": [("cela", True), ("elle" if g == "f" else "lui", False), ("le", False)]}


# (first sentence, a word of it, reactions with « me »)
FACTS = [("Il neige", "neige", ["me plaît", "me rend heureux"]), ("Il pleut", "pleut", ["me rend triste", "me dérange"]),
         ("Noah chante", "chante", ["me fait rire", "me plaît"]), ("Léa a gagné", "gagné", ["me rend fier", "me surprend"]),
         ("Le chat ronronne", "chat", ["me calme", "me fait sourire"]), ("Le vent souffle", "vent", ["me dérange", "me fait peur"]),
         ("Zoé rit", "rit", ["me fait rire", "me plaît"]), ("Le soleil brille", "soleil", ["me plaît", "me rend heureux"]),
         ("L'école commence", "école", ["me rend heureux", "me surprend"]), ("Samuel est malade", "malade", ["me rend triste", "me fait peur"]),
         ("Le chien aboie", "chien", ["me réveille", "me dérange"]), ("Le train arrive", "train", ["me rend heureux", "me surprend"]),
         ("Olivier joue du piano", "piano", ["me plaît", "me calme"]), ("La neige fond", "fond", ["me rend triste", "me surprend"])]


@register("fr_classes.cela_sentence")
def cela_sentence(rng, p):
    """« Dans « Il neige. Cela me plaît. », « Cela » remplace… » — the whole sentence."""
    first, word, reacts = pick(rng, FACTS)
    pron = pick(rng, ["Cela", "Ça"])
    return {"prompt": "Dans « %s. %s %s. », « %s » remplace…" % (first, pron, pick(rng, reacts), pron),
            "options": [("le mot « %s »" % word, False), ("la phrase « %s »" % first, True), ("le mot « me »", False)]}


# ----------------------------------------------------------------------------- adverbs
MANNER = {"jouer": ["calmement", "joyeusement", "bien", "sagement"], "chanter": ["fort", "doucement", "bien", "joyeusement"],
          "danser": ["bien", "joyeusement", "lentement"], "marcher": ["lentement", "vite", "doucement", "prudemment"],
          "sauter": ["haut", "loin", "joyeusement"], "patiner": ["vite", "bien", "lentement", "prudemment"],
          "nager": ["vite", "bien", "lentement"], "dormir": ["profondément", "bien", "calmement"],
          "courir": ["vite", "lentement", "rapidement"], "travailler": ["fort", "bien", "calmement"],
          "crier": ["fort"], "glisser": ["vite", "prudemment"], "plonger": ["prudemment", "bien"]}
FREQ = ["souvent", "toujours", "parfois", "rarement", "encore"]
DEGREE = ["très", "trop", "assez", "vraiment", "plutôt"]
PLACE_ADV = [("habiter", "ici"), ("habiter", "loin"), ("jouer", "dehors"), ("attendre", "ici"), ("dormir", "dehors"),
             ("jouer", "partout"), ("attendre", "dehors"), ("chercher", "partout"), ("habiter", "là-bas"),
             ("travailler", "ailleurs")]
NO_DEGREE = ("génial", "spécial", "nouveau", "neuf", "ancien", "mûr", "cuit", "cru", "prêt", "vide", "plein")
ACTIONS = ("manger", "ranger", "laver", "lire", "écrire", "dessiner", "finir", "choisir", "chercher", "trouver",
           "nettoyer", "mettre", "ouvrir", "construire", "goûter", "remplir", "apporter", "prendre",
           "acheter", "réparer", "préparer", "attraper", "lancer")
BEING = [("arriver", ["à la maison", "au chalet", "à l'école"]), ("partir", ["en vacances", "pour l'école"]),
         ("rester", ["à la maison", "au lit"]), ("tomber", ["dans la neige", "sur la glace"]),
         ("sortir", ["de la piscine", "du lac"])]
SURE = ["peut-être", "sûrement", "probablement", "certainement"]


@register("fr_classes.adv_pick")
def adv_pick(rng, p):
    """« L'adverbe : « La tortue avance lentement. » » ``kind``: manner (at the end) | freq
    (souvent, after the verb) | degree (très + adjective) | place (ici, dehors) | mid (4
    options) | time (Demain, at the start) | pc (déjà, between the auxiliary and the
    participle) | sure (peut-être, sûrement)."""
    kind = p.get("kind", "manner")
    if kind in ("manner", "freq", "mid"):
        s = subject(rng, {"person", "pet"})
        inf = pick(rng, [v for v in intrans_verbs(s) if v in MANNER])
        form = conj(any_verb(inf), "present", s)
        if kind == "manner":
            adv = pick(rng, MANNER[inf])
            text = sentence("%s %s" % (with_subj(s, form), adv))
            return {"prompt": "L'adverbe : « %s »" % text, "options": word_options(adv, [s["head"], form], text)}
        adv = pick(rng, FREQ)
        pl, head = place(rng, inf, s)
        text = sentence("%s %s %s" % (with_subj(s, form), adv, pl))
        others = [s["head"], form, head] if kind == "mid" else [form, head]
        return {"prompt": "L'adverbe : « %s »" % text, "options": word_options(adv, others, text)}
    if kind == "degree":
        for _t in range(100):
            n = pick(rng, _concrete())
            adjs = [a for a in fr.adjectives() if _fits(a, n) and a.ms not in NO_DEGREE and "color" not in a.cats]
            if adjs:
                break
        a = pick(rng, adjs)
        number = pick(rng, "sp")
        gn = fr.GN(n, number, pick(rng, ["def", "dem"]) if det_ok(n, "poss1") is False else pick(rng, ["def", "dem", "poss1"]))
        adv = pick(rng, DEGREE)
        adj = a.form(n.gender, number)
        text = sentence("%s %s %s %s" % (gn.text, "sont" if number == "p" else "est", adv, adj))
        return {"prompt": "L'adverbe : « %s »" % text, "options": word_options(adv, [gn.noun_form, adj], text)}
    if kind == "place":
        inf, adv = pick(rng, PLACE_ADV)
        s = subject(rng, {"person"}, dets=("poss1", "poss3"))
        form = conj(any_verb(inf), "present", s)
        text = sentence("%s %s" % (with_subj(s, form), adv))
        return {"prompt": "L'adverbe : « %s »" % text, "options": word_options(adv, [s["head"], form], text)}
    if kind == "time":
        adv = pick(rng, ["Demain", "Bientôt", "Aujourd'hui", "Maintenant"])
        tense = "futur" if adv in ("Demain", "Bientôt") else "present"
        c = clause(rng, tense)
        text = sentence("%s, %s" % (adv, c["text"]))
        return {"prompt": "L'adverbe : « %s »" % text, "options": word_options(adv, [c["verb"], c["comp_head"]], text)}
    if kind == "pc":
        s = subject(rng, {"person"}, pronoun=rng.random() < 0.5)
        if rng.random() < 0.5:
            inf, comps = pick(rng, BEING)
            v = any_verb(inf)
            rest = " " + pick(rng, comps)
        else:
            v = pick(rng, transitive_verbs(s))
            rest = " " + obj_group(rng, v, s, adj_chance=0).text
        aux, pp = conj(v, "passe_compose", s).split(" ")
        adv = pick(rng, ["déjà", "enfin", "encore"])
        text = sentence("%s %s %s%s" % (with_subj(s, aux), adv, pp, rest))
        return {"prompt": "L'adverbe : « %s »" % text, "options": word_options(adv, [aux, pp], text)}
    if kind == "sure":
        s = subject(rng, {"person"}, dets=("poss1", "poss3"))
        v = pick(rng, transitive_verbs(s))
        o = obj_group(rng, v, s, adj_chance=0)
        aux, pp = conj(v, "passe_compose", s).split(" ")
        adv = pick(rng, SURE)
        text = sentence("%s %s %s %s" % (with_subj(s, aux), adv, pp, o.text))
        return {"prompt": "L'adverbe : « %s »" % text, "options": word_options(adv, [s["head"], o.noun_form], text)}
    raise ValueError(kind)


@register("fr_classes.adv_class")
def adv_class(rng, p):
    """« Dans « un très long hiver », « très » est… » adjectif | adverbe | déterminant."""
    for _t in range(200):
        n = pick(rng, _concrete())
        adjs = [a for a in fr.adjectives() if a.pre and _fits(a, n) and a.ms in ("petit", "grand", "gros", "joli", "beau")]
        if adjs:
            break
    a = pick(rng, adjs)
    number = pick(rng, "sp")
    adv = pick(rng, ["très", "trop", "si"])
    det = pick(rng, ["indef", "def", "dem", "poss1", "poss3"])
    if not det_ok(n, det):
        det = "def"
    if det == "indef" and number == "p":
        det = "def"
    d = fr.determiner(det, n.gender, number, adv)
    adj = a.form(n.gender, number, before_vowel=n.elide)
    return {"prompt": "Dans « %s %s %s %s », « %s » est…" % (d, adv, adj, n.form(number), adv),
            "options": _fixed(["adjectif", "adverbe", "déterminant"], "adverbe")}


@register("fr_classes.adv_invariable")
def adv_invariable(rng, p):
    """« Ces filles parlent ___. » doucement | doucements: the adverb never takes an « s »."""
    s = subject(rng, {"person", "pet"}, number="p", name=False)
    inf = pick(rng, [v for v in intrans_verbs(s) if v in MANNER and v != "crier"])
    adv = pick(rng, [x for x in MANNER[inf] if x not in ("bien",)] or MANNER[inf])
    form = conj(any_verb(inf), "present", s)
    return {"prompt": sentence("%s ___" % with_subj(s, form)), "options": [(adv, True), (adv + "s", False)]}


NEG = ["pas", "plus", "jamais"]


def _neg_clause(rng):
    """A clause to put in the negative: never « un / une / des » after the verb (they
    would become « de »), so the object takes « le / la / les » or a possessive."""
    for _t in range(50):
        s = subject(rng, {"person"}, pronoun=rng.random() < 0.5, persons=[1, 2, 3, 4, 5])
        if rng.random() < 0.5:
            v = pick(rng, transitive_verbs(s))
            o = obj_group(rng, v, s, adj_chance=0, dets=["def", "poss%d" % (s["person"] + 1)])
            form = conj(v, "present", s)
            c = {"verb": form, "comp": o.text, "transitive": True}
        else:
            c = clause(rng, subj=s, transitive=False)
        if not fr.starts_with_vowel(c["verb"]):
            return s, c
    raise ValueError("neg")


@register("fr_classes.neg_pick")
def neg_pick(rng, p):
    """« L'adverbe de négation : « Il ne mange pas. » » — two pieces around the verb."""
    s, c = _neg_clause(rng)
    neg = pick(rng, NEG)
    comp = c["comp"] if c["transitive"] or rng.random() < 0.6 else ""
    text = sentence("%s ne %s %s %s" % (s["text"], c["verb"], neg, comp))
    label = "ne… %s" % neg
    first = fr.capitalize(s["text"]) if s["kind"] == "pronoun" else s["head"]
    hint = "L'adverbe de négation a deux morceaux autour du verbe : ne… %s." % neg
    return {"prompt": "L'adverbe de négation : « %s »" % text,
            "options": [(first, False), (c["verb"], False), (label, True)], "hint": hint}


@register("fr_classes.neg_order")
def neg_order(rng, p):
    """« Quelle phrase est correcte ? » — ne before the verb, pas / plus / jamais after."""
    s, c = _neg_clause(rng)
    neg = pick(rng, ["jamais", "plus", "pas"])
    comp = " " + c["comp"] if c["transitive"] or rng.random() < 0.5 else ""
    subj = fr.capitalize(s["text"])
    right = sentence("%s ne %s %s%s" % (subj, c["verb"], neg, comp))
    w1 = sentence("%s ne %s %s%s" % (subj, neg, c["verb"], comp))
    w2 = sentence("%s %s ne %s%s" % (subj, c["verb"], neg, comp))
    return {"prompt": "Quelle phrase est correcte ?", "options": [(w1, False), (right, True), (w2, False)]}


RULES = [("courir", "dans le corridor"), ("crier", "en classe"), ("toucher", "le four"), ("manger", "en classe"),
         ("parler", "pendant le film"), ("jouer", "avec les allumettes"), ("laisser", "la porte ouverte"),
         ("sortir", "sans tuque"), ("marcher", "sur la glace mince"), ("nourrir", "les canards"),
         ("lancer", "la balle dans la maison"), ("traverser", "sans regarder"), ("grimper", "sur la clôture"),
         ("oublier", "ton lunch"), ("courir", "près de la piscine")]


@register("fr_classes.neg_inf")
def neg_inf(rng, p):
    """« Quelle consigne est correcte ? » — before an infinitive, « ne pas » stays together."""
    inf, rest = pick(rng, RULES)
    neg = pick(rng, ["pas", "pas", "jamais", "plus"])
    if rng.random() < 0.3:
        rest = ""
    tail = (" " + rest) if rest else ""
    right = "Ne %s %s%s." % (neg, inf, tail)
    w1 = "Ne %s %s%s." % (inf, neg, tail)
    w2 = "%s ne %s%s." % (fr.capitalize(inf), neg, tail)
    hint = "Devant un infinitif, « ne %s » reste ensemble." % neg
    return {"prompt": "Quelle consigne est correcte ?", "options": [(w1, False), (w2, False), (right, True)], "hint": hint}


CONTRASTS = [("est {petit}", "court très vite"), ("est {fatigué}", "continue de jouer"), ("a peur de l'eau", "plonge dans le lac"),
             ("est {malade}", "veut aller dehors"), ("a beaucoup étudié", "trouve l'examen difficile"),
             ("n'a pas faim", "mange tout son dessert"), ("est {jeune}", "lit déjà de gros romans"),
             ("a perdu le match", "sourit"), ("est très {grand}", "ne touche pas le plafond"),
             ("a mal au pied", "finit la course"), ("est {timide}", "chante devant la classe"),
             ("adore la neige", "reste à l'intérieur"), ("a couru longtemps", "n'est pas {fatigué}")]
FEM = {"petit": "petite", "fatigué": "fatiguée", "malade": "malade", "jeune": "jeune", "grand": "grande",
       "timide": "timide"}


def _agree_text(text, g):
    for m, f in FEM.items():
        text = text.replace("{%s}" % m, f if g == "f" else m)
    return text


@register("fr_classes.ensuite")
def ensuite(rng, p):
    """« J'ai mangé une pomme, ___ une banane. » ensuite (la suite) | pourtant (l'opposition)."""
    rel = p.get("rel", "suite")
    if rel == "suite":
        name, g = _person3(rng)
        s = {"text": name, "head": name, "gender": g, "number": "s", "person": 2, "cats": {"person", "kid", "animate"}}
        verbs = [v for v in transitive_verbs(s) if v.inf in ACTIONS]
        v1 = pick(rng, verbs)
        v2 = pick(rng, [v for v in verbs if v.inf != v1.inf])
        o1, o2 = obj_group(rng, v1, s, adj_chance=0), obj_group(rng, v2, s, adj_chance=0)
        pron = {"text": "elle" if g == "f" else "il", "person": 2, "gender": g}
        text = sentence("%s %s %s, ___ %s %s %s" % (name, conj(v1, "passe_compose", s), o1.text,
                                                    pron["text"], conj(v2, "passe_compose", pron), o2.text))
        right = "ensuite"
    else:
        name, g = pick(rng, NAMES)
        a, b = pick(rng, CONTRASTS)
        pron = "elle" if g == "f" else "il"
        text = sentence("%s %s, ___ %s %s" % (name, _agree_text(a, g), pron, _agree_text(b, g)))
        right = "pourtant"
    return {"prompt": text, "options": _fixed(["ensuite", "pourtant"], right)}


# ----------------------------------------------------------------------------- -ment
@functools.lru_cache(maxsize=None)
def _ment():
    with open(os.path.join(fr.DATA, "fr_classes_ment.csv"), encoding="utf-8") as f:
        return tuple(csv.DictReader(f, delimiter=";"))


def _ment_wrongs(row):
    adj, fem, rule = row["adj"], row["fem"], row["rule"]
    if rule == "fem":
        cands = [adj + "ment", fem[:-1] + "ment" if fem.endswith("e") else None, fem + "mment"]
    elif rule == "vowel":
        cands = [fem + "ment"]
    elif rule == "ent":
        cands = [adj + "ment", adj[:-3] + "amment", adj + "ement"]
    else:
        cands = [adj + "ement", adj[:-3] + "emment", adj + "ment"]
    out = []
    for c in cands:
        if c and c != row["adverb"] and c not in out:
            out.append(c)
    return out


@register("fr_classes.ment")
def ment(rng, p):
    """Form the adverb in « -ment ». ``rule``: fem (féminin + -ment) | vowel (-i, -u, -é:
    masculin + -ment) | ent (-emment) | ant (-amment). Asked alone (« L'adverbe formé avec
    « lent » : ») or in a sentence (« Samuel travaille ___. (sérieux) »)."""
    rule = p.get("rule", "fem")
    row = pick(rng, [r for r in _ment() if r["rule"] == rule])
    wrongs = _ment_wrongs(row)
    rng.shuffle(wrongs)
    opts = [(row["adverb"], True)] + [(w, False) for w in wrongs[:2]]
    opts.sort(key=lambda o: o[0])
    if rng.random() < 0.5:
        return {"prompt": "L'adverbe formé avec « %s » :" % row["adj"], "options": opts}
    frame = pick(rng, row["frames"].split("/"))
    if "{S}" in frame:
        name, _g = _person3(rng)
        frame = frame.replace("{S}", name)
    return {"prompt": "%s (%s)" % (frame, row["adj"]), "options": opts}


# ----------------------------------------------------------------------------- prepositions
# preposition: frames (verb infinitive or « se + verb », [(complement, head)])
PREP_FRAMES = {
    "sur": [("dormir", [("le divan", "divan"), ("le lit", "lit")]), ("sauter", [("le trampoline", "trampoline"), ("le lit", "lit")]),
            ("marcher", [("le trottoir", "trottoir"), ("la glace", "glace")])],
    "sous": [("se cacher", [("la table", "table"), ("le lit", "lit"), ("la galerie", "galerie")]),
             ("dormir", [("la tente", "tente"), ("l'arbre", "arbre")])],
    "dans": [("nager", [("le lac", "lac"), ("la piscine", "piscine")]), ("jouer", [("la cour", "cour"), ("le parc", "parc")])],
    "derrière": [("se cacher", [("l'arbre", "arbre"), ("la porte", "porte"), ("le divan", "divan")]),
                 ("courir", [("le chien", "chien"), ("l'autobus", "autobus")])],
    "devant": [("attendre", [("l'école", "école"), ("la porte", "porte"), ("la bibliothèque", "bibliothèque")]),
               ("s'asseoir", [("la fenêtre", "fenêtre"), ("le foyer", "foyer")])],
    "avec": [("jouer", [("son chien", "chien"), ("ses amis", "amis"), ("Léa", "Léa"), ("sa sœur", "sœur")]),
             ("patiner", [("son cousin", "cousin"), ("ses amies", "amies")])],
    "vers": [("marcher", [("la maison", "maison"), ("l'école", "école"), ("le lac", "lac"), ("elle", "elle")]),
             ("courir", [("la porte", "porte"), ("le parc", "parc"), ("lui", "lui")])],
    "chez": [("aller", [("sa tante", "tante"), ("Léa", "Léa"), ("son ami", "ami"), ("le dentiste", "dentiste")]),
             ("dormir", [("sa grand-mère", "grand-mère"), ("son cousin", "cousin")])],
    "sans": [("sortir", [("sa tuque", "tuque"), ("son manteau", "manteau"), ("ses mitaines", "mitaines")]),
             ("partir", [("son sac", "sac"), ("son lunch", "lunch")])],
    "malgré": [("jouer", [("la pluie", "pluie"), ("le froid", "froid"), ("la neige", "neige")]),
               ("patiner", [("le vent", "vent"), ("le froid", "froid")]), ("sortir", [("la tempête", "tempête"), ("la pluie", "pluie")])],
    "à cause de": [("tomber", [("la glace", "glace"), ("la neige", "neige")]), ("rester", [("la tempête", "tempête"), ("la pluie", "pluie")]),
                   ("glisser", [("la glace", "glace")])],
    "en face de": [("habiter", [("l'école", "école"), ("la bibliothèque", "bibliothèque"), ("la piscine", "piscine")]),
                   ("attendre", [("l'épicerie", "épicerie"), ("la pharmacie", "pharmacie")])],
    "au cours de": [("partir", [("la nuit", "nuit"), ("la journée", "journée"), ("la semaine", "semaine")]),
                    ("arriver", [("la soirée", "soirée"), ("la nuit", "nuit")])],
    "à côté de": [("s'asseoir", [("sa sœur", "sœur"), ("la fenêtre", "fenêtre"), ("son ami", "ami")]),
                  ("dormir", [("son chien", "chien"), ("la porte", "porte")])],
    "près de": [("habiter", [("l'école", "école"), ("la plage", "plage"), ("la rivière", "rivière")]),
                ("jouer", [("la maison", "maison"), ("la clôture", "clôture")])],
    "autour de": [("courir", [("la maison", "maison"), ("l'arbre", "arbre"), ("la piscine", "piscine")])],
    "loin de": [("habiter", [("l'école", "école"), ("la ville", "ville"), ("sa grand-mère", "grand-mère")])],
}
SIMPLE = ["sur", "sous", "dans", "derrière", "devant", "avec", "vers", "chez", "sans"]
COMPOUND = ["à cause de", "en face de", "au cours de", "à côté de", "près de", "autour de", "loin de"]
PAST = {"tomber", "rester", "glisser", "jouer", "patiner", "sortir", "partir", "arriver"}
CITIES = ["Québec", "Montréal", "Gaspé", "Sherbrooke", "Rimouski", "Ottawa", "Trois-Rivières"]


def _say(rng, s, inf, tense="present"):
    """The verb of a frame for this subject (« se cache », « s'assoit », « a joué »)."""
    if inf == "s'asseoir":
        return ["m'assois", "t'assois", "s'assoit", "nous assoyons", "vous assoyez", "s'assoient"][s["person"]], "assoit"
    pron = None
    if inf.startswith("se "):
        inf = inf[3:]
        pron = ["me", "te", "se", "nous", "vous", "se"][s["person"]]
    v = any_verb(inf)
    form = conj(v, tense, s)
    label = form.split(" ")[-1] if " " in form else form
    return ("%s %s" % (pron, form) if pron else form), label


@register("fr_classes.prep_pick")
def prep_pick(rng, p):
    """« La préposition : « Le chat dort sur le lit. » » ``kind``: simple | compound (à cause
    de, en face de…) | malgre | city (à Québec, de l'école)."""
    kind = p.get("kind", "simple")
    s = subject(rng, {"person"}, number="s", dets=("poss1", "poss3"))
    if kind == "city":
        if rng.random() < 0.5:
            prep, comp, head = "à", pick(rng, CITIES), None
            form, label = _say(rng, s, pick(rng, ["aller", "arriver", "partir"]))
        else:
            prep = "de"
            comp, head = pick(rng, [("l'école", "école"), ("la piscine", "piscine"), ("la plage", "plage"),
                                    ("la bibliothèque", "bibliothèque"), ("la ferme", "ferme")])
            form, label = fr.conjugate(fr.verb("revenir"), "present", s["person"]), None
            label = form
        text = sentence("%s %s %s %s" % (s["text"], form, prep, comp))
        others = [label, head or comp]
        if s["kind"] == "name":
            others.append(s["head"])
        return {"prompt": "La préposition : « %s »" % text, "options": word_options(prep, others[:2] + others[2:3], text)}
    preps = {"simple": SIMPLE, "compound": COMPOUND, "malgre": ["malgré"]}[kind]
    prep = pick(rng, preps)
    inf, comps = pick(rng, PREP_FRAMES[prep])
    comp, head = pick(rng, comps)
    tense = "passe_compose" if (prep in ("malgré", "à cause de") and inf in PAST) else "present"
    form, label = _say(rng, s, inf, tense)
    if comp.startswith("son ") or comp.startswith("sa ") or comp.startswith("ses "):
        pass  # the subject is a third person: « son », « sa », « ses » agree
    text = sentence("%s %s %s %s" % (fr.capitalize(s["text"]), form, prep, comp))
    first = s["head"]
    opts = [label, head]
    if rng.random() < 0.5:
        opts.append(first)
    return {"prompt": "La préposition : « %s »" % text, "options": word_options(prep, opts, text)}


CONTAINERS = [("une tasse", ["lait", "chocolat chaud", "thé"]), ("un verre", ["jus", "lait"]), ("un sac", ["billes", "bonbons", "farine"]),
              ("une boîte", ["crayons", "biscuits", "céréales"]), ("un bol", ["soupe", "fraises", "céréales"]),
              ("un pot", ["miel", "confiture"]), ("un panier", ["pommes", "fraises"]), ("une paire", ["bottes", "mitaines", "lunettes"]),
              ("un morceau", ["gâteau", "fromage", "pain"]), ("une poignée", ["bonbons", "noix"]),
              ("un litre", ["lait", "jus"]), ("une cuillère", ["sucre", "miel"]), ("une tranche", ["pain", "fromage", "melon"]),
              ("une assiette", ["frites", "fruits", "pâtes"]), ("une pile", ["livres", "assiettes", "feuilles"]),
              ("un bouquet", ["fleurs", "ballons"]), ("une bouteille", ["jus", "lait"]), ("un tas", ["feuilles", "neige"])]
FOR_WHAT = [("un cadeau", "pour"), ("une lettre", "pour"), ("un dessin", "pour"), ("une tarte", "avec"),
            ("un thé", "sans"), ("un livre", "sur"), ("une promenade", "avec"), ("un gâteau", "pour")]
FOR_WHO = ["elle", "lui", "Léa", "toi", "eux", "ma sœur", "mon oncle", "Noah", "moi", "nous"]
WITH_WHAT = {"une tarte": ["de la crème", "des bleuets"], "un thé": ["sucre", "lait"], "un livre": ["les volcans", "les chats"],
             "une promenade": ["mon chien", "ma grand-mère", "eux"]}


@register("fr_classes.prep_class")
def prep_class(rng, p):
    """« Dans « une tasse de lait », « de » est… » (``set=det``: déterminant | préposition |
    pronom) or « Dans « un cadeau pour elle », « pour » est… » (``set=adv``: préposition |
    pronom | adverbe)."""
    which = p.get("set", "det")
    if which == "det":
        head, contents = pick(rng, CONTAINERS)
        text, word = "%s de %s" % (head, pick(rng, contents)), "de"
        labels = ["déterminant", "préposition", "pronom"]
    else:
        head, word = pick(rng, FOR_WHAT)
        comp = pick(rng, WITH_WHAT.get(head, FOR_WHO))
        text = "%s %s %s" % (head, word, comp)
        labels = ["préposition", "pronom", "adverbe"]
    return {"prompt": "Dans « %s », « %s » est…" % (text, word), "options": _fixed(labels, "préposition")}


PREPS = ["dans", "sur", "sous", "avec", "pour", "sans", "vers", "chez", "entre", "contre", "derrière", "devant", "malgré"]


@register("fr_classes.invariable")
def invariable(rng, p):
    """« Quel mot est invariable ? » — an adjective, a preposition, a noun."""
    a = pick(rng, fr.adjectives())
    adj = pick(rng, [a.ms, a.fs])
    n = pick(rng, _concrete())
    return {"prompt": "Quel mot est invariable ?",
            "options": [(adj, False), (pick(rng, PREPS), True), (n.sing, False)]}


EVENTS = [("Le match", "m"), ("La partie", "f"), ("Le spectacle", "m"), ("La sortie", "f"), ("Le pique-nique", "m"),
          ("La course", "f"), ("Le cours de natation", "m"), ("La fête", "f"), ("Le tournoi", "m")]
CAUSES = ["la pluie", "la neige", "la tempête", "la grêle", "la chaleur", "la glace", "la brume"]


@register("fr_classes.cause_or_despite")
def cause_or_despite(rng, p):
    """« Le match est annulé ___ la neige. » malgré | à cause de (here: the cause)."""
    ev, g = pick(rng, EVENTS)
    pp = pick(rng, ["annulé", "reporté"]) + ("e" if g == "f" else "")
    return {"prompt": sentence("%s est %s ___ %s" % (ev, pp, pick(rng, CAUSES))),
            "options": _fixed(["malgré", "à cause de"], "à cause de")}


GOALS = [("gagner", "s'entraîne très fort"), ("grandir", "mange bien"), ("arriver à l'heure", "part tôt"),
         ("ne pas avoir froid", "met sa tuque"), ("bien dormir", "se couche tôt"), ("attraper l'autobus", "court vite"),
         ("réussir son examen", "étudie chaque soir"), ("apprendre à nager", "va à la piscine"),
         ("faire plaisir à sa mère", "range sa chambre"), ("voir les étoiles", "sort le soir"),
         ("acheter un vélo", "garde ses sous"), ("lire tranquille", "va dans sa chambre"),
         ("faire un bonhomme de neige", "sort dans la cour"), ("jouer du piano", "pratique chaque jour")]


@register("fr_classes.pour_goal")
def pour_goal(rng, p):
    """« ___ gagner, il s'entraîne très fort. » Pour | Malgré | À cause de (the goal)."""
    goal, act = pick(rng, GOALS)
    name, _g = _person3(rng)
    who = pick(rng, [name[0].lower() + name[1:] if (name, _g) in PEOPLE else name, "il", "elle"])
    return {"prompt": sentence("___ %s, %s %s" % (goal, who, act)),
            "options": _fixed(["Pour", "Malgré", "À cause de"], "Pour")}


@register("fr_classes.pour_meaning")
def pour_meaning(rng, p):
    """« « Il étudie pour réussir. » « pour » marque… » la cause | le but."""
    goal, act = pick(rng, GOALS)
    name, _g = _person3(rng)
    return {"prompt": "« %s » « pour » marque…" % sentence("%s %s pour %s" % (name, act, goal)),
            "options": _fixed(["la cause", "le but"], "le but")}


# ----------------------------------------------------------------------------- conjunctions
PARTITIVE = ["du pain", "du beurre", "du lait", "du jus", "de la soupe", "du fromage", "de la confiture", "du miel",
             "du thé", "du café", "de la crème", "des biscuits", "des pommes", "du riz"]
BUTS = [("petit", "petite", "fort", "forte"), ("timide", "timide", "gentil", "gentille"),
        ("jeune", "jeune", "très grand", "très grande"), ("fatigué", "fatiguée", "content", "contente"),
        ("malade", "malade", "souriant", "souriante"), ("lent", "lente", "prudent", "prudente"),
        ("petit", "petite", "rapide", "rapide"), ("sérieux", "sérieuse", "drôle", "drôle"),
        ("nerveux", "nerveuse", "prêt", "prête"), ("calme", "calme", "rapide", "rapide"),
        ("grand", "grande", "léger", "légère")]
BECAUSE = [("met sa tuque", "tuque", "il fait froid", "froid"), ("ouvre la fenêtre", "fenêtre", "il fait chaud", "chaud"),
           ("prend son parapluie", "parapluie", "il pleut", "pleut"), ("mange une pomme", "pomme", "{p} a faim", "faim"),
           ("se couche tôt", "couche", "{p} est {fatigué}", "{fatigué}"), ("court vite", "court", "{p} est en retard", "retard"),
           ("sourit", "sourit", "{p} a gagné", "gagné"), ("met ses bottes", "bottes", "il neige", "neige"),
           ("boit de l'eau", "eau", "{p} a soif", "soif"), ("reste à la maison", "maison", "{p} est {malade}", "{malade}")]
SI_END = ["si tu veux", "si nous avons le temps", "si tu es prêt", "si elle peut", "si la neige tombe", "si Léa vient",
          "si maman accepte", "si le soleil brille"]
SI_START = [("tu cours", "cours", "tu gagneras", "gagneras"), ("tu veux", "veux", "nous irons au parc", "irons"),
            ("nous gagnons", "gagnons", "nous serons contents", "serons"), ("Léa vient", "vient", "nous jouerons dehors", "jouerons"),
            ("le soleil brille", "brille", "nous ferons un pique-nique", "ferons"),
            ("vous écoutez", "écoutez", "vous comprendrez", "comprendrez"),
            ("tu te dépêches", "dépêches", "tu arriveras à l'heure", "arriveras"),
            ("tu manges ta soupe", "manges", "tu auras un dessert", "auras"),
            ("il neige", "neige", "nous glisserons", "glisserons"),
            ("tu ranges ta chambre", "ranges", "tu pourras jouer", "pourras"),
            ("nous partons tôt", "partons", "nous verrons le lever du soleil", "verrons"),
            ("vous pratiquez", "pratiquez", "vous jouerez mieux", "jouerez"),
            ("la glace est solide", "est", "nous patinerons sur le lac", "patinerons"),
            ("tu lis ce roman", "lis", "tu l'aimeras", "aimeras")]
SI_COND = [("tu veux", "veux"), ("le soleil brille", "brille"), ("nous avons le temps", "avons"),
           ("maman accepte", "accepte"), ("la pluie arrête", "arrête"), ("tu es d'accord", "es")]
THINK = ["sait", "pense", "dit", "croit"]


def _two_clauses(rng):
    """Two clauses without an object, different verbs; the second subject never starts
    with a vowel (« que » and « lorsque » would be elided)."""
    for _t in range(100):
        c1 = clause(rng, subj=subject(rng, {"person"}, number="s"), transitive=False)
        c2 = clause(rng, subj=subject(rng, {"person"}, number="s"), transitive=False)
        if c1["verb"] != c2["verb"] and not fr.starts_with_vowel(c2["subj"]["text"]) \
                and c1["subj"]["text"] != c2["subj"]["text"]:
            return c1, c2
    raise ValueError("two clauses")


def _fill_because(text, g):
    pron = "elle" if g == "f" else "il"
    return _agree_text(text.replace("{p}", pron), g)


@register("fr_classes.conj_pick")
def conj_pick(rng, p):
    """« La conjonction : « … » » — options: the conjunction and two words of the sentence.
    ``kind``: et | ou | mais | car | quand | lorsque | pendant | si_end | si_start | que."""
    kind = p.get("kind", "et").replace(" ", "_")
    if kind == "et":
        s = subject(rng, {"person"})
        v = pick(rng, transitive_verbs(s))
        o1 = obj_group(rng, v, s, adj_chance=0, number="s")
        for _t in range(50):
            o2 = obj_group(rng, v, s, adj_chance=0)
            if o2.noun.sing != o1.noun.sing:
                break
        form = conj(v, "present", s)
        text = sentence("%s %s et %s" % (with_subj(s, form), o1.text, o2.text))
        return {"prompt": "La conjonction : « %s »" % text, "options": word_options("et", [form, o2.noun_form], text)}
    if kind == "ou":
        n1, n2 = rng.sample([n for n in fr.nouns_in("fruit", "sweet") if n.sing != "sandwich"], 2)
        ask = pick(rng, ["Veux-tu", "Préfères-tu", "Prends-tu", "Voulez-vous"])
        g1, g2 = fr.GN(n1, "s", "indef"), fr.GN(n2, "s", "indef")
        text = "%s %s ou %s ?" % (ask, g1.text, g2.text)
        return {"prompt": "La conjonction : « %s »" % text, "options": [("ou", True), (n1.sing, False), (n2.sing, False)]}
    if kind == "mais":
        a = pick(rng, BUTS)
        name, g = _person3(rng)
        f = 1 if g == "f" else 0
        pron = "elle" if g == "f" else "il"
        first, second = a[f], a[2 + f]
        text = "%s est %s, mais %s est %s." % (name, first, pron, second)
        return {"prompt": "La conjonction : « %s »" % text,
                "options": [(first.split()[-1], False), ("mais", True), (second.split()[-1], False)]}
    if kind == "car":
        act, w1, why, w2 = pick(rng, BECAUSE)
        name, g = _person3(rng)
        text = "%s %s, car %s." % (name, act, _fill_because(why, g))
        return {"prompt": "La conjonction : « %s »" % text,
                "options": order([(w1, False), (_fill_because(w2, g), False), ("car", True)], text)}
    if kind in ("quand", "lorsque", "pendant"):
        word = {"quand": "quand", "lorsque": "lorsque", "pendant": "pendant que"}[kind]
        c1, c2 = _two_clauses(rng)
        text = sentence("%s %s %s" % (c1["text"].split(" " + c1["comp"])[0], word, c2["text"]))
        return {"prompt": "La conjonction : « %s »" % text, "options": word_options(word, [c1["verb"], c2["verb"]], text)}
    if kind == "si_end":
        c = clause(rng, "futur", transitive=False)
        text = sentence("%s %s" % (c["text"], pick(rng, SI_END)))
        return {"prompt": "La conjonction : « %s »" % text, "options": word_options("si", [c["verb"], c["comp_head"]], text)}
    if kind == "si_start":
        if rng.random() < 0.5:
            cond, w1, main, w2 = pick(rng, SI_START)
            text = "Si %s, %s." % (cond, main)
        else:
            cond, w1 = pick(rng, SI_COND)
            c = clause(rng, "futur", transitive=False)
            w2 = c["verb"]
            text = sentence("Si %s, %s" % (cond, c["text"]))
        return {"prompt": "La conjonction : « %s »" % text, "options": [(w1, False), ("Si", True), (w2, False)]}
    if kind == "que":
        name, g = _person3(rng)
        verb = pick(rng, THINK)
        for _t in range(50):
            c = clause(rng, subj=subject(rng, {"person", "pet"}, pronoun=rng.random() < 0.3, persons=[1, 3, 4]))
            if not fr.starts_with_vowel(c["subj"]["text"]):
                break
        text = sentence("%s %s que %s" % (name, verb, c["text"]))
        return {"prompt": "La conjonction : « %s »" % text, "options": word_options("que", [verb, c["verb"]], text)}
    raise ValueError(kind)


@register("fr_classes.conj_fill")
def conj_fill(rng, p):
    """« Tu veux une pomme ___ une poire ? » car | ou | mais."""
    n1, n2 = rng.sample(fr.nouns_in(pick(rng, ["fruit", "sweet", "toy", "clothing"])), 2)
    ask = pick(rng, ["Tu veux", "Veux-tu", "Préfères-tu", "Tu prends", "Voulez-vous"])
    return {"prompt": "%s %s ___ %s ?" % (ask, fr.GN(n1, "s", "indef").text, fr.GN(n2, "s", "indef").text),
            "options": _fixed(["car", "ou", "mais"], "ou")}


@register("fr_classes.conj_class")
def conj_class(rng, p):
    """« Dans « du pain et du beurre », « et » est… » préposition | conjonction | adverbe."""
    a, b = rng.sample(PARTITIVE, 2)
    word = pick(rng, ["et", "ou"])
    return {"prompt": "Dans « %s %s %s », « %s » est…" % (a, word, b, word),
            "options": _fixed(["préposition", "conjonction", "adverbe"], "conjonction")}


WORDS = {"cause": ["parce que", "car", "puisque"], "temps": ["quand", "lorsque", "pendant que"],
         "autre": ["mais", "ou", "et", "si", "donc"]}


@register("fr_classes.conj_word")
def conj_word(rng, p):
    """« Quel mot marque la cause ? » — one word of the relation, the others from elsewhere."""
    target = p.get("target", "cause")
    other = "temps" if target == "cause" else "cause"
    opts = [(pick(rng, WORDS[target]), True), (pick(rng, WORDS[other]), False), (pick(rng, WORDS["autre"]), False)]
    opts.sort(key=lambda o: o[0])
    return {"prompt": "Quel mot marque %s ?" % ("la cause" if target == "cause" else "le temps"), "options": opts}


@register("fr_classes.conj_meaning")
def conj_meaning(rng, p):
    """« « Je jouerai quand j'aurai fini. » « quand » marque… » la cause | le temps."""
    target = p.get("target", "temps")
    if target == "temps":
        word = pick(rng, WORDS["temps"])
        c1, c2 = _two_clauses(rng)
        text = sentence("%s %s %s" % (c1["text"], word, c2["text"]))
    else:
        word = pick(rng, WORDS["cause"])
        act, _w1, why, _w2 = pick(rng, BECAUSE)
        name, g = _person3(rng)
        why = _fill_because(why, g)
        joint = word
        if word in ("parce que", "puisque") and fr.starts_with_vowel(why):
            joint = word[:-1] + "'"
            text = "%s %s %s%s." % (name, act, joint, why)
        else:
            text = "%s %s %s %s." % (name, act, ", car" if word == "car" else word, why)
            text = text.replace(" , car", ", car")
    return {"prompt": "« %s » « %s » marque…" % (text, word),
            "options": _fixed(["la cause", "le temps"], "le temps" if target == "temps" else "la cause")}
