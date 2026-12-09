# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Generators of « Des phrases plus complexes » (task 136): find the sujet, the groupe verbe
and the complément de phrase in longer sentences.

Five sentence types:

* **T1** an expanded subject (Det + N + Adj, Det + N + de + GN, Det + N + qui + V…), a
  complément de phrase at the end (generated);
* **T2** a pronoun subject (on, quelqu'un, chacun, cela, ça, celui-ci…) (generated);
* **T3** an inverted subject, after the verb (« Dans la forêt vivait un vieil ours. ») (hand bank);
* **T4** one or two compléments de phrase at the start, then a long subject (generated);
* **T5** two clauses joined by et / mais / quand / parce que (hand bank).

The pools are small and every form is written out (no conjugation engine): a noun's four
determiners, an adjective's four forms, a verb's present and passé composé for « il » and
« ils », the participle with « être » agreed by rule. Every sentence is built from its groups,
so the answer and the wrong choices are those groups (never guessed from the text). The
compléments de phrase are only time, place and cause groups that move and erase cleanly, and
they are paired with verbs that take no place complement (« arriver à l'aréna » is a verb
complement: « arriver » only takes a time group). Synthetic names only."""
import csv
import os
import re

from .core import pick, register

DATA = os.path.join(os.path.dirname(__file__), "data")
NAMES = ["Léa", "Noah", "Zoé", "Samuel", "Emma", "Olivier", "Jasmine"]
PRONOUNS = ["il", "elle", "ils", "elles"]

HINT_SUJET = "Encadre avec « C'est… qui » : « C'est… qui %s ? » Le sujet, c'est tout le groupe, avec ses expansions."
HINT_INVERTED = "Ici, le sujet est placé après le verbe. Demande : « C'est… qui %s ? »"
HINT_GV = ("Le groupe verbe, c'est ce qu'on dit du sujet : le verbe conjugué et ses compléments, au complet. "
           "Le complément de phrase n'en fait pas partie.")
HINT_CP = ("Le complément de phrase peut s'effacer ou se déplacer, et on peut dire « et cela se passe » devant. "
           "Un complément du verbe, lui, ne bouge pas.")
HINT_PRONOUN = ("Trouve le sujet avec « C'est… qui », puis regarde son noyau : masculin ou féminin ? "
                "singulier ou pluriel ?")
HINT_CLAUSE = "Chaque verbe a son sujet. Demande : « C'est… qui %s ? »"

# ----------------------------------------------------------------------------- nouns
# (singular, plural, gender, category). Categories: kin (family, friends: « mon frère »),
# neighbour, kid, player, dog, cat, rabbit.
NOUNS = [
    ("frère", "frères", "m", "kin"), ("sœur", "sœurs", "f", "kin"), ("cousin", "cousins", "m", "kin"),
    ("cousine", "cousines", "f", "kin"), ("ami", "amis", "m", "kin"), ("amie", "amies", "f", "kin"),
    ("oncle", "oncles", "m", "kin"), ("tante", "tantes", "f", "kin"),
    ("voisin", "voisins", "m", "neighbour"), ("voisine", "voisines", "f", "neighbour"),
    ("garçon", "garçons", "m", "kid"), ("fille", "filles", "f", "kid"),
    ("joueur", "joueurs", "m", "player"), ("joueuse", "joueuses", "f", "player"),
    ("chien", "chiens", "m", "dog"), ("chienne", "chiennes", "f", "dog"), ("chiot", "chiots", "m", "dog"),
    ("chat", "chats", "m", "cat"), ("chatte", "chattes", "f", "cat"), ("lapin", "lapins", "m", "rabbit"),
]
ANIMALS = {"dog", "cat", "rabbit"}
PERSONS = {"kin", "neighbour", "kid", "player"}
NOUN = {n[0]: n for n in NOUNS}

# ----------------------------------------------------------------------------- adjectives
# (m. sing., f. sing., m. plur., f. plur., who): p = persons, a = animals
ADJECTIVES = [
    ("fatigué", "fatiguée", "fatigués", "fatiguées", "pa"), ("curieux", "curieuse", "curieux", "curieuses", "pa"),
    ("gourmand", "gourmande", "gourmands", "gourmandes", "pa"), ("content", "contente", "contents", "contentes", "p"),
    ("pressé", "pressée", "pressés", "pressées", "p"), ("sportif", "sportive", "sportifs", "sportives", "p"),
    ("timide", "timide", "timides", "timides", "pa"), ("patient", "patiente", "patients", "patientes", "p"),
    ("bruyant", "bruyante", "bruyants", "bruyantes", "pa"), ("affamé", "affamée", "affamés", "affamées", "pa"),
    ("joyeux", "joyeuse", "joyeux", "joyeuses", "pa"), ("inquiet", "inquiète", "inquiets", "inquiètes", "p"),
    ("courageux", "courageuse", "courageux", "courageuses", "pa"), ("espiègle", "espiègle", "espiègles", "espiègles", "pa"),
    ("blanc", "blanche", "blancs", "blanches", "a"), ("noir", "noire", "noirs", "noires", "a"),
    ("roux", "rousse", "roux", "rousses", "a"),
]

# ----------------------------------------------------------------------------- compléments du nom
# (« de » + GN as written, the GN alone): who owns or holds the head noun
OWNERS_PERSON = [
    ("de Léa", "Léa"), ("de Noah", "Noah"), ("de Zoé", "Zoé"), ("de Samuel", "Samuel"), ("d'Emma", "Emma"),
    ("d'Olivier", "Olivier"), ("de Jasmine", "Jasmine"), ("de mon meilleur ami", "mon meilleur ami"),
    ("de ma voisine", "ma voisine"), ("de mon oncle", "mon oncle"), ("de ma tante", "ma tante"),
    ("de mon cousin", "mon cousin"), ("de ma grand-mère", "ma grand-mère"),
]
OWNERS_TEAM = [
    ("de l'équipe", "l'équipe"), ("de notre équipe", "notre équipe"), ("de l'équipe adverse", "l'équipe adverse"),
    ("du club de hockey", "le club de hockey"), ("de l'école", "l'école"), ("des Canadiens", "les Canadiens"),
]
# a boy or a girl « de » someone is that person's son or daughter: grown-ups only
OWNERS_PARENT = [("de ma voisine", "ma voisine"), ("de mon oncle", "mon oncle"), ("de ma tante", "ma tante"),
                 ("du dépanneur", "le dépanneur"), ("de mon cousin", "mon cousin")]
OWNERS_PET = OWNERS_PERSON + [("du voisin", "le voisin"), ("des voisins", "les voisins"),
                              ("du dépanneur", "le dépanneur")]

# ----------------------------------------------------------------------------- relative clauses
# (singular subject, plural subject): « qui » + a verb agreeing with the head; no place or
# time group inside them (it would look like a complément de phrase of the sentence)
RELATIVES = {
    "person": [
        ("qui aime les dragons", "qui aiment les dragons"), ("qui joue au hockey", "qui jouent au hockey"),
        ("qui porte une tuque rouge", "qui portent une tuque rouge"), ("qui adore Minecraft", "qui adorent Minecraft"),
        ("qui collectionne les cartes de hockey", "qui collectionnent les cartes de hockey"),
        # the longer ones (the hand-written part of T1)
        ("qui a construit la plus haute tour de Lego", "qui ont construit la plus haute tour de Lego"),
        ("qui imprime des figurines en 3D", "qui impriment des figurines en 3D"),
        ("qui vend de la tire d'érable", "qui vendent de la tire d'érable"),
        ("qui a gagné le tournoi de Minecraft", "qui ont gagné le tournoi de Minecraft"),
    ],
    "dog": [("qui jappe toujours", "qui jappent toujours"), ("qui adore la neige", "qui adorent la neige")],
    "animal": [
        ("qui adore les câlins", "qui adorent les câlins"), ("qui a mangé mon sandwich", "qui ont mangé mon sandwich"),
        ("qui court partout", "qui courent partout"), ("qui a peur de l'aspirateur", "qui ont peur de l'aspirateur"),
    ],
}

# ----------------------------------------------------------------------------- compléments de phrase
# text → (meaning, part of it that is a GN or None, tenses p / pc)
CPS = {
    "ce matin": ("time", None, "p pc"), "ce soir": ("time", None, "p"), "hier soir": ("time", None, "pc"),
    "samedi dernier": ("time", None, "pc"), "chaque samedi": ("time", None, "p"), "le dimanche": ("time", None, "p"),
    "tous les soirs": ("time", None, "p"), "en hiver": ("time", None, "p"), "l'hiver dernier": ("time", None, "pc"),
    "après l'école": ("time", "l'école", "p pc"), "après le souper": ("time", "le souper", "p pc"),
    "après le match": ("time", "le match", "p pc"), "avant le match": ("time", "le match", "p pc"),
    "après l'entraînement": ("time", "l'entraînement", "p pc"), "après la tempête": ("time", "la tempête", "p pc"),
    "pendant la récréation": ("time", "la récréation", "p pc"),
    "pendant les vacances": ("time", "les vacances", "p pc"),
    "pendant la fin de semaine": ("time", "la fin de semaine", "p pc"),
    "à la fin de la journée": ("time", "la journée", "p pc"),
    "dans le salon": ("place", "le salon", "p pc"), "au sous-sol": ("place", None, "p pc"),
    "chez mon oncle": ("place", "mon oncle", "p pc"), "chez ma grand-mère": ("place", "ma grand-mère", "p pc"),
    "dans la cuisine": ("place", "la cuisine", "p pc"), "à la bibliothèque": ("place", "la bibliothèque", "p pc"),
    "dans le garage": ("place", "le garage", "p pc"), "au parc": ("place", None, "p pc"),
    "dans la cour": ("place", "la cour", "p pc"), "derrière la maison": ("place", "la maison", "p pc"),
    "au chalet": ("place", None, "p pc"), "à l'aréna": ("place", "l'aréna", "p pc"),
    "sur la patinoire": ("place", "la patinoire", "p pc"), "dans le vestiaire": ("place", "le vestiaire", "p pc"),
    "sur le quai": ("place", "le quai", "p pc"),
    "à cause de la tempête": ("cause", "la tempête", "p pc"), "à cause du froid": ("cause", None, "p pc"),
    "parce qu'il pleut": ("cause", None, "p"), "parce qu'il pleuvait": ("cause", None, "pc"),
    "parce qu'il fait beau": ("cause", None, "p"), "grâce au beau temps": ("cause", None, "p pc"),
    "parce qu'il a neigé": ("cause", None, "p pc"),
}
# the compléments de phrase that fit each kind of activity
CONTEXTS = {
    "home": ["dans le salon", "au sous-sol", "chez mon oncle", "chez ma grand-mère", "ce soir", "hier soir",
             "après l'école", "le dimanche", "pendant la fin de semaine", "à cause de la tempête",
             "parce qu'il pleut", "parce qu'il pleuvait"],
    "kitchen": ["dans la cuisine", "chez ma grand-mère", "chez mon oncle", "ce matin", "après l'école",
                "le dimanche", "samedi dernier", "à cause de la tempête", "parce qu'il pleut", "parce qu'il pleuvait"],
    "read": ["à la bibliothèque", "dans le salon", "au sous-sol", "tous les soirs", "après le souper", "hier soir",
             "pendant les vacances", "parce qu'il pleut", "parce qu'il pleuvait", "à cause du froid"],
    "workshop": ["dans le garage", "au sous-sol", "ce matin", "après l'école", "hier soir",
                 "pendant la fin de semaine", "samedi dernier"],
    "out": ["au parc", "dans la cour", "derrière la maison", "au chalet", "ce matin", "après l'école",
            "pendant les vacances", "parce qu'il fait beau", "grâce au beau temps"],
    "snow": ["au parc", "dans la cour", "derrière la maison", "au chalet", "en hiver", "l'hiver dernier",
             "pendant la récréation", "après la tempête", "parce qu'il a neigé"],
    "rink": ["à l'aréna", "sur la patinoire", "avant le match", "après le match", "samedi dernier",
             "chaque samedi", "ce soir", "hier soir"],
    "locker": ["dans le vestiaire", "après le match", "après l'entraînement", "samedi dernier"],
    "night": ["au chalet", "sur le quai", "ce soir", "hier soir", "pendant les vacances"],
    # verbs that take a place complement of their own (« arriver à… »): time groups only
    "time": ["ce matin", "hier soir", "après l'école", "après le souper", "à la fin de la journée",
             "pendant la fin de semaine", "samedi dernier", "chaque samedi", "tous les soirs"],
}

# ----------------------------------------------------------------------------- verbs
# (present il, present ils, passé composé il, passé composé ils, objects). An object is
# (core, expansion, context, who): the groupe verbe is « verb core expansion »; the core
# alone is the truncated groupe verbe. who: p = persons, or the animal categories.
VERBS = [
    ("répare", "réparent", "a réparé", "ont réparé",
     [("la chaîne", "du vélo", "workshop", "p"), ("le bras", "du robot", "workshop", "p"),
      ("la roue", "de la brouette", "workshop", "p")]),
    ("construit", "construisent", "a construit", "ont construit",
     [("un château", "de Lego", "home", "p"), ("une fusée", "en blocs Lego", "home", "p"),
      ("un fort", "de neige", "snow", "p")]),
    ("imprime", "impriment", "a imprimé", "ont imprimé",
     [("une figurine", "de dragon", "workshop", "p"), ("un porte-clés", "en forme de rondelle", "workshop", "p"),
      ("une pièce", "pour le robot", "workshop", "p")]),
    ("regarde", "regardent", "a regardé", "ont regardé",
     [("le match", "des Canadiens", "home", "p"), ("un film", "de pirates", "home", "p"),
      ("les étoiles", "filantes", "night", "p")]),
    ("prépare", "préparent", "a préparé", "ont préparé",
     [("un gâteau", "aux carottes", "kitchen", "p"), ("une soupe", "aux légumes", "kitchen", "p"),
      ("des biscuits", "au chocolat", "kitchen", "p")]),
    ("dessine", "dessinent", "a dessiné", "ont dessiné",
     [("une carte", "du village", "home", "p"), ("un dragon", "à trois têtes", "home", "p")]),
    ("lit", "lisent", "a lu", "ont lu",
     [("un roman", "d'aventures", "read", "p"), ("un livre", "sur les volcans", "read", "p")]),
    ("gagne", "gagnent", "a gagné", "ont gagné",
     [("la finale", "du tournoi", "rink", "p"), ("une médaille", "d'or", "rink", "p")]),
    ("range", "rangent", "a rangé", "ont rangé",
     [("les blocs", "de Lego", "home", "p"), ("l'équipement", "de hockey", "locker", "p")]),
    ("promène", "promènent", "a promené", "ont promené", [("le chien", "de la voisine", "out", "p")]),
    ("mange", "mangent", "a mangé", "ont mangé",
     [("une tranche", "de pizza", "kitchen", "p"), ("une crème glacée", "à la vanille", "out", "p"),
      ("les restes", "du souper", "kitchen", "dog cat"), ("une carotte", "croquante", "home", "rabbit")]),
    ("fait", "font", "a fait", "ont fait",
     [("un bonhomme", "de neige", "snow", "p"), ("un casse-tête", "de mille pièces", "home", "p")]),
    ("écrit", "écrivent", "a écrit", "ont écrit",
     [("une lettre", "au père Noël", "home", "p"), ("une histoire", "de fantômes", "read", "p")]),
    ("aiguise", "aiguisent", "a aiguisé", "ont aiguisé", [("les patins", "de l'équipe", "rink", "p")]),
    ("attrape", "attrapent", "a attrapé", "ont attrapé",
     [("la balle", "de tennis", "out", "dog"), ("le frisbee", "rouge", "out", "dog")]),
    ("cherche", "cherchent", "a cherché", "ont cherché",
     [("un os", "enterré", "snow", "dog"), ("la balle", "de laine", "home", "cat")]),
    ("renverse", "renversent", "a renversé", "ont renversé",
     [("le bol", "de croquettes", "home", "dog cat"), ("le verre", "de lait", "kitchen", "cat")]),
    ("ronge", "rongent", "a rongé", "ont rongé", [("le bâton", "de hockey", "home", "dog rabbit")]),
    ("poursuit", "poursuivent", "a poursuivi", "ont poursuivi",
     [("un écureuil", "gris", "out", "dog cat"), ("la queue", "du chat", "out", "dog")]),
]
# verbs with « être » in the passé composé (the participle agrees with the subject); no
# object, and time groups only (« arriver à l'aréna » would be a verb complement)
# (present il, present ils, participle, who: p persons / a animals, tenses)
ETRE_VERBS = [("arrive", "arrivent", "arrivé", "p", "p pc"), ("part", "partent", "parti", "p", "p pc"),
              ("rentre", "rentrent", "rentré", "pa", "p pc"), ("tombe", "tombent", "tombé", "pa", "pc")]

# ----------------------------------------------------------------------------- pronoun subjects (T2)
# (pronoun, present, passé composé or None, complement of the verb, contexts)
PRONOUN_FRAMES = [
    ("on", "joue", "a joué", "au hockey", ["rink"]),
    ("on", "regarde", "a regardé", "un film de pirates", ["home"]),
    ("on", "construit", "a construit", "un fort de neige", ["snow"]),
    ("on", "imprime", "a imprimé", "des pièces de robot", ["workshop"]),
    ("quelqu'un", "frappe", "a frappé", "à la porte", ["time"]),
    ("quelqu'un", "laisse", "a laissé", "la porte ouverte", ["time"]),
    ("quelqu'un", "a perdu", "a perdu", "une mitaine", ["snow"]),
    ("chacun", "range", "a rangé", "son équipement", ["locker"]),
    ("chacun", "prépare", "a préparé", "son sac", ["time"]),
    ("chacun", "apporte", "a apporté", "une collation", ["out"]),
    ("chacune", "choisit", "a choisi", "un livre", ["read"]),
    ("cela", "fait", "a fait", "beaucoup de bruit", ["workshop"]),
    ("ça", "sent", None, "le chocolat", ["kitchen"]),
    ("celui-ci", "mange", "a mangé", "toutes les carottes", ["kitchen"]),
    ("celle-ci", "gagne", "a gagné", "la course", ["out"]),
]


# ----------------------------------------------------------------------------- helpers
def cap(s):
    return s[:1].upper() + s[1:]


def low(s):
    """A group written inside the sentence: lower case, unless it starts with a name."""
    first = s.split(" ")[0]
    if first in NAMES or first in ("Papa", "Maman", "Grand-maman"):
        return s
    return s[:1].lower() + s[1:]


def starts_with_vowel(word):
    return word[:1].lower() in "aàâeéèêiîoôuy"


def determiner(kind, gender, number, word):
    """Determiner + noun, elided where French elides (l'ami, cet oncle, mon amie)."""
    vowel = starts_with_vowel(word)
    if kind == "def":
        det = "les" if number == "p" else ("l'" if vowel else ("le" if gender == "m" else "la"))
    elif kind == "poss":
        det = "mes" if number == "p" else ("mon" if vowel or gender == "m" else "ma")
    else:  # dem
        det = "ces" if number == "p" else (("cet" if vowel else "ce") if gender == "m" else "cette")
    return det + word if det.endswith("'") else "%s %s" % (det, word)


def adjective(adj, gender, number):
    return adj[{("m", "s"): 0, ("f", "s"): 1, ("m", "p"): 2, ("f", "p"): 3}[(gender, number)]]


def participle(pp, gender, number):
    return pp + ("e" if gender == "f" else "") + ("s" if number == "p" else "")


def pronoun_of(gender, number):
    return {("m", "s"): "il", ("f", "s"): "elle", ("m", "p"): "ils", ("f", "p"): "elles"}[(gender, number)]


def in_order(sentence, right, wrongs):
    """The choices in the order they appear in the sentence (the shorter first when two start
    at the same place); duplicates dropped."""
    labels = []
    for lb in [right] + list(wrongs):
        if lb and lb not in labels:
            labels.append(lb)
    labels.sort(key=lambda lb: (sentence.find(lb) if lb in sentence else 999, len(lb)))
    return [(lb, lb == right) for lb in labels]


def three(rng, right, candidates):
    """Three wrong choices drawn among ``candidates`` (distinct, never the right one), so the
    right one is not always the same size among the choices."""
    pool = []
    for c in candidates:
        if c and c != right and c not in pool:
            pool.append(c)
    return rng.sample(pool, 3) if len(pool) > 3 else pool


def first_word(text):
    return text.split(" ")[0]


# ----------------------------------------------------------------------------- subjects
def _animal(cat):
    return cat in ANIMALS


def subject(rng, form, head=None, number=None, kind=None):
    """An expanded subject: ``form`` adj | cdn | rel. Returns a dict: ``text`` (lower case),
    ``head`` (det + noun: the truncated GN), ``other`` (the complément du nom's GN alone, or
    None), ``gender``, ``number``, ``cat``."""
    if form == "rel":
        pool = [n for n in NOUNS if n[3] not in ("kin",) or n[0] in ("ami", "amie")]
    else:
        pool = NOUNS
    noun = NOUN[head] if head else pick(rng, pool)
    sing, plur, gender, cat = noun
    number = number or ("p" if rng.random() < 0.45 else "s")
    word = plur if number == "p" else sing
    other = None
    if form == "adj":
        if kind:
            det = kind
        elif cat == "kin":
            det = "poss"
        elif cat in ANIMALS or cat == "neighbour":
            det = pick(rng, ["def", "poss", "dem"])
        else:
            det = pick(rng, ["def", "dem"])
        who = "a" if _animal(cat) else "p"
        adj = pick(rng, [a for a in ADJECTIVES if who in a[4]])
        headtext = determiner(det, gender, number, word)
        text = "%s %s" % (headtext, adjective(adj, gender, number))
    elif form == "cdn":
        if cat == "player":
            owners = OWNERS_TEAM
        elif _animal(cat):
            owners = OWNERS_PET
        elif cat == "kid":
            owners = OWNERS_PARENT
        else:
            owners = OWNERS_PERSON
        owners = [o for o in owners if sing not in o[1]]  # not « le cousin de mon cousin »
        de, other = pick(rng, owners)
        headtext = determiner("def", gender, number, word)
        text = "%s %s" % (headtext, de)
    else:
        rels = RELATIVES["animal"] + (RELATIVES["dog"] if cat == "dog" else []) if _animal(cat) \
            else [r for r in RELATIVES["person"] if not (cat == "player" and "hockey" in r[0])]
        rel = pick(rng, rels)
        headtext = determiner(kind or pick(rng, ["def", "dem"]), gender, number, word)
        text = "%s %s" % (headtext, rel[1] if number == "p" else rel[0])
    return {"text": text, "head": headtext, "other": other, "gender": gender, "number": number, "cat": cat,
            "noun": sing}


def name_subject(rng):
    """A first name, or a family GN: « Léa », « la sœur de mon meilleur ami »."""
    if rng.random() < 0.5:
        name = pick(rng, NAMES)
        gender = "f" if name in ("Léa", "Zoé", "Emma", "Jasmine") else "m"
        return {"text": name, "head": None, "other": None, "gender": gender, "number": "s", "cat": "kin",
                "noun": None}
    return subject(rng, "cdn", head=pick(rng, ["sœur", "frère", "cousin", "cousine", "ami", "amie"]), number="s")


# ----------------------------------------------------------------------------- groupe verbe
def verb_group(rng, subj, tense, transitive=None):
    """A groupe verbe agreeing with ``subj``: dict ``text``, ``verb`` (the conjugated verb,
    auxiliary included), ``core`` (the verb and the core of its object: the truncated groupe
    verbe, or None), ``obj`` (the whole verb complement, or None), ``context``."""
    plural = subj["number"] == "p"
    who = subj["cat"] if _animal(subj["cat"]) else "p"
    frames = [(v, o) for v in VERBS for o in v[4] if who in o[3].split()]
    if transitive is False or (transitive is None and rng.random() < 0.2):
        p3s, p3p, pp, _who, _tenses = pick(rng, [
            e for e in ETRE_VERBS if ("a" if who != "p" else "p") in e[3] and tense in e[4].split()])
        if tense == "pc":
            verb = "%s %s" % ("sont" if plural else "est", participle(pp, subj["gender"], subj["number"]))
        else:
            verb = p3p if plural else p3s
        return {"text": verb, "verb": verb, "core": None, "obj": None, "context": "time"}
    v, (core, rest, ctx, _who) = pick(rng, frames)
    if tense == "pc":
        verb = v[3] if plural else v[2]
    else:
        verb = v[1] if plural else v[0]
    obj = "%s %s" % (core, rest)
    return {"text": "%s %s" % (verb, obj), "verb": verb, "core": "%s %s" % (verb, core), "obj": obj,
            "context": ctx}


def _main_verb(rng, s, tense, transitive):
    """A groupe verbe whose verb is not already in the subject's relative clause (« L'ami qui a
    gagné… a gagné… »)."""
    for _i in range(20):
        g = verb_group(rng, s, tense, transitive=transitive)
        if (" %s " % g["verb"].split(" ")[-1]) not in " %s " % s["text"]:
            return g
    return g


def cps_for(context, tense, meanings=("time", "place", "cause"), subj=None):
    """The compléments de phrase that fit ``context`` and ``tense`` (no cause for an animal:
    « parce qu'il pleut, le chat… » reads oddly)."""
    if subj and _animal(subj["cat"]):
        meanings = tuple(m for m in meanings if m != "cause")
    out = [c for c in CONTEXTS[context] if tense in CPS[c][2].split() and CPS[c][0] in meanings]
    if subj:  # not « Mon oncle… chez mon oncle »
        words = {subj["noun"], subj["other"]} - {None}
        out = [c for c in out if not any(w in c for w in words)] or out
    return out


# ----------------------------------------------------------------------------- T1 / T4 sentences
def t1_sentence(rng, form=None, head=None, number=None, tense=None, transitive=None):
    """T1: an expanded subject, its groupe verbe and a complément de phrase at the end."""
    form = form or pick(rng, ["adj", "cdn", "rel"])
    tense = tense or pick(rng, ["p", "pc"])
    s = subject(rng, form, head=head, number=number)
    g = _main_verb(rng, s, tense, transitive)
    cp = pick(rng, cps_for(g["context"], tense, subj=s))
    text = "%s %s %s." % (cap(s["text"]), g["text"], cp)
    return {"text": text, "subj": cap(s["text"]), "head": cap(s["head"]), "other": s["other"], "s": s,
            "g": g, "cps": [cp], "tense": tense, "form": form}


def t4_sentence(rng, two=None, transitive=None):
    """T4: one or two compléments de phrase at the start (time, then place), then a long
    subject and its groupe verbe: « Ce matin, au parc, Léa promène le chien de la voisine. »"""
    tense = pick(rng, ["p", "pc"])
    s = subject(rng, pick(rng, ["adj", "cdn", "rel"])) if rng.random() < 0.75 else name_subject(rng)
    g = _main_verb(rng, s, tense, transitive)
    two = (rng.random() < 0.4) if two is None else two
    if two and g["context"] != "time":
        cps = [pick(rng, cps_for(g["context"], tense, ("time",), subj=s)),
               pick(rng, cps_for(g["context"], tense, ("place",), subj=s))]
    else:
        cps = [pick(rng, cps_for(g["context"], tense, subj=s))]
    subj = low(s["text"])
    text = "%s, %s %s." % (", ".join([cap(cps[0])] + cps[1:]), subj, g["text"])
    return {"text": text, "subj": subj, "head": low(s["head"]) if s["head"] else None, "other": s["other"],
            "s": s, "g": g, "cps": [cap(cps[0])] + cps[1:], "raw_cps": cps, "tense": tense}


# ----------------------------------------------------------------------------- cards
def _sujet_card(rng, sent):
    """T1 « Le sujet » : three of the truncated GN, the subject with the start of the groupe
    verbe, the complément du nom's GN alone (Det + N + de + GN) or the complément de phrase,
    and the groupe verbe."""
    g, subj = sent["g"], sent["subj"]
    wrongs = three(rng, subj, [sent["head"], "%s %s" % (subj, first_word(g["text"])),
                               sent["other"] or sent["cps"][0], g["text"]])
    return {"prompt": "Le sujet : « %s »" % sent["text"], "options": in_order(sent["text"], subj, wrongs),
            "hint": HINT_SUJET % g["text"]}


@register("fr_syntaxe.cx_t1")
def cx_t1(rng, p):
    """T1 — an expanded subject (``subj`` adj | cdn | rel | any) and a complément de phrase at
    the end. ``ask`` sujet | gv | pronom."""
    ask = p.get("ask", "sujet")
    form = p.get("subj", "any")
    form = None if form == "any" else form
    if ask == "gv":
        sent = t1_sentence(rng, form, transitive=True)
        g = sent["g"]
        right = g["text"]
        wrongs = three(rng, right, [g["verb"], g["core"], "%s %s" % (g["text"], sent["cps"][0]), sent["cps"][0]])
        return {"prompt": "Le groupe verbe : « %s »" % sent["text"],
                "options": in_order(sent["text"], right, wrongs), "hint": HINT_GV}
    sent = t1_sentence(rng, form)
    if ask == "pronom":
        s = sent["s"]
        right = pronoun_of(s["gender"], s["number"])
        return {"prompt": "Quel pronom remplace le sujet ? « %s »" % sent["text"],
                "options": [(pr, pr == right) for pr in PRONOUNS], "hint": HINT_PRONOUN}
    return _sujet_card(rng, sent)


@register("fr_syntaxe.cx_t2")
def cx_t2(rng, p):
    """T2 — a pronoun subject (on, quelqu'un, chacun, cela, ça, celui-ci…), with a complément
    de phrase at the start or the end. ``ask`` sujet | cp."""
    ask = p.get("ask", "sujet")
    pron, pres, pc, comp, contexts = pick(rng, PRONOUN_FRAMES)
    tense = "pc" if pc and rng.random() < 0.4 else "p"
    verb = pc if tense == "pc" else pres
    context = pick(rng, contexts)
    meanings = ("time", "place", "cause") if pron == "on" else ("time", "place")
    cp = pick(rng, cps_for(context, tense, meanings))
    gv = "%s %s" % (verb, comp)
    start = rng.random() < 0.5
    if start:
        text = "%s, %s %s." % (cap(cp), pron, gv)
        shown_cp, shown_pron = cap(cp), pron
    else:
        text = "%s %s %s." % (cap(pron), gv, cp)
        shown_cp, shown_pron = cp, cap(pron)
    if ask == "cp":
        part = CPS[cp][1]
        wrongs = [shown_pron, comp, part or gv]
        return {"prompt": "Le complément de phrase : « %s »" % text, "options": in_order(text, shown_cp, wrongs),
                "hint": HINT_CP}
    wrongs = three(rng, shown_pron, [verb, gv, shown_cp, "%s %s" % (shown_pron, verb), comp])
    return {"prompt": "Le sujet : « %s »" % text, "options": in_order(text, shown_pron, wrongs),
            "hint": HINT_SUJET % gv}


@register("fr_syntaxe.cx_t4")
def cx_t4(rng, p):
    """T4 — one or two compléments de phrase at the start, then a long subject. ``ask``
    sujet | gv | cp."""
    ask = p.get("ask", "sujet")
    sent = t4_sentence(rng, transitive=True if ask in ("gv", "cp") else None)
    g, text = sent["g"], sent["text"]
    if ask == "gv":
        wrongs = three(rng, g["text"], [g["verb"], g["core"], sent["subj"], sent["cps"][-1],
                                        "%s %s" % (sent["subj"], g["text"])])
        return {"prompt": "Le groupe verbe : « %s »" % text, "options": in_order(text, g["text"], wrongs),
                "hint": HINT_GV}
    if ask == "cp":
        k = 0 if len(sent["cps"]) == 1 or rng.random() < 0.5 else 1
        right = sent["cps"][k]
        part = CPS[sent["raw_cps"][k]][1]
        wrongs = [sent["subj"], g["obj"], part or g["text"]]
        label = "Le complément de phrase" if len(sent["cps"]) == 1 else "Un complément de phrase"
        return {"prompt": "%s : « %s »" % (label, text), "options": in_order(text, right, wrongs), "hint": HINT_CP}
    subj = sent["subj"]
    wrongs = three(rng, subj, [sent["cps"][-1], "%s %s" % (subj, first_word(g["text"])), sent["head"], g["text"]])
    return {"prompt": "Le sujet : « %s »" % text, "options": in_order(text, subj, wrongs),
            "hint": HINT_SUJET % g["text"]}


# ----------------------------------------------------------------------------- the hand bank (T3, T5)
MARK = re.compile(r"\[(\w+)(?:=(\w+))?:([^\]]+)\]")


def parse_marked(marked, alt=0):
    """A marked sentence → (plain sentence, groups). A group ``[tag=pronoun:text]``: ``text``
    may hold alternatives ``a/b`` (``alt`` picks one) and an inner ``{…}`` part (the verb of a
    groupe verbe, the GN of a complément de phrase). Each group: dict ``text`` (as shown),
    ``inner`` (or None), ``pronoun`` (or None), ``alts`` (how many alternatives)."""
    groups = {}

    def repl(m):
        tag, pron, body = m.group(1), m.group(2), m.group(3)
        alts = body.split("/")
        chosen = alts[min(alt, len(alts) - 1)]
        inner = re.search(r"\{([^}]*)\}", chosen)
        text = chosen.replace("{", "").replace("}", "")
        groups[tag] = {"text": text, "inner": inner.group(1) if inner else None, "pronoun": pron,
                       "alts": len(alts)}
        return text
    return MARK.sub(repl, marked), groups


def bank():
    """The hand bank: a list of dicts ``type``, ``sentence``, ``marked``."""
    with open(os.path.join(DATA, "fr_syntaxe_complexe.csv"), encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter=";"))


BANK = bank()


def _bank_versions(kind):
    """Every (sentence, groups) of the bank's ``kind`` rows, one per alternative."""
    out = []
    for row in BANK:
        if row["type"] != kind:
            continue
        _text, groups = parse_marked(row["marked"])
        n = max(g["alts"] for g in groups.values())
        for alt in range(n):
            out.append(parse_marked(row["marked"], alt))
    return out


@register("fr_syntaxe.cx_t3")
def cx_t3(rng, p):
    """T3 — an inverted subject, after its verb (hand bank). ``ask`` sujet | cp."""
    text, g = pick(rng, _bank_versions("T3"))
    s, v, cp = g["s"]["text"], g["v"]["text"], g["cp"]["text"]
    if p.get("ask") == "cp":
        wrongs = [s, v, g["cp"]["inner"] or "%s %s" % (v, s)]
        return {"prompt": "Le complément de phrase : « %s »" % text, "options": in_order(text, cp, wrongs),
                "hint": HINT_CP}
    wrongs = [cp, v, "%s %s" % (v, s)]
    return {"prompt": "Le sujet : « %s »" % text, "options": in_order(text, s, wrongs), "hint": HINT_INVERTED % v}


def _clauses(pronoun_only=False):
    """Every (sentence, clause groups) of the T5 rows: one per clause (1 or 2)."""
    out = []
    for text, g in _bank_versions("T5"):
        for i, j in (("1", "2"), ("2", "1")):
            if pronoun_only and not g["s" + i]["pronoun"]:
                continue
            out.append((text, g["s" + i], g["g" + i], g["s" + j]))
    return out


def clause_verb(gv):
    return gv["inner"] or gv["text"]


@register("fr_syntaxe.cx_t5")
def cx_t5(rng, p):
    """T5 — two clauses (et, mais, quand, parce que); the prompt names one clause's verb.
    ``ask`` sujet | pronom (hand bank)."""
    if p.get("ask") == "pronom":
        text, s, gv, _other = pick(rng, _clauses(pronoun_only=True))
        verb = clause_verb(gv)
        return {"prompt": "Quel pronom remplace le sujet du verbe « %s » ? « %s »" % (verb, text),
                "options": [(pr, pr == s["pronoun"]) for pr in PRONOUNS], "hint": HINT_CLAUSE % verb}
    text, s, gv, other = pick(rng, _clauses())
    verb = clause_verb(gv)
    wrongs = [other["text"], "%s %s" % (s["text"], first_word(gv["text"])), gv["text"]]
    return {"prompt": "Le sujet du verbe « %s » : « %s »" % (verb, text),
            "options": in_order(text, s["text"], wrongs), "hint": HINT_CLAUSE % verb}
