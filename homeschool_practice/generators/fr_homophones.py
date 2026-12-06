# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Generators of the « Homophones » cards (task 135): « a » ou « à », « ce » ou « se ».
Sentence frames with slots; every frame keeps the card's use (« a » the verb avoir, « à »
the preposition; « ce » before a noun, « se » before a verb). The options are always
« a | à » (« ce | se », « Ce | Se » at the start), in that order."""
from . import fr
from .core import pick, register
from .fr_grammaire import NAMES, OBJ_NOT, any_verb, transitive_verbs, obj_group, sentence, subject, with_subj

NUMBERS = ["deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf", "dix", "onze", "douze"]
AGES = ["deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf", "dix", "onze", "douze", "treize",
        "quatorze", "quinze"]


def _a(answer, cap=False):
    labels = ["A", "À"] if cap else ["a", "à"]
    right = labels[0] if answer == "a" else labels[1]
    return [(lb, lb == right) for lb in labels]


def _subj3s(rng, cats=("person",)):
    """A third-person singular subject: a name, a noun group or il / elle."""
    r = rng.random()
    if r < 0.2:
        g = pick(rng, "mf")
        return {"text": fr.subject_pronoun(2, g), "head": "", "gender": g, "number": "s", "person": 2,
                "cats": {"person", "kid", "animate"}, "kind": "pronoun"}
    return subject(rng, set(cats), number="s", dets=("def", "poss1", "poss3"))


# ----------------------------------------------------------------------------- « a » ou « à »
EXPRESSIONS = ["faim", "soif", "froid", "chaud", "peur des orages", "sommeil", "raison", "hâte de partir",
               "besoin d'aide", "envie de jouer", "peur du noir", "mal au ventre"]
WHEN = ["", "", " ce matin", " ce soir", " aujourd'hui", " encore", " depuis hier"]
THERE = [("sur la table", ("fruit", "sweet", "school")), ("dans le jardin", ("bird", "plant", "small")),
         ("dans le parc", ("kid", "pet")), ("dans la boîte", ("toy", "school", "small")),
         ("dans le placard", ("clothing",)), ("sur la rue", ("vehicle",))]
PLACES = ["la plage", "l'école", "la bibliothèque", "l'hôpital", "la piscine", "la patinoire", "l'aréna",
          "la ferme", "l'épicerie", "la maison", "la montagne", "Montréal", "Québec", "Gaspé", "Sherbrooke",
          "Rimouski", "Trois-Rivières", "Ottawa"]
TIMES = ["midi", "minuit", "huit heures", "sept heures et demie", "trois heures", "neuf heures",
         "six heures et quart", "dix heures", "quatre heures", "une heure"]
TIMED = [("partir", "person"), ("arriver", "person"), ("dîner", "person"), ("souper", "person"),
         ("commencer", "event"), ("finir", "event")]
EVENTS = [("le film", "m"), ("le spectacle", "m"), ("le match", "m"), ("la partie", "f"), ("le cours", "m"),
          ("la récréation", "f"), ("la fête", "f")]
GAMES = ["cache-cache", "la marelle", "la tag", "la cachette", "la balle", "la poupée", "la chaise musicale",
         "la ringuette", "la pétanque", "la bataille navale"]
STRESSED = ["moi", "toi", "lui", "elle", "nous", "vous", "eux", "elles"]
TURN = ["jouer", "parler", "choisir", "lancer", "commencer", "compter", "répondre", "brasser les cartes"]
FAMILY = [n for n in ("sœur", "tante", "grand-mère", "cousine", "voisine", "amie", "oncle", "grand-père",
                      "cousin", "voisin", "ami", "frère", "enseignante")]
TALK = [("parler", ""), ("téléphoner", ""), ("écrire", " une lettre"), ("dire", " bonjour"),
        ("raconter", " une histoire"), ("montrer", " son dessin")]
# (gender, head, complement, predicates with {e} for the feminine)
COMPOUNDS = [
    ("m", "gâteau", "la vanille", ["est prêt", "sent très bon", "refroidit sur le comptoir"]),
    ("f", "tarte", "la citrouille", ["est prête", "sent très bon", "refroidit sur le comptoir"]),
    ("f", "crème glacée", "la fraise", ["fond au soleil", "est délicieuse"]),
    ("f", "soupe", "l'oignon", ["est chaude", "est prête", "sent très bon"]),
    ("m", "bateau", "voiles", ["glisse sur le lac", "flotte sur l'eau", "avance lentement"]),
    ("m", "bateau", "moteur", ["glisse sur le lac", "fait beaucoup de bruit", "avance vite"]),
    ("f", "brosse", "dents", ["est dans la salle de bain", "est neuve", "est bleue"]),
    ("m", "sac", "dos", ["est très lourd", "est sur la chaise", "est déjà prêt"]),
    ("f", "machine", "laver", ["fait du bruit", "est en panne", "tourne encore"]),
    ("f", "boîte", "lunch", ["est dans le sac", "est vide", "est sur le comptoir"]),
    ("f", "tasse", "café", ["est sur la table", "est vide", "est cassée"]),
    ("m", "moulin", "vent", ["tourne dans le champ", "est très vieux", "tourne lentement"]),
    ("f", "planche", "neige", ["est dans le garage", "est neuve", "glisse vite"]),
    ("f", "chaise", "roulettes", ["roule toute seule", "est dans le bureau", "est neuve"]),
    ("f", "canne", "pêche", ["est dans la chaloupe", "est cassée", "est très longue"]),
    ("m", "fer", "repasser", ["est chaud", "est rangé", "est sur la planche"]),
    ("m", "pot", "fleurs", ["est sur le balcon", "est tombé", "est plein de terre"]),
]


@register("fr_homophones.a")
def a_or_a(rng, p):
    """« Il ___ un vélo rouge. » — options « a | à ». ``kind``: avoir_obj | avoir_expr | age |
    aux (passé composé) | il_y_a | place | time | game | turn (c'est à toi) | talk (parler à) |
    noun (un bateau à voiles)."""
    kind = p.get("kind", "avoir_obj").replace(" ", "_")
    if kind == "avoir_obj":
        s = _subj3s(rng)
        v = fr.Verb({"inf": "avoir", "group": "irr", "stem": "", "aux": "avoir", "subj": "",
                     "obj": "toy|clothing|pet|vehicle|small|school|container", "tags": ""}, {})
        o = obj_group(rng, v, s, adj_chance=0.5, dets=["indef"])
        return {"prompt": sentence("%s ___ %s" % (s["text"], o.text)), "options": _a("a")}
    if kind == "avoir_expr":
        s = _subj3s(rng)
        return {"prompt": sentence("%s ___ %s%s" % (s["text"], pick(rng, EXPRESSIONS), pick(rng, WHEN))),
                "options": _a("a")}
    if kind == "age":
        s = subject(rng, {"kid"}, number="s", dets=("poss1", "poss3"))
        return {"prompt": sentence("%s ___ %s ans" % (s["text"], pick(rng, AGES))), "options": _a("a")}
    if kind == "aux":
        s = _subj3s(rng)
        verbs = [v for v in transitive_verbs(s) if v.inf not in ("attendre", "entendre", "voir")]
        v = pick(rng, verbs)
        o = obj_group(rng, v, s, adj_chance=0.2, dets=["def", "poss3", "indef"])
        return {"prompt": sentence("%s ___ %s %s" % (s["text"], v.pp, o.text)), "options": _a("a")}
    if kind == "il_y_a":
        where, cats = pick(rng, THERE)
        noun = pick(rng, fr.nouns_in(*cats))
        return {"prompt": sentence("Il y ___ %s %s %s" % (pick(rng, NUMBERS), noun.plur, where)), "options": _a("a")}
    if kind == "place":
        s = subject(rng, {"person"}, pronoun=rng.random() < 0.5)
        v = fr.verb(pick(rng, ["aller", "aller", "arriver", "partir"]))
        form = fr.conjugate(v, "present", s["person"])
        return {"prompt": sentence("%s ___ %s" % (with_subj(s, form), pick(rng, PLACES))), "options": _a("à")}
    if kind == "time":
        inf, who = pick(rng, TIMED)
        if who == "event":
            ev, _g = pick(rng, EVENTS)
            form = fr.conjugate(any_verb(inf), "present", 2)
            text = "%s %s ___ %s" % (ev, form, pick(rng, TIMES))
        else:
            s = subject(rng, {"person"}, pronoun=rng.random() < 0.6)
            text = "%s ___ %s" % (with_subj(s, fr.conjugate(any_verb(inf), "present", s["person"])), pick(rng, TIMES))
        return {"prompt": sentence(text), "options": _a("à")}
    if kind == "game":
        s = subject(rng, {"kid"}, pronoun=rng.random() < 0.5)
        form = fr.conjugate(fr.verb("jouer"), "present", s["person"])
        return {"prompt": sentence("%s ___ %s" % (with_subj(s, form), pick(rng, GAMES))), "options": _a("à")}
    if kind == "turn":
        return {"prompt": sentence("C'est ___ %s de %s" % (pick(rng, STRESSED), pick(rng, TURN))), "options": _a("à")}
    if kind == "talk":
        s = subject(rng, {"person"}, pronoun=rng.random() < 0.4, number="s" if rng.random() < 0.7 else None)
        inf, rest = pick(rng, TALK)
        form = fr.conjugate(any_verb(inf), "present", s["person"])
        if rng.random() < 0.35:
            name = pick(rng, [n for n, _g in NAMES if n != s["head"]])
            to = name
        else:
            n = fr.noun(pick(rng, FAMILY))
            to = fr.GN(n, "s", "poss%d" % (s["person"] + 1)).text
        if rest == " son dessin":
            rest = " %s dessin" % fr.determiner("poss%d" % (s["person"] + 1), "m", "s", "d")
        return {"prompt": sentence("%s%s ___ %s" % (with_subj(s, form), rest, to)), "options": _a("à")}
    if kind == "noun":
        g, head, compl, preds = pick(rng, COMPOUNDS)
        det = pick(rng, ["def", "poss1", "poss3", "dem", "indef"])
        d = fr.determiner(det, g, "s", head)
        return {"prompt": sentence("%s ___ %s %s" % (fr.join_det(d, head), compl, pick(rng, preds))),
                "options": _a("à")}
    raise ValueError(kind)


# ----------------------------------------------------------------------------- « ce » ou « se »
# pronominal verbs: (infinitive, who, complements); « {seul} » agrees with the subject
PRONOMINAL = [
    ("cacher", "person pet", ["sous le lit", "derrière l'arbre", "dans le placard", "sous la table"]),
    ("laver", "person", ["les mains", "le visage", "les cheveux"]),
    ("lever", "person", ["tôt", "à sept heures", "en retard"]),
    ("coucher", "person", ["tôt", "après le souper", "à huit heures"]),
    ("poser", "bird", ["sur le fil", "sur la branche", "sur le toit"]),
    ("tromper", "person", ["de chemin", "de réponse", "de porte"]),
    ("brosser", "person", ["les dents", "les cheveux"]),
    ("promener", "person", ["dans le parc", "au bord du lac", "dans la forêt"]),
    ("reposer", "person pet", ["sur le divan", "après le match", "à l'ombre"]),
    ("baigner", "person", ["dans le lac", "dans la piscine", "dans la rivière"]),
    ("dépêcher", "person", ["pour attraper l'autobus", "pour arriver à l'heure"]),
    ("préparer", "person", ["pour l'école", "pour le spectacle", "pour la course"]),
    ("réveiller", "person pet", ["tôt", "à six heures", "en sursaut"]),
    ("balancer", "kid", ["dans le parc", "sur la galerie"]),
    ("déguiser", "kid", ["en pirate", "en dragon", "en astronaute"]),
]
CE_STARTS = ["matin", "soir", "midi", "samedi", "dimanche", "lundi", "printemps", "week-end", "après-midi", "hiver"]
WEATHER = ["il pleut", "il neige", "il fait froid", "il fait beau", "il vente", "il fait chaud"]


def _ce(answer, cap):
    labels = ["Ce", "Se"] if cap else ["ce", "se"]
    right = labels[0] if answer == "ce" else labels[1]
    return [(lb, lb == right) for lb in labels]


@register("fr_homophones.ce")
def ce_or_se(rng, p):
    """« Le chien ___ cache sous le lit. » — options « ce | se » (« Ce | Se » at the start).
    ``kind``: se_verb | ce_obj (verb + ce + noun) | ce_start (« Ce garçon court vite. ») |
    ce_time (« Ce matin, il pleut. ») | ce_look (« Regarde ce château ! »)."""
    kind = p.get("kind", "se_verb").replace(" ", "_")
    if kind == "se_verb":
        inf, who, comps = pick(rng, PRONOMINAL)
        s = subject(rng, set(who.split()), pronoun=False, dets=("def", "poss1", "poss3", "def"))
        if rng.random() < 0.2 and "person" in who:
            g = pick(rng, "mf")
            person = pick(rng, [2, 5])
            s = {"text": fr.subject_pronoun(person, g), "person": person, "gender": g}
        form = fr.conjugate(any_verb(inf), "present", s["person"])
        return {"prompt": sentence("%s ___ %s %s" % (s["text"], form, pick(rng, comps))), "options": _ce("se", False)}
    masc = [n for n in fr.nouns() if n.gender == "m" and not n.elide and not n.cats & {"body", "abstract", "family"}]
    if kind == "ce_obj":
        s = subject(rng, {"person"}, pronoun=rng.random() < 0.6, persons=[0, 1, 2, 3, 4, 5])
        for _t in range(50):
            v = pick(rng, transitive_verbs(s))
            nouns = [n for n in masc if n.cats & v.obj and (v.inf, n.sing) not in OBJ_NOT]
            if nouns:
                break
        n = pick(rng, nouns)
        form = fr.conjugate(v, "present", s["person"])
        return {"prompt": sentence("%s ___ %s" % (with_subj(s, form), n.sing)), "options": _ce("ce", False)}
    if kind == "ce_look":
        verb = pick(rng, [("Regarde", ("animal", "vehicle", "building", "plant", "toy")),
                          ("Écoute", ("bird", "kid")), ("Goûte", ("food",)), ("Range", ("toy", "school")),
                          ("Prends", ("object", "food"))])
        n = pick(rng, [x for x in masc if x.cats & set(verb[1])])
        return {"prompt": sentence("%s ___ %s" % (verb[0], n.sing), " !"), "options": _ce("ce", False)}
    if kind == "ce_start":
        from .fr_grammaire import _fits
        n = pick(rng, [x for x in masc if not x.cats & {"weather"} and any(_fits(a, x) for a in fr.adjectives())])
        if rng.random() < 0.5:
            adj = pick(rng, [a for a in fr.adjectives() if _fits(a, n)])
            pred = "est %s%s" % ("" if adj.ms in ("génial", "spécial") else pick(rng, ["", "très ", "trop ", "vraiment "]),
                                 adj.ms)
        else:
            s = {"text": "ce " + n.sing, "person": 2, "gender": "m", "number": "s",
                 "cats": fr.subject_cats(n), "head": n.sing}
            from .fr_grammaire import clause
            if not (s["cats"] & {"person", "pet", "bird"}):
                adj = pick(rng, [a for a in fr.adjectives() if _fits(a, n)])
                pred = "est %s" % adj.ms
            else:
                c = clause(rng, subj=s)
                pred = c["text"][len(s["text"]) + 1:]
        return {"prompt": sentence("___ %s %s" % (n.sing, pred)), "options": _ce("ce", True)}
    if kind == "ce_time":
        start = pick(rng, CE_STARTS)
        if rng.random() < 0.4:
            rest = pick(rng, WEATHER)
        else:
            from .fr_grammaire import clause
            rest = clause(rng)["text"]
        return {"prompt": sentence("___ %s, %s" % (start, rest)), "options": _ce("ce", True)}
    raise ValueError(kind)
