# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Generators of the « Accords » cards (task 135): the verb and its subject (pronoun,
noun group, coordinated subjects), the past participle with « être », the adjective
attribute, an adjective for several nouns and the names of peoples.

Every form comes from the tables of ``fr`` (conjugation, adjective forms, participle
agreement); the wrong choices are real wrong forms (another person, another agreement).
Choices are returned in a stable (alphabetical) order: the screen shuffles them."""
from . import fr
from .core import pick, register

NAMES_F = ["Léa", "Zoé", "Emma", "Jasmine", "Julie"]
NAMES_M = ["Noah", "Samuel", "Olivier"]
PRON_STRESSED = {0: "moi", 1: "toi", 3: "nous", 4: "vous", 5: "eux"}
PERSON_CATS = {"person", "kid", "adult", "animate"}


# ----------------------------------------------------------------------------- helpers
def opts(right, wrongs, n=3, order=None):
    """``right`` + the first distinct ``wrongs`` (never the right one, never empty), at most
    ``n`` options, alphabetical (or ``order``)."""
    labels = [right]
    for w in wrongs:
        if len(labels) >= n:
            break
        if w and w not in labels:
            labels.append(w)
    if order:
        labels.sort(key=lambda lb: order.index(lb) if lb in order else len(order))
    else:
        labels.sort(key=lambda lb: (lb.lower(), lb))
    return [(lb, lb == right) for lb in labels]


def mk(inf, group="er", stem="", aux="avoir", irr=None):
    """A verb outside the shared word list (conjugated by the same tables)."""
    row = {"inf": inf, "group": group, "stem": stem, "aux": aux, "subj": "", "obj": "", "tags": ""}
    return fr.Verb(row, {inf: irr} if irr else {})


PARAITRE = mk("paraître", "irr", irr={
    "present": ["parais", "parais", "paraît", "paraissons", "paraissez", "paraissent"], "futur": "paraîtr",
    "subj": ["paraisse", "paraisses", "paraisse", "paraissions", "paraissiez", "paraissent"], "pp": "paru"})
LOCAL = {
    "paraître": PARAITRE,
    "inquiéter": mk("inquiéter", stem="e_aigu"),
    "déranger": mk("déranger", stem="g"),
    "rentrer": mk("rentrer", aux="être"),
    "applaudir": mk("applaudir", "ir"),
    "encourager": mk("encourager", stem="g"),
}


def V(inf):
    """A verb of the shared list, else a local one, else a regular -er verb."""
    if inf in LOCAL:
        return LOCAL[inf]
    try:
        return fr.verb(inf)
    except StopIteration:
        return mk(inf)


def person_forms(v, tense="present"):
    return [fr.conjugate(v, tense, p) for p in range(6)]


# objects a verb takes, where the shared frame is too broad for a sensible sentence
OBJ = {
    "faire": ("sweet", "dish"), "préparer": ("sweet", "dish"), "réparer": ("vehicle",),
    "construire": ("building",), "jeter": ("small", "ball"), "lever": ("ball",),
    "préférer": ("fruit", "sweet"), "essuyer": ("container",), "regarder": ("animal", "vehicle", "plant"),
    "porter": ("clothing",), "tenir": ("ball",), "vendre": ("vehicle", "fruit"),
    "laver": ("clothing", "vehicle"), "chercher": ("clothing", "toy", "school"), "trouver": ("clothing", "toy", "school"),
    "ramasser": ("toy", "school", "ball"), "oublier": ("clothing", "school"), "apporter": ("sweet", "toy"),
    "acheter": ("food", "clothing"), "goûter": ("sweet", "dish", "fruit"), "manger": ("fruit", "sweet", "dish"),
    "rendre": ("school", "toy"), "perdre": ("clothing", "school", "toy"), "voir": ("animal", "vehicle", "building"),
    "entendre": ("animal", "vehicle"), "attendre": ("vehicle",), "choisir": ("clothing", "toy", "fruit"),
    "prendre": ("school", "fruit", "toy", "clothing"), "dessiner": ("animal", "plant", "vehicle", "building"),
    "écouter": ("person",), "finir": ("sweet", "dish", "read"), "ranger": ("clothing", "toy", "school", "room"), "aider": ("person",), "appeler": ("person", "pet"), "nettoyer": ("room", "vehicle"),
}
INTRANS_TAILS = {
    "nager": ["dans le lac", "le matin", "vite"],
    "plonger": ["dans le lac", "dans la piscine"],
    "jouer": ["dehors", "au parc", "dans le jardin", "au soccer", "au hockey"],
    "chanter": ["fort", "le matin", "dans la chorale"],
    "danser": ["au festival", "dans le salon", "tous les samedis"],
    "marcher": ["vers l'école", "dans la forêt", "lentement"],
    "sauter": ["dans les flaques", "très haut", "sur le trampoline"],
    "travailler": ["tard", "au dépanneur", "à la bibliothèque"],
    "patiner": ["sur le lac", "le samedi", "à l'aréna"],
    "rêver": ["la nuit", "souvent"],
    "crier": ["fort", "dans la cour"],
    "arriver": ["tôt", "à l'école", "au chalet", "à l'heure"],
    "rester": ["à la maison", "au chalet", "dans la cuisine"],
    "tomber": ["dans la neige", "sur la glace"],
    "entrer": ["dans la maison", "dans la classe"],
    "monter": ["dans l'autobus", "au deuxième étage"],
    "grandir": ["vite", "chaque année"],
    "répondre": ["à la question", "vite", "poliment"],
    "descendre": ["au sous-sol", "de l'autobus"],
    "venir": ["ce soir", "à la fête", "au parc"],
    "partir": ["tôt", "en voyage", "au chalet", "ce soir"],
    "sortir": ["dehors", "de la classe"],
    "dormir": ["tard", "au soleil", "au chalet"],
    "courir": ["vite", "dans le parc", "partout"],
    "boire": ["de l'eau", "du lait", "du jus"],
    "aller": ["au parc", "à l'école", "au dépanneur", "au chalet", "à la piscine"],
}
SKIP = {"commencer", "répéter", "préférer", "rougir", "lever", "jeter", "essuyer", "remplir", "bâtir", "ouvrir",
        "appeler", "entendre", "attendre", "vendre", "regarder", "aider", "écouter", "voir", "dessiner"}
FAMILY = ["frère", "sœur", "cousin", "cousine", "tante", "oncle", "grand-mère", "grand-père", "ami", "amie",
          "voisin", "voisine"]
TRADES = ["facteur", "pilote", "boulanger", "professeur", "enseignante", "musicienne", "joueur", "joueuse"]
PETS = ["chien", "chat", "chatte", "lapin", "cheval", "jument", "tortue"]


def people(rng, number, gender=None, kinds=("family", "trade"), avoid=(), dets=None):
    """A person (or pet) noun group that reads naturally: (gn, noun). Family words take a
    possessive (ma sœur, nos voisins), trades the article (le facteur), pets either."""
    pool = []
    if "family" in kinds:
        pool += [(w, ["poss1", "poss3", "poss2"]) for w in FAMILY]
    if "trade" in kinds:
        pool += [(w, ["def"]) for w in TRADES]
    if "pet" in kinds:
        pool += [(w, ["poss1", "poss3", "def"]) for w in PETS]
    pool = [(fr.noun(w), d) for w, d in pool if w not in avoid]
    if gender:
        pool = [(n, d) for n, d in pool if n.gender == gender]
    n, d = pick(rng, pool)
    return fr.GN(n, number, pick(rng, dets or d)), n


def obj_cats(v):
    return OBJ.get(v.inf, tuple(v.obj))


FREE_OBJ = {"clothing", "school", "toy", "ball", "read", "write", "small", "container"}


def predicate(rng, v, person):
    """What follows the verb: an object noun group (possessive of the subject's person for
    things one owns) for a verb that takes one, else a place / time / manner complement."""
    if v.transitive:
        n = pick(rng, fr.nouns_in(*obj_cats(v)))
        if n.cats & FREE_OBJ:
            dets, number = ["def", "indef", "poss%d" % (person + 1)], "p" if rng.random() < 0.35 else "s"
        elif n.cats & {"food"}:
            dets, number = ["def", "indef"], "p" if rng.random() < 0.35 else "s"
        elif n.cats & {"room", "building", "vehicle"}:
            dets, number = ["def"], "s"
        else:
            dets, number = ["def", "indef"], "s"
        return fr.GN(n, number, pick(rng, dets)).text
    return pick(rng, INTRANS_TAILS[v.inf])


def verbs_for_subject(cats, transitive=None):
    out = [v for v in fr.verbs_for(set(cats), transitive) if v.inf not in SKIP]
    return [v for v in out if v.transitive or v.inf in INTRANS_TAILS]


def name(rng, gender=None):
    g = gender or pick(rng, "mf")
    return pick(rng, NAMES_F if g == "f" else NAMES_M), g


def sentence(*parts, end="."):
    return fr.capitalize(fr.clean(" ".join(p for p in parts if p))) + end


def other_number(n):
    return "s" if n == "p" else "p"


def agreement_wrongs(forms_by, g, n):
    """Wrong agreements in the order a learner confuses them: same number other gender,
    other number same gender, then the last one. ``forms_by(g, n)``."""
    og = "m" if g == "f" else "f"
    return [forms_by(og, n), forms_by(g, other_number(n)), forms_by(og, other_number(n))]


# ----------------------------------------------------------------------------- vsp: pronoun subjects
COD_VERBS = {  # verb: what follows it
    "chercher": ["partout", "au parc", "après l'école"], "regarder": ["souvent", "de loin"],
    "visiter": ["souvent", "chaque été", "le dimanche"], "aider": ["souvent", "tous les jours", "après l'école"],
    "écouter": ["attentivement", "toujours"], "appeler": ["ce soir", "le dimanche", "souvent"],
    "attendre": ["au parc", "devant l'école", "après la classe"], "inviter": ["à la fête", "au chalet", "souvent"],
    "réveiller": ["tôt", "le matin"], "saluer": ["de loin", "chaque matin"],
    "surveiller": ["au parc", "pendant la récréation"], "remercier": ["souvent", "pour le cadeau"],
    "consoler": ["doucement", "souvent"], "voir": ["souvent", "au parc"],
    "accompagner": ["à l'école", "au parc", "chez le dentiste"], "rencontrer": ["au parc", "à la bibliothèque"],
    "encourager": ["pendant le match", "toujours"], "retrouver": ["au parc", "après l'école"],
    "applaudir": ["à la fin du spectacle", "très fort"], "connaître": ["depuis longtemps", "bien"],
}
COI_VERBS = {  # verb: what is given / told
    "raconter": ["une histoire", "une blague", "un secret"], "prêter": ["un crayon", "un vélo", "des patins"],
    "donner": ["un livre", "un biscuit", "un conseil"], "montrer": ["une photo", "le chemin", "un dessin"],
    "écrire": ["une lettre", "un message", "une carte"], "lire": ["une histoire", "un poème"],
    "apporter": ["un gâteau", "des fleurs", "un cadeau"], "poser": ["une question", "une devinette"],
    "téléphoner": ["souvent", "le dimanche", "ce soir"], "parler": ["souvent", "doucement", "tous les jours"],
    "chanter": ["une chanson", "une berceuse"],
}
OBJ_PERSON = {"me": 0, "te": 1, "le": 2, "la": 2, "lui": 2, "nous": 3, "vous": 4, "les": 5, "leur": 5}
COD_PRON = ["me", "te", "le", "la", "nous", "vous", "les"]
COI_PRON = ["me", "te", "lui", "nous", "vous", "leur"]


def elide_obj(pron, form):
    if pron in ("me", "te", "le", "la") and fr.starts_with_vowel(form):
        return pron[0] + "'"
    return pron


def blank_after(text):
    """« Je t' » + blank → « Je t'___ »; else « Je les ___ »."""
    return text + ("___" if text.endswith("'") else " ___")


@register("fr_accords.vsp_screen")
def vsp_screen(rng, p):
    """« Nous les ___ souvent. »: a pronoun between the subject and the verb."""
    person = int(p.get("p", 3))
    tense = p.get("tense", "present")
    table, prons = (COD_VERBS, COD_PRON) if p.get("kind", "cod") == "cod" else (COI_VERBS, COI_PRON)
    obj = p.get("obj")
    if not obj or OBJ_PERSON[obj] == person:
        obj = pick(rng, [o for o in prons if OBJ_PERSON[o] != person])
    inf = pick(rng, sorted(table))
    v = V(inf)
    subj = fr.subject_pronoun(person, pick(rng, "mf"))
    forms = person_forms(v, tense)
    right = forms[person]
    tail = pick(rng, table[inf])
    if tense == "futur":
        tail = pick(rng, ["demain", "ce soir", "la semaine prochaine", tail])
    lead = blank_after("%s %s" % (fr.capitalize(subj), elide_obj(obj, right)))
    others = [forms[q] for q in (5, 2, 3, 4, 1) if q != person]
    return {"prompt": sentence(lead, tail), "options": opts(right, [forms[OBJ_PERSON[obj]]] + others),
            "hint": "Le sujet est « %s », pas « %s »." % (subj, obj)}


INVERSION = [  # question word, verb, what follows the pronoun
    ("Où", "ranger", "{poss} tuque"), ("Où", "ranger", "{poss} patins"), ("Où", "mettre", "{poss} bottes"),
    ("Où", "cacher", "{poss} bonbons"), ("Quand", "finir", "{poss} devoirs"), ("Pourquoi", "partir", "si tôt"),
    ("Pourquoi", "rire", "si fort"), ("Pourquoi", "courir", "si vite"), ("À quelle heure", "manger", ""),
    ("À quelle heure", "partir", ""), ("À quelle heure", "arriver", ""), ("Que", "vouloir", "boire"),
    ("Que", "vouloir", "manger"), ("Que", "pouvoir", "faire"), ("Comment", "aller", ""), ("Quand", "venir", ""),
    ("Quand", "revenir", ""), ("Avec qui", "jouer", ""), ("Où", "aller", "ce soir"), ("Que", "faire", "ce soir"),
    ("Pourquoi", "crier", "si fort"), ("Où", "dormir", "ce soir"), ("Que", "lire", "ce soir"),
]
POSS_NOUNS = {"tuque": ("f", "s"), "patins": ("m", "p"), "bottes": ("f", "p"), "bonbons": ("m", "p"),
              "devoirs": ("m", "p")}


def poss(person, gender, number):
    return fr.determiner("poss%d" % (person + 1), gender, number, "b")


@register("fr_accords.vsp_inversion")
def vsp_inversion(rng, p):
    """« Que ___-vous boire ? »: the subject pronoun after the verb."""
    person = int(p.get("p", 4))
    q, inf, rest = pick(rng, INVERSION)
    v = V(inf)
    pron = fr.subject_pronoun(person, pick(rng, "mf"))
    if "{poss}" in rest:
        word = rest.split()[-1]
        rest = "%s %s" % (poss(person, *POSS_NOUNS[word]), word)
    forms = person_forms(v)
    right = forms[person]
    wrongs = [forms[k] for k in (2, 3, 4, 5, 1) if k != person]
    rng.shuffle(wrongs)
    return {"prompt": fr.clean("%s ___-%s %s" % (q, pron, rest)) + " ?", "options": opts(right, wrongs),
            "hint": "Le sujet « %s » est placé après le verbe." % pron}


CELA_COI = [("faire", "plaisir"), ("faire", "peur"), ("faire", "du bien"), ("faire", "rire")]
CELA_COD = ["déranger", "amuser", "étonner", "intéresser", "inquiéter"]


@register("fr_accords.vsp_indef")
def vsp_indef(rng, p):
    """« Cela me ___ plaisir. », « Chacun ___ son sac. », « Personne ne ___ la réponse. »:
    a singular pronoun subject, like « il »."""
    kind = p.get("subj", "cela")
    if kind == "cela":
        subj = pick(rng, ["Cela", "Ça"])
        if rng.random() < 0.5:
            (inf, tail), obj = pick(rng, CELA_COI), pick(rng, COI_PRON)
        else:
            inf, tail, obj = pick(rng, CELA_COD), pick(rng, ["", "beaucoup"]), pick(rng, COD_PRON)
        v = V(inf)
        forms = person_forms(v)
        body = sentence(blank_after("%s %s" % (subj, elide_obj(obj, forms[2]))), tail)
        hint = "« %s » est singulier, comme « il »." % subj
    elif kind == "chacun":
        subj = pick(rng, ["Chacun", "Chacune", "Tout le monde"])
        v = pick(rng, [x for x in verbs_for_subject(PERSON_CATS, transitive=True) if x.inf in OBJ
                       and not set(obj_cats(x)) & {"person", "animal", "vehicle", "building"}])
        n = pick(rng, fr.nouns_in(*obj_cats(v)))
        obj = fr.GN(n, "s", "poss3" if subj != "Tout le monde" else "def").text
        forms = person_forms(v)
        body = sentence(subj, "___", obj)
        hint = "« %s » est singulier, comme « il »." % subj
    else:
        if rng.random() < 0.3:
            v, obj = V("savoir"), pick(rng, ["la réponse", "le chemin", "la date", "le secret"])
        else:
            v = pick(rng, [V(i) for i in ("trouver", "voir", "entendre", "chercher", "ramasser", "prendre")])
            obj = fr.GN(pick(rng, fr.nouns_in(*obj_cats(v))), "p" if rng.random() < 0.4 else "s", "def").text
        forms = person_forms(v)
        body = sentence("Personne ne ___", obj)
        hint = "« Personne » est singulier, comme « il »."
    return {"prompt": body, "options": opts(forms[2], [forms[5], forms[1], forms[4], forms[0]]), "hint": hint}


@register("fr_accords.vsp_cest")
def vsp_cest(rng, p):
    """« C'est moi qui ___ la vaisselle. »: the verb takes the person of « moi »."""
    person = int(p.get("p", 0))
    stressed = PRON_STRESSED[person]
    lead = "Ce sont" if person == 5 else "C'est"
    v = pick(rng, verbs_for_subject(PERSON_CATS, transitive=True))
    obj = predicate(rng, v, person)
    plain = fr.subject_pronoun(person)
    if p.get("aux"):
        forms = person_forms(fr.verb("avoir"))
        body, end = "%s %s qui ___ %s %s" % (lead, stressed, v.pp, obj), pick(rng, [" !", "."])
    else:
        forms = person_forms(v)
        body, end = "%s %s qui ___ %s" % (lead, stressed, obj), "."
    right = forms[person]
    return {"prompt": fr.clean(body) + end, "options": opts(right, [forms[2], forms[5], forms[3], forms[1]]),
            "hint": "« qui » remplace « %s » : pense « %s »." % (stressed, fr.with_subject(plain, right))}


# ----------------------------------------------------------------------------- vsg: noun-group subjects
def complement(rng, number, avoid):
    """« de mes voisins », « d'Emma », « de ma tante »: who the noyau belongs to."""
    if number == "s" and rng.random() < 0.35:
        return fr.contract("de", name(rng)[0]), None
    gn, _n = people(rng, number, kinds=("family",), dets=["poss1", "poss2"],
                    avoid=(avoid.sing, "grand-mère", "grand-père", "tante", "oncle"))
    return fr.contract("de", gn.text), gn


def noyau_group(rng, number, animals=True):
    """The noyau (« le chien », « les amies », « le professeur ») and its complement of the
    other number (whose it is)."""
    n = pick(rng, [fr.noun(w) for w in FAMILY + ["professeur", "enseignante"] + (PETS if animals else [])])
    gn = fr.GN(n, number, "def")
    comp, comp_gn = complement(rng, other_number(number), n)
    return n, gn, comp, comp_gn


@register("fr_accords.vsg_verb")
def vsg_verb(rng, p):
    """« Le chien de mes voisins ___ fort. »: the verb agrees with the noyau, not the noun
    next to it. ``n``: the noyau's number; ``tense=pc``: the blank is the auxiliary;
    ``rel``: the expansion is a « qui… » clause."""
    number = p.get("n", "s")
    person = 5 if number == "p" else 2
    n, gn, comp, _cg = noyau_group(rng, number)
    cats = fr.subject_cats(n)
    hint = ""
    if p.get("rel"):
        rv = pick(rng, [x for x in verbs_for_subject(cats, transitive=False) if x.inf in ("jouer", "parler", "danser", "marcher", "chanter", "travailler")] or
                  verbs_for_subject(cats, transitive=False))
        other, _o = people(rng, other_number(number), kinds=("family",), dets=["poss1", "poss2"], avoid=(n.sing,))
        comp = "qui %s avec %s" % (fr.conjugate(rv, "present", person), other.text)
        hint = "Le noyau est « %s ». « %s » est une expansion." % (gn.noun_form, comp)
    if p.get("tense") == "pc":
        if "animal" in n.cats:
            n, gn, comp, _cg = noyau_group(rng, number, animals=False)
            cats = fr.subject_cats(n)
        v = pick(rng, verbs_for_subject(cats, transitive=True))
        forms = person_forms(fr.verb("avoir"))
        body = sentence(gn.text, comp, "___", v.pp, predicate(rng, v, person))
        hint = "L'auxiliaire s'accorde avec le noyau « %s »." % gn.noun_form
    else:
        v = pick(rng, verbs_for_subject(cats, transitive=False if "animal" in n.cats else None))
        forms = person_forms(v)
        body = sentence(gn.text, comp, "___", predicate(rng, v, person))
    right = forms[person]
    return {"prompt": body, "options": opts(right, [forms[2 if person == 5 else 5], forms[1], forms[3]]), "hint": hint}


@register("fr_accords.vsg_noyau")
def vsg_noyau(rng, p):
    """« Le noyau du sujet : « La boîte de crayons est vide. » »."""
    number = p.get("n") or pick(rng, "sp")
    person = 5 if number == "p" else 2
    n, gn, comp, comp_gn = noyau_group(rng, number)
    if p.get("third") == "adj":
        adj = pick(rng, [a for a in fr.adjectives_in("feeling", "trait") if len(a.forms()) >= 3])
        third = adj.form(n.gender, number)
        tail = "%s %s" % (fr.conjugate(fr.verb("être"), "present", person), third)
    else:
        v = pick(rng, verbs_for_subject(fr.subject_cats(n), transitive=False))
        third = fr.conjugate(v, "present", person)
        tail = "%s %s" % (third, predicate(rng, v, person))
    other = comp_gn.noun_form if comp_gn else comp.replace("de ", "", 1).replace("d'", "", 1)
    return {"prompt": "Le noyau du sujet : « %s »" % sentence(gn.text, comp, tail),
            "options": opts(gn.noun_form, [other, third])}


# ----------------------------------------------------------------------------- vsc: coordinated subjects
def person_or_animal(rng, cats, avoid=()):
    """A name or a noun group (singular or plural) not in ``avoid``: (text, gender)."""
    while True:
        if "person" in cats and rng.random() < 0.4:
            text, g = name(rng)
        else:
            kinds = ("family", "trade") if "person" in cats else ("pet",)
            gn, n = people(rng, "p" if rng.random() < 0.3 else "s", kinds=kinds)
            text, g = gn.text, n.gender
        if text not in avoid and not any(text.split()[-1].rstrip("s") == a.split()[-1].rstrip("s") for a in avoid):
            return text, g


@register("fr_accords.vsc")
def vsc(rng, p):
    """« Léa et Noah ___ au parc. »: two subjects joined by « et »."""
    kind = p.get("kind", "gn")
    cats = ("person",) if kind != "gn" or p.get("tense") == "pc" or rng.random() < 0.7 else ("animal",)
    a, ga = person_or_animal(rng, cats)
    hint = ""
    if kind == "moi":
        subj, person, hint = "%s et moi" % a, 3, "Avec « moi », pense « nous »."
        wrong_p = (5, 4, 2)
    elif kind == "toi":
        subj = "Toi et %s" % a if rng.random() < 0.5 else "%s et toi" % a
        person, hint, wrong_p = 4, "Avec « toi », pense « vous ».", (5, 3, 2)
    elif kind == "lui":
        a, ga = name(rng)
        other = pick(rng, ["lui", "elle"])
        subj, person, wrong_p = "%s et %s" % (a, other), 5, (2, 3, 1)
        hint = "« %s », c'est « %s »." % (subj, "elles" if ga == "f" and other == "elle" else "ils")
    else:
        b, _gb = person_or_animal(rng, cats, avoid=(a,))
        subj, person, wrong_p = "%s et %s" % (a, b), 5, (2, 1, 4)
    scats = PERSON_CATS if cats == ("person",) else {"animal", "animate", "pet"}
    if cats != ("person",):
        v = pick(rng, verbs_for_subject(scats, transitive=False))
        forms = person_forms(v)
        return {"prompt": sentence(subj, "___", predicate(rng, v, person)),
                "options": opts(forms[person], [forms[q] for q in wrong_p]), "hint": hint}
    if p.get("tense") == "pc":
        v = pick(rng, verbs_for_subject(scats, transitive=True))
        forms = person_forms(fr.verb("avoir"))
        body = sentence(subj, "___", v.pp, predicate(rng, v, person))
    else:
        v = pick(rng, verbs_for_subject(scats))
        forms = person_forms(v)
        body = sentence(subj, "___", predicate(rng, v, person))
    return {"prompt": body, "options": opts(forms[person], [forms[q] for q in wrong_p]), "hint": hint}


# ----------------------------------------------------------------------------- ppe: past participle with « être »
MOTION = {
    "partir": ["hier", "tôt", "en voyage", "au chalet"], "arriver": ["tôt", "hier soir", "à l'école", "en retard"],
    "aller": ["à l'école", "au parc", "au cinéma", "au chalet"], "tomber": ["dans la neige", "sur la glace", "de l'arbre"],
    "rester": ["à la maison", "au chalet", "dans la cuisine"], "venir": ["dimanche", "hier", "à la fête"],
    "revenir": ["en autobus", "de l'école", "hier soir"], "entrer": ["dans la maison", "dans la classe"],
    "sortir": ["dehors", "de la classe", "tôt"], "monter": ["en haut de la montagne", "dans l'autobus"],
    "descendre": ["au sous-sol", "de l'autobus"], "rentrer": ["tard", "de l'école", "à la maison"],
}
PASSIVE = [  # verb, what is done, by / for
    ("fermer", ("door",), ["pour l'hiver", "par Noah", "à clé"]),
    ("ouvrir", ("door", "container"), ["par Léa", "depuis ce matin"]),
    ("préparer", ("sweet", "dish"), ["par mon père", "pour la fête", "par Emma"]),
    ("écrire", ("write",), ["par Emma", "à la main", "par mon cousin"]),
    ("laver", ("clothing", "vehicle"), ["par Samuel", "chaque semaine"]),
    ("ranger", ("clothing", "toy"), ["par Zoé", "dans l'armoire"]),
    ("réparer", ("vehicle",), ["par mon oncle", "depuis hier"]),
    ("construire", ("building",), ["par des ouvriers", "près du lac"]),
    ("décorer", ("building", "room"), ["pour Noël", "par les élèves"]),
]


def passive_pick(rng, g, n="s"):
    """A (verb, noun of gender ``g``, tails) for a passive sentence (one building or room
    at a time: « mes cuisines sont décorées » reads oddly)."""
    frames = [(inf, [x for x in fr.nouns_in(*cats) if x.gender == g
                     and not (n == "p" and x.cats & {"building", "room", "vehicle"})], tails)
              for inf, cats, tails in PASSIVE]
    inf, nouns_, tails = pick(rng, [f for f in frames if f[1]])
    return V(inf), pick(rng, nouns_), tails


def subject_with(rng, gender, number, cats=("person", "animal")):
    """A subject of that gender and number: a pronoun, a name (or two) or a noun group."""
    r = rng.random()
    if r < 0.25:
        return fr.subject_pronoun(5 if number == "p" else 2, gender)
    if r < 0.5:
        names = NAMES_F if gender == "f" else NAMES_M
        a = pick(rng, names)
        return a if number == "s" else "%s et %s" % (a, pick(rng, [x for x in names if x != a]))
    return people(rng, number, gender=gender)[0].text


@register("fr_accords.ppe_fill")
def ppe_fill(rng, p):
    """« Elle est ___ hier. »: with « être », the participle agrees with the subject."""
    kind = p.get("kind", "motion")
    g, n = p.get("g", "f"), p.get("n", "s")
    hint = ""
    if kind == "passive":
        v, noun_, tails = passive_pick(rng, g, n)
        subj = fr.GN(noun_, n, pick(rng, ["def", "poss1", "dem"])).text
        tail = pick(rng, tails)
    else:
        inf = pick(rng, sorted(MOTION))
        v, tail = V(inf), pick(rng, MOTION[inf])
        if kind == "speaker":
            who, g = name(rng, g)
            return {"prompt": "%s dit : « Je suis ___ %s. »" % (who, tail),
                    "options": opts(v.pp_agreed(g, "s"), agreement_wrongs(v.pp_agreed, g, "s")),
                    "hint": "« Je », c'est %s : %s." % (who, "une fille" if g == "f" else "un garçon")}
        if kind == "mixed":
            boy, girl = pick(rng, NAMES_M), pick(rng, NAMES_F)
            subj = "%s et %s" % ((boy, girl) if rng.random() < 0.5 else (girl, boy))
            g, n, hint = "m", "p", "Un garçon et une fille ensemble : masculin pluriel."
        else:
            subj = subject_with(rng, g, n)
    etre = fr.conjugate(fr.verb("être"), "present", 5 if n == "p" else 2)
    return {"prompt": sentence(subj, etre, "___", tail),
            "options": opts(v.pp_agreed(g, n), agreement_wrongs(v.pp_agreed, g, n)), "hint": hint}


@register("fr_accords.ppe_who")
def ppe_who(rng, p):
    """« Qui donne l'accord : « Les tuques sont rangées. » »: the subject's noyau."""
    g, n = pick(rng, "mf"), pick(rng, "sp")
    v, noun_, tails = passive_pick(rng, g, n)
    gn = fr.GN(noun_, n, pick(rng, ["def", "poss1", "dem"]))
    etre = fr.conjugate(fr.verb("être"), "present", 5 if n == "p" else 2)
    pp = v.pp_agreed(g, n)
    body = sentence(gn.text, etre, pp, pick(rng, tails) if rng.random() < 0.4 else "")
    return {"prompt": "Qui donne l'accord : « %s »" % body, "options": opts(gn.noun_form, [etre, pp])}


# ----------------------------------------------------------------------------- ats: adjective attribute
ATTR_VERBS = ["être", "être", "sembler", "paraître", "devenir", "rester"]


def attr_verb(rng):
    return V(pick(rng, ATTR_VERBS))


ATTR_ADJ = {  # what an adjective attribute may say of each kind of noun (masculine singular)
    "person": None,  # every feeling / trait adjective
    "animal": ["gentil", "curieux", "fatigué", "content", "mignon", "heureux", "joyeux", "mouillé", "surpris",
               "inquiet", "calme", "propre", "sale"],
    "fruit": ["mûr", "frais", "délicieux"],
    "food": ["délicieux", "chaud", "froid", "cuit"],
    "clothing": ["rouge", "vert", "bleu", "noir", "blanc", "gris", "brun", "jaune", "neuf", "propre", "sale",
                 "mouillé", "sec", "chaud", "long", "petit", "grand"],
}


def adjective_for(rng, noun_):
    """An adjective that can describe ``noun_`` (a person when None), with at least three
    written forms (so the agreement shows)."""
    cats = noun_.cats if noun_ else {"person"}
    kind = next((k for k in ("person", "animal", "fruit", "food", "clothing") if k in cats), "clothing")
    if ATTR_ADJ[kind] is None:
        pool = [a for a in fr.adjectives_in("feeling", "trait")]
    else:
        pool = [fr.adjective(w) for w in ATTR_ADJ[kind]]
    return pick(rng, [a for a in pool if len(a.forms()) >= 3])


@register("fr_accords.ats_fill")
def ats_fill(rng, p):
    """« Ma sœur est ___ ce matin. »: after être, sembler, paraître, devenir or rester, the
    adjective agrees with the subject."""
    kind = p.get("kind", "gn")
    g, n = p.get("g") or pick(rng, "mf"), p.get("n") or pick(rng, "sp")
    hint, noun_, tail = "", None, ""
    v = attr_verb(rng)
    if kind == "speaker":
        who, g = name(rng, g)
        adj = adjective_for(rng, None)
        return {"prompt": "%s dit : « %s ___. »" % (who, fr.with_subject("Je", fr.conjugate(v, "present", 0))),
                "options": opts(adj.form(g, "s"), agreement_wrongs(adj.form, g, "s")),
                "hint": "« Je », c'est %s : %s." % (who, "une fille" if g == "f" else "un garçon")}
    if kind == "mixed":
        boy, girl = pick(rng, NAMES_M), pick(rng, NAMES_F)
        subj = pick(rng, ["%s et %s" % (boy, girl), "%s et %s" % (girl, boy), "%s et son frère" % girl,
                          "%s et sa sœur" % boy])
        g, n, hint = "m", "p", "Une fille et un garçon ensemble : masculin pluriel."
    elif kind == "pron":
        subj = fr.subject_pronoun(5 if n == "p" else 2, g)
    elif kind == "core":
        noun_ = pick(rng, [x for x in fr.nouns_in("person", "animal", "clothing") if x.gender == g])
        gn = fr.GN(noun_, n, "def")
        comp, _cg = complement(rng, other_number(n), noun_)
        subj = "%s %s" % (gn.text, comp)
        hint = "Le noyau du sujet est « %s »." % gn.noun_form
    elif rng.random() < 0.4:
        gn, noun_ = people(rng, n, gender=g)
        subj = gn.text
    else:
        noun_ = pick(rng, [x for x in fr.nouns_in("pet", "clothing", "fruit", "dish") if x.gender == g])
        subj = fr.GN(noun_, n, pick(rng, ["def", "poss1", "poss3", "dem"])).text
    adj = adjective_for(rng, noun_)
    verb_form = fr.conjugate(v, "present", 5 if n == "p" else 2)
    trop = "trop " if adj.cats & {"size", "temp"} and rng.random() < 0.4 else ""
    if kind not in ("core",) and not trop and v.inf in ("être", "rester", "sembler") and rng.random() < 0.3:
        tail = pick(rng, ["ce matin", "aujourd'hui", "depuis hier"])
    return {"prompt": sentence(subj, verb_form, trop + "___", tail),
            "options": opts(adj.form(g, n), agreement_wrongs(adj.form, g, n)), "hint": hint}


@register("fr_accords.ats_pick")
def ats_pick(rng, p):
    """« L'attribut du sujet : « Mon chat semble malade. » » (``ask=attr``) or « Le verbe
    attributif : « Tu sembles inquiet. » » (``ask=verb``)."""
    g, n = pick(rng, "mf"), pick(rng, "sp")
    if rng.random() < 0.3:
        person = pick(rng, [0, 1, 3, 4])
        subj = fr.subject_pronoun(person)
        head = fr.capitalize(subj)
        n, noun_ = ("p" if person >= 3 else "s"), None
    else:
        person = 5 if n == "p" else 2
        if rng.random() < 0.4:
            gn, noun_ = people(rng, n, gender=g)
        else:
            noun_ = pick(rng, [x for x in fr.nouns_in("pet", "fruit", "clothing") if x.gender == g])
            gn = fr.GN(noun_, n, pick(rng, ["def", "poss1", "dem"]))
        subj, head = gn.text, gn.noun_form
    adj = adjective_for(rng, noun_)
    verb_form = fr.conjugate(attr_verb(rng), "present", person)
    a = adj.form(g, n)
    body = sentence(fr.with_subject(subj, verb_form), a)
    if p.get("ask") == "verb":
        return {"prompt": "Le verbe attributif : « %s »" % body, "options": opts(verb_form, [head, a])}
    return {"prompt": "L'attribut du sujet : « %s »" % body, "options": opts(a, [head, verb_form])}


# ----------------------------------------------------------------------------- apa: several nouns, peoples
PAIRS = [  # noun category, adjectives (masculine singular)
    ("clothing", ["rouge", "vert", "bleu", "noir", "blanc", "gris", "neuf", "mouillé", "sale", "propre", "chaud", "long"]),
    ("fruit", ["mûr", "frais"]),
    ("vegetable", ["cuit", "cru", "frais"]),
    ("pet", ["noir", "blanc", "gris", "brun", "mouillé", "sale"]),
    ("school", ["neuf", "vert", "bleu", "rouge", "noir"]),
    ("ball", ["rouge", "neuf", "vert", "mouillé"]),
]


@register("fr_accords.apa_two")
def apa_two(rng, p):
    """« un foulard et un manteau ___ (les deux) »: an adjective for two nouns is plural,
    masculine as soon as one noun is."""
    g, n = p.get("g", "m"), p.get("n", "s")
    genders = {"m": ("m", "m"), "f": ("f", "f")}.get(g) or tuple(pick(rng, [("m", "f"), ("f", "m")]))
    while True:
        cat, adj_names = pick(rng, PAIRS)
        pool = fr.nouns_in(cat)
        first = [x for x in pool if x.gender == genders[0]]
        second = [x for x in pool if x.gender == genders[1]]
        if first and len(second) > (1 if genders[0] == genders[1] else 0):
            break
    a = pick(rng, first)
    b = pick(rng, [x for x in second if x is not a])
    det = pick(rng, ["indef", "def"])
    adj = fr.adjective(pick(rng, adj_names))
    right = fr.agree_many(adj, genders)
    last = genders[1]
    wrongs = [adj.form(last, "s"), adj.fp if right == adj.mp else adj.mp, adj.form("f" if last == "m" else "m", "s")]
    return {"prompt": "%s et %s ___ (les deux)" % (fr.GN(a, n, det).text, fr.GN(b, n, det).text),
            "options": opts(right, wrongs)}


PEOPLES = [  # masculine, feminine (singular); the plural adds s
    ("Italien", "Italienne"), ("Brésilien", "Brésilienne"), ("Canadien", "Canadienne"), ("Mexicain", "Mexicaine"),
    ("Haïtien", "Haïtienne"), ("Espagnol", "Espagnole"), ("Allemand", "Allemande"), ("Américain", "Américaine"),
    ("Chilien", "Chilienne"), ("Péruvien", "Péruvienne"), ("Colombien", "Colombienne"), ("Marocain", "Marocaine"),
    ("Vietnamien", "Vietnamienne"), ("Ukrainien", "Ukrainienne"), ("Algérien", "Algérienne"), ("Coréen", "Coréenne"),
    ("Égyptien", "Égyptienne"), ("Norvégien", "Norvégienne"), ("Australien", "Australienne"), ("Mongol", "Mongole"),
    ("Cubain", "Cubaine"), ("Africain", "Africaine"), ("Indien", "Indienne"), ("Iranien", "Iranienne"),
]
PEOPLE_FRAMES = [
    "les ___ du quartier", "{Num} ___ jouent au soccer.", "les ___ et les {Other}", "Des ___ chantent au festival.",
    "Les ___ de ma classe dansent.", "Elle parle avec {num} ___.", "Nous accueillons des ___.",
    "Mon voisin a invité {num} ___.", "Les ___ arrivent demain.", "J'ai rencontré {num} ___ au parc.",
]


@register("fr_accords.apa_people")
def apa_people(rng, p):
    """« les ___ du quartier »: a name of a people takes a capital and an « s » in the
    plural (the adjective, « italiens », takes no capital)."""
    m, f = pick(rng, PEOPLES)
    sing = f if p.get("g") == "f" else m
    num = pick(rng, ["deux", "trois", "quatre", "cinq"])
    other = pick(rng, [x for x in PEOPLES if x[0] != m])[0] + "s"
    prompt = pick(rng, PEOPLE_FRAMES).replace("{Num}", fr.capitalize(num)).replace("{num}", num).replace("{Other}", other)
    right = sing + "s"
    return {"prompt": prompt, "options": opts(right, [sing, right.lower()])}
