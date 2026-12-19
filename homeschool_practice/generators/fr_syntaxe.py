# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Generators of the « Syntaxe et ponctuation » cards (task 135).

Sentences are built as constituents (complément de phrase, sujet, verbe conjugué,
complément) with the French engine (``fr``): the verb frames keep them sensible, the
engine agrees and conjugates. The card asks about one constituent and its wrong choices
come from the same sentence, like the written cards. Punctuation cards (négation, virgule,
deux-points, guillemets, inversion) transform such sentences by the rule, the wrong
choices being the usual mistakes. The owner's term is « groupe verbe »."""
from . import fr
from .core import pick, register

NAMES = [("Léa", "f"), ("Noah", "m"), ("Zoé", "f"), ("Emma", "f"), ("Samuel", "m"),
         ("Olivier", "m"), ("Jasmine", "f"), ("Julie", "f")]
KIN = [("mon frère", "m"), ("ma sœur", "f"), ("mon oncle", "m"), ("ma tante", "f"), ("mon voisin", "m"),
       ("ma voisine", "f"), ("mon cousin", "m"), ("ma cousine", "f"), ("ma grand-mère", "f"),
       ("mon grand-père", "m")]
GV_LABEL = "groupe verbe"
ROLES = ["sujet", GV_LABEL, "complément de phrase"]
FUNCTIONS = ["attribut du sujet", "complément direct", "complément indirect"]
TYPES = ["déclaratif", "interrogatif", "impératif"]

# complements of sentence: (text, kind, tenses)  kind: gn / adv / prep / sub; tenses p / pc / f
TIME = [
    ("ce matin", "gn", "p pc"), ("ce soir", "gn", "p f"), ("le samedi", "gn", "p"), ("le dimanche", "gn", "p"),
    ("chaque matin", "gn", "p"), ("le soir", "gn", "p"), ("cet après-midi", "gn", "p pc f"),
    ("tous les jours", "gn", "p"), ("la semaine prochaine", "gn", "f"), ("l'été dernier", "gn", "pc"),
    ("lundi dernier", "gn", "pc"), ("le matin", "gn", "p"),
    ("hier", "adv", "pc"), ("aujourd'hui", "adv", "p pc f"), ("demain", "adv", "f"), ("bientôt", "adv", "f"),
    ("maintenant", "adv", "p"),
    ("après l'école", "prep", "p pc f"), ("après le souper", "prep", "p pc f"), ("avant le dîner", "prep", "p pc f"),
    ("pendant la récréation", "prep", "p pc"), ("pendant les vacances", "prep", "p pc f"), ("en hiver", "prep", "p"),
    ("au printemps", "prep", "p f"), ("à midi", "prep", "p pc f"), ("après la tempête", "prep", "pc f"),
    ("quand il fait beau", "sub", "p"), ("quand il pleut", "sub", "p"), ("lorsque la cloche sonne", "sub", "p"),
    ("lorsqu'il neige", "sub", "p"), ("dès que le soleil se lève", "sub", "p"),
]
PLACE_OUT = ["dans le jardin", "au parc", "dans la cour", "près du lac", "derrière la maison", "au chalet"]
PLACE_IN = ["dans la cuisine", "à la maison", "dans le salon", "au chalet"]
PLACE_ADV = ["là-bas", "ici", "dehors"]
SPECIAL_PLACES = {
    "nager": ["au lac", "à la piscine", "dans la rivière"], "plonger": ["dans le lac", "à la piscine"],
    "patiner": ["à l'aréna", "sur le lac gelé", "à la patinoire"], "dormir": ["dans le salon", "au chalet", "sous la tente"],
}
CAUSES = {
    "rain": ["parce qu'il pleut", "à cause de la pluie", "puisqu'il pleut"],
    "cold": ["parce qu'il fait froid", "à cause du froid", "puisqu'il fait très froid"],
    "wind": ["parce qu'il vente", "à cause du vent"],
    "storm": ["à cause de la tempête", "parce qu'il y a une tempête"],
    "dark": ["parce qu'il fait noir", "à cause de la panne"],
    "sun": ["parce qu'il fait beau", "à cause du soleil", "puisqu'il fait chaud"],
}
# scenes for the cause and goal cards: (verb, reflexive, rest, causes, goals)
SCENES = [
    ("rester", False, "à la maison", ["rain", "cold", "storm"], ["pour finir un casse-tête", "pour lire tranquillement"]),
    ("rester", False, "à l'intérieur", ["rain", "cold", "storm", "wind"], ["pour jouer aux cartes"]),
    ("mettre", False, "une tuque", ["cold", "wind"], ["pour avoir chaud"]),
    ("mettre", False, "des bottes", ["rain"], ["pour garder les pieds au sec"]),
    ("fermer", False, "la fenêtre", ["cold", "wind", "rain"], ["pour garder la chaleur"]),
    ("allumer", False, "la lampe", ["dark"], ["pour lire", "pour mieux voir"]),
    ("entraîner", True, "", [], ["pour gagner le match", "pour le tournoi", "pour réussir la compétition"]),
    ("courir", False, "", [], ["pour attraper l'autobus", "pour arriver à l'heure"]),
    ("étudier", False, "", [], ["pour réussir l'examen", "pour l'examen de vendredi"]),
    ("économiser", False, "", [], ["pour acheter un vélo", "pour acheter un cadeau"]),
    ("lever", True, "tôt", [], ["pour voir le lever du soleil", "pour aller à la pêche"]),
    ("porter", False, "une casquette", ["sun"], ["pour se protéger du soleil"]),
    ("jouer", False, "dehors", ["sun"], ["pour prendre l'air"]),
    ("nager", False, "au lac", ["sun"], ["pour se rafraîchir"]),
]
# goals with a reflexive infinitive agree with the subject: only « il / elle / ils / elles »
REFLEXIVE_GOALS = {"pour se protéger du soleil", "pour se rafraîchir"}
ADVERBS = {
    "lire": ["attentivement", "lentement", "calmement"], "patiner": ["prudemment", "vite", "lentement"],
    "marcher": ["lentement", "vite", "prudemment"], "courir": ["vite", "longtemps"], "chanter": ["fort", "doucement", "bien"],
    "danser": ["bien", "joyeusement"], "nager": ["vite", "lentement", "longtemps"], "dormir": ["bien", "profondément", "longtemps"],
    "travailler": ["fort", "attentivement", "longtemps"], "jouer": ["calmement", "dehors", "longtemps"],
    "sauter": ["haut", "loin"], "crier": ["fort"], "rêver": ["souvent"],
}
CI_VERBS = ["parler", "téléphoner", "écrire", "répondre", "obéir", "ressembler"]
PROFESSIONS = [("pilote", "pilote"), ("boulanger", "boulangère"), ("musicien", "musicienne"), ("facteur", "factrice"),
               ("dentiste", "dentiste"), ("infirmier", "infirmière"), ("pompier", "pompière"), ("plombier", "plombière"),
               ("cuisinier", "cuisinière"), ("médecin", "médecin"), ("enseignant", "enseignante"),
               ("policier", "policière"), ("vétérinaire", "vétérinaire"), ("électricien", "électricienne")]
PARTITIVES = [("boire", ["du lait", "de l'eau", "du jus", "de la limonade", "du chocolat chaud"]),
              ("manger", ["du pain", "de la soupe", "du fromage", "des pâtes", "de la tarte", "du riz"]),
              ("acheter", ["du pain", "du lait", "du fromage", "des œufs"])]


def cap(s):
    return fr.capitalize(s)


def low(s):
    """A constituent written inside a sentence: lower case (a name keeps its capital)."""
    if any(s.startswith(n) for n, _g in NAMES):
        return s
    return s[:1].lower() + s[1:]


def opts(right, wrongs, order=None):
    """Choices in a deterministic order (``order`` if given): duplicates dropped."""
    seen, out = set(), []
    for lb in [right] + list(wrongs):
        if lb and lb not in seen:
            seen.add(lb)
            out.append(lb)
    if order:
        out.sort(key=lambda lb: order.index(lb) if lb in order else len(order))
    return [(lb, lb == right) for lb in out]


def in_order(sentence_, right, wrongs):
    """Choices in the order they appear in the sentence."""
    labels = []
    for lb in [right] + list(wrongs):
        if lb and lb not in labels:
            labels.append(lb)
    labels.sort(key=lambda lb: sentence_.find(lb) if sentence_.find(lb) >= 0 else 999)
    return [(lb, lb == right) for lb in labels]


# ----------------------------------------------------------------------------- builders
class Subj:
    def __init__(self, text, person, gender, cats, head=None, det="", noun=None):
        self.text, self.person, self.gender, self.cats = text, person, gender, cats
        self.head, self.det, self.noun = head or text, det, noun

    @property
    def number(self):
        return "p" if self.person >= 3 else "s"


# curated frames: who does what to what (the shared lexicon's frames are too loose for
# sentences a learner reads closely)
PERSON_GN = ["élève", "enfant", "garçon", "fille", "ami", "amie", "cousin", "cousine", "voisin", "voisine",
             "joueur", "joueuse", "facteur", "pilote", "boulanger", "professeur", "enseignante", "musicienne",
             "frère", "sœur", "oncle", "tante", "grand-mère", "grand-père"]
POSS_OK = {"ami", "amie", "cousin", "cousine", "voisin", "voisine", "frère", "sœur", "oncle", "tante",
           "grand-mère", "grand-père", "enseignante", "professeur", "chien", "chat", "chatte", "lapin"}
PLURAL_OK = {"élève", "enfant", "garçon", "fille", "ami", "amie", "cousin", "cousine", "voisin", "voisine",
             "joueur", "joueuse", "frère", "sœur", "pilote", "chien", "chat", "lapin", "cheval", "oiseau",
             "renard", "écureuil", "tortue", "souris", "vache", "grenouille", "abeille"}
ANIMAL_GN = ["chien", "chat", "chatte", "lapin", "cheval", "oiseau", "renard", "écureuil", "tortue", "souris",
             "vache", "grenouille", "abeille", "hibou", "ours"]
BIRDS = {"oiseau", "hibou"}
PERSON_TRANS = {
    "manger": ["pomme", "poire", "banane", "fraise", "carotte", "biscuit", "gâteau", "sandwich", "soupe", "tarte", "crêpe"],
    "préparer": ["soupe", "gâteau", "tarte", "sandwich", "crêpe"],
    "lancer": ["ballon", "balle"], "attraper": ["ballon", "balle"],
    "chercher": ["clé", "tuque", "mitaine", "sac", "crayon", "livre", "chandail", "botte", "chat", "chien"],
    "trouver": ["clé", "tuque", "mitaine", "crayon", "caillou", "bijou", "livre", "balle"],
    "porter": ["chapeau", "manteau", "tuque", "sac", "écharpe", "chandail", "robe", "jupe", "foulard"],
    "laver": ["vélo", "camion", "chandail", "fenêtre", "table", "chien"],
    "ranger": ["crayon", "livre", "jeu", "casse-tête", "botte", "cahier"],
    "regarder": ["oiseau", "avion", "train", "bateau", "fleur", "arbre", "écureuil", "livre"],
    "dessiner": ["maison", "cheval", "arbre", "fleur", "château", "bateau", "chat"],
    "réparer": ["vélo", "lampe", "horloge", "camion", "porte", "table"],
    "oublier": ["sac", "tuque", "mitaine", "cahier", "crayon", "livre", "clé"],
    "apporter": ["cadeau", "gâteau", "livre", "ballon", "tarte"],
    "écouter": ["professeur", "enseignante", "oiseau", "musicienne"],
    "aider": ["voisin", "voisine", "grand-mère", "ami", "amie", "frère", "sœur"],
    "appeler": ["chien", "chat", "frère", "sœur", "ami", "amie"],
    "acheter": ["pomme", "gâteau", "livre", "chapeau", "vélo", "crayon", "cahier"],
    "promener": ["chien"], "nettoyer": ["table", "fenêtre", "vélo", "botte"],
    "finir": ["soupe", "gâteau", "livre", "casse-tête", "sandwich", "cahier"],
    "choisir": ["livre", "jeu", "robe", "chandail", "pomme", "gâteau"],
    "remplir": ["verre", "bouteille", "sac", "boîte"], "perdre": ["clé", "mitaine", "tuque", "balle", "crayon"],
    "vendre": ["vélo", "livre", "gâteau"], "prendre": ["autobus", "train", "pomme", "crayon", "livre", "balle"],
    "mettre": ["tuque", "manteau", "botte", "foulard", "chandail"], "tenir": ["crayon", "ballon", "lampe", "sac"],
    "lire": ["livre", "roman", "journal", "histoire", "poème", "lettre"],
    "écrire": ["lettre", "histoire", "poème", "carte"],
    "voir": ["avion", "oiseau", "renard", "arbre", "bateau", "train"],
    "construire": ["château"],
    "ouvrir": ["porte", "fenêtre", "boîte", "cadeau", "bouteille"],
    "entendre": ["oiseau", "train", "avion", "musicienne"],
}
ANIMAL_TRANS = {"regarder": ["oiseau", "arbre", "fleur", "avion"], "voir": ["oiseau", "renard", "arbre", "lac"],
                "entendre": ["oiseau", "train", "avion"], "manger": ["carotte", "pomme", "biscuit", "fraise"]}
PET_TRANS = {"attraper": ["balle", "ballon"]}
PERSON_INTR = ["jouer", "chanter", "danser", "nager", "dormir", "courir", "marcher", "sauter", "patiner", "rire",
               "crier", "lire", "travailler"]
ANIMAL_INTR = ["dormir", "courir", "sauter", "jouer", "marcher"]
SINGULAR_ONLY = {"soupe", "chambre", "cuisine", "autobus", "train", "lac", "journal", "tuque", "manteau", "foulard",
                 "chandail", "chapeau", "robe", "jupe", "écharpe", "château", "vélo", "professeur", "enseignante"}
PLURAL_ONLY = {"botte"}
# never « son renard », « leur train »: a possessive only before what one owns
NO_POSS = {"oiseau", "renard", "écureuil", "train", "avion", "arbre", "fleur", "lac", "professeur", "enseignante",
           "musicienne", "cheval", "autobus", "bateau", "maison", "camion"}
PERSON_OBJ = {"voisin", "voisine", "grand-mère", "ami", "amie", "frère", "sœur"}
FAMILY = {"frère", "sœur", "oncle", "tante", "grand-mère", "grand-père", "cousin", "cousine"}


def _is_animal(cats):
    return "animal" in cats and "person" not in cats


def verbs_for(cats, transitive=None):
    """Curated verbs a subject of ``cats`` does (``transitive``: True, False or None)."""
    if _is_animal(cats):
        trans = dict(ANIMAL_TRANS, **(PET_TRANS if "pet" in cats else {}))
        intr = ANIMAL_INTR + (["chanter"] if "bird" in cats else [])
    else:
        trans, intr = PERSON_TRANS, PERSON_INTR
    names = (list(trans) if transitive in (True, None) else []) + (intr if transitive in (False, None) else [])
    return [fr.verb(n) for n in names]


def subject(rng, kinds=("name", "gn"), number=None, cats=("person", "animal")):
    kind = pick(rng, list(kinds))
    if kind == "name":
        name, g = pick(rng, NAMES)
        return Subj(name, 2, g, {"person"})
    if kind == "kin":
        text, g = pick(rng, KIN)
        return Subj(cap(text), 2, g, {"person"}, head=text.split(" ", 1)[1], det=text.split(" ", 1)[0])
    pool = (PERSON_GN if "person" in cats else []) + (ANIMAL_GN if "animal" in cats else [])
    word = pick(rng, pool)
    n = fr.noun(word)
    num = number or (pick(rng, ["s", "p"]) if word in PLURAL_OK else "s")
    if num == "p" and word not in PLURAL_OK:
        num = "s"
    if word in FAMILY:
        det = pick(rng, ["poss1", "poss4"])
    else:
        det = pick(rng, ["def", "poss1", "poss4"]) if word in POSS_OK else "def"
    gn = fr.GN(n, num, det)
    scats = {"animal"} if word in ANIMAL_GN else {"person"}
    if word in BIRDS:
        scats.add("bird")
    if word in POSS_OK and word in ANIMAL_GN:
        scats.add("pet")
    return Subj(cap(gn.text), 5 if num == "p" else 2, n.gender, scats, head=gn.noun_form, det=gn.det, noun=n)


def pronoun_subject(rng, persons=(0, 1, 2, 3, 4, 5)):
    p = pick(rng, list(persons))
    g = pick(rng, ["m", "f"])
    return Subj(fr.subject_pronoun(p, g), p, g, {"person", "kid", "animate"})


POSS = ["poss1", "poss2", "poss3", "poss4", "poss5", "poss6"]
VOICE = {"present": "p", "passe_compose": "pc", "futur": "f"}


def verb_form(v, tense, s):
    if tense == "passe_compose":
        return fr.compound(v, tense, s.person, s.gender)
    return fr.conjugate(v, tense, s.person)


def subject_verb(s, form):
    """« je » + « aime » → « j'aime »; « Je » keeps its capital."""
    if s.text.lower() == "je":
        return fr.with_subject(s.text, form)
    return "%s %s" % (s.text, form)


def obj_gn(rng, v, s, number=None, dets=("def", "indef", "poss")):
    if _is_animal(s.cats):
        table = dict(ANIMAL_TRANS, **PET_TRANS)
    else:
        table = PERSON_TRANS
    words = table.get(v.inf) or PERSON_TRANS.get(v.inf) or ["livre"]
    n = fr.noun(pick(rng, [w for w in words if not s.noun or w != s.noun.sing] or words))
    num = number or ("s" if n.sing in SINGULAR_ONLY else "p" if n.sing in PLURAL_ONLY else pick(rng, ["s", "p"]))
    det = pick(rng, list(dets))
    if n.sing in PERSON_OBJ:
        det = "poss" if "poss" in dets else det
    if det == "poss" and n.sing in NO_POSS:
        det = pick(rng, [d for d in dets if d != "poss"] or ["def"])
    if det == "poss":
        det = POSS[s.person]
    return fr.GN(n, num, det), n


def clause(rng, s=None, transitive=True, tense="present", subj_kinds=("name", "gn", "kin"), cats=("person", "animal"),
           obj_dets=("def", "indef", "poss")):
    """A sentence core: subject, conjugated verb, object (or none). Negative sentences pass
    ``obj_dets`` without « indef » (« ne mange pas une pomme » is not written)."""
    s = s or subject(rng, subj_kinds, cats=cats)
    v = pick(rng, verbs_for(s.cats, transitive))
    form = verb_form(v, tense, s)
    obj = obj_gn(rng, v, s, dets=obj_dets)[0].text if transitive else ""
    return {"s": s, "v": v, "verb": form, "obj": obj, "tense": tense}


def gv(c):
    return ("%s %s" % (c["verb"], c["obj"])).strip()


def place_for(rng, c):
    v, s = c["v"], c["s"]
    if v.inf in SPECIAL_PLACES:
        return pick(rng, SPECIAL_PLACES[v.inf])
    pool = PLACE_OUT + ([] if "wild" in s.cats else PLACE_IN)
    return pick(rng, pool)


def time_cp(rng, tense, kinds=("gn", "adv", "prep", "sub")):
    code = VOICE[tense]
    return pick(rng, [t for t, k, ts in TIME if k in kinds and code in ts.split()])


def core_text(c):
    return ("%s %s" % (subject_verb(c["s"], c["verb"]), c["obj"])).strip()


def sentence(c, cp=None, pos="fin", end="."):
    core = core_text(c)
    if cp and pos == "debut":
        return "%s, %s%s" % (cap(cp), low(core), end)
    if cp:
        return "%s %s%s" % (cap(core), cp, end)
    return cap(core) + end


def negate(form, word):
    """« aime » + pas → « n'aime pas »; « a fini » + pas → « n'a pas fini »."""
    parts = form.split(" ")
    ne = "n'" if fr.starts_with_vowel(parts[0]) else "ne "
    if len(parts) == 2:
        return "%s%s %s %s" % (ne, parts[0], word, parts[1])
    return "%s%s %s" % (ne, form, word)


def inverted(form, pron):
    """« Marche » + « il » → « Marche-t-il » (-t- between two vowels)."""
    if pron in ("il", "elle", "on") and form[-1] in "aeéiouy":
        return "%s-t-%s" % (form, pron)
    return "%s-%s" % (form, pron)


def ucfirst_subject(s):
    return "Je" if s.text.lower() == "je" else cap(s.text)


# ----------------------------------------------------------------------------- unit 1: sujet, groupe verbe, CP
EXP_HEADS = ["chien", "chat", "chatte", "lapin", "frère", "sœur", "ami", "amie", "cousin", "cousine", "voisine",
             "voisin", "fille", "garçon"]
EXP_OWNERS = ["Léa", "Noah", "Zoé", "Emma", "Samuel", "Olivier", "Jasmine", "Julie", "mon oncle", "ma tante",
              "mon voisin", "ma voisine", "ma cousine", "mon grand-père", "ma grand-mère", "le voisin", "la voisine"]


def expanded_subject(rng):
    """« Le chat de Léa », « La voisine de mon oncle »: (Subj, noyau GN, complement)."""
    word = pick(rng, EXP_HEADS)
    n = fr.noun(word)
    num = pick(rng, ["s", "s", "p"]) if word in PLURAL_OK else "s"
    gn = fr.GN(n, num, "def")
    owner = pick(rng, EXP_OWNERS)
    if word in ("fille", "garçon") and owner[0].isupper():
        owner = pick(rng, EXP_OWNERS[8:])
    full = "%s %s" % (gn.text, fr.contract("de", owner))
    scats = {"animal", "pet"} if word in ANIMAL_GN else {"person"}
    s = Subj(cap(full), 5 if num == "p" else 2, n.gender, scats, noun=n)
    return s, cap(gn.text), owner


@register("fr_syntaxe.label")
def label(rng, p):
    """« Le sujet / Le groupe verbe / Le complément de phrase : « … » » — choices from the
    sentence. ``ask`` sujet|gv|cp; ``cp`` none|debut|fin; ``tense``; ``subj`` kinds
    (name,gn,kin,gnexp); ``trans`` 0|1; ``four`` (subject with its complement as a 4th choice)."""
    ask, cpos = p.get("ask", "sujet"), p.get("cp", "none")
    tense = p.get("tense", "present").replace(" ", "_")
    trans = p.get("trans", "1") == "1"
    kinds = tuple(p.get("subj", "name,gn,kin").split(","))
    head_gn = comp = None
    if "gnexp" in kinds:
        s, head_gn, comp = expanded_subject(rng)
        c = clause(rng, s=s, transitive=trans, tense=tense)
    else:
        c = clause(rng, transitive=trans, tense=tense, subj_kinds=kinds)
    cp = None
    if cpos != "none":
        cp = time_cp(rng, tense, ("gn", "prep", "adv")) if rng.random() < 0.6 else place_for(rng, c)
    text = sentence(c, cp, cpos)
    subj = low(c["s"].text) if cpos == "debut" else c["s"].text
    cp_shown = cap(cp) if cp and cpos == "debut" else cp
    g = gv(c)
    v = {}
    if ask == "sujet":
        right = subj
        if head_gn:
            head = low(head_gn) if cpos == "debut" else head_gn
            wrongs = [head, comp, g] if p.get("four") else [head, g]
            v["hint"] = "Encadre : C'est… qui %s ?" % g
        elif cp:
            wrongs = [cp_shown, g]
        else:
            wrongs = [c["verb"], c["obj"]]
        prompt = "Le sujet : « %s »" % text
    elif ask == "gv":
        right = g
        wrongs = ([cp_shown] if cp else []) + [subj] + ([c["obj"]] if not cp else [])
        prompt = "Le groupe verbe : « %s »" % text
    else:
        right = cp_shown
        wrongs = [subj, g]
        prompt = "Le complément de phrase : « %s »" % text
    v.update(prompt=prompt, options=in_order(text, right, wrongs))
    return v


@register("fr_syntaxe.role")
def role(rng, p):
    """« Dans « … », « X » est… » sujet / groupe verbe / complément de phrase (``ask`` gv|cp)."""
    ask = p.get("ask", "gv")
    if ask == "gv":
        c = clause(rng, transitive=False, subj_kinds=("gn", "name"))
        text, x = sentence(c), c["verb"]
    else:
        c = clause(rng, transitive=rng.random() < 0.7, subj_kinds=("name", "gn", "kin"))
        cp = time_cp(rng, "present", ("gn", "prep")) if rng.random() < 0.6 else place_for(rng, c)
        text, x = sentence(c, cp, "fin"), cp
    right = GV_LABEL if ask == "gv" else "complément de phrase"
    return {"prompt": "Dans « %s », « %s » est…" % (text, x), "options": opts(right, ROLES, ROLES)}


@register("fr_syntaxe.pronoun")
def pronoun(rng, p):
    """« Quel pronom remplace le sujet ? » — a noun group (``kind=gn``) or subjects joined by
    « et » (``kind=coord``: et moi → nous, et toi → vous)."""
    order = ["il", "elle", "ils", "elles"]
    if p.get("kind") == "gn":
        s = subject(rng, ("gn",), cats=("person", "animal"))
        c = clause(rng, s=s, transitive=rng.random() < 0.5)
        right = fr.subject_pronoun(s.person, s.gender)
        wrongs = [w for w in order if w != right]
        rng.shuffle(wrongs)
        return {"prompt": "Quel pronom remplace le sujet ? « %s »" % sentence(c),
                "options": opts(right, wrongs[:2], order)}
    a = pick(rng, NAMES)
    other = pick(rng, ["moi", "moi", "toi", "name", "kin"])
    if other == "moi":
        text, person, gender = "%s et moi" % a[0], 3, "m"
    elif other == "toi":
        text, person, gender = "%s et toi" % a[0], 4, "m"
    elif other == "kin":
        k = pick(rng, KIN)
        text, person, gender = "%s et %s" % (a[0], k[0]), 5, "f" if a[1] == k[1] == "f" else "m"
    else:
        b = pick(rng, [n for n in NAMES if n != a])
        text, person, gender = "%s et %s" % (a[0], b[0]), 5, "f" if a[1] == b[1] == "f" else "m"
    s = Subj(text, person, gender, {"person", "kid", "animate"})
    c = clause(rng, s=s, transitive=rng.random() < 0.5)
    right = fr.subject_pronoun(person, gender)
    order = ["nous", "vous", "ils", "elles"]
    wrongs = [w for w in order if w != right and {w, right} != {"ils", "elles"}][:2]
    return {"prompt": "Quel pronom remplace le sujet ? « %s »" % sentence(c), "options": opts(right, wrongs, order)}


@register("fr_syntaxe.erase_move")
def erase_move(rng, p):
    """« Quel groupe peut-on effacer / déplacer ? » — the complément de phrase.
    ``verb`` effacer|deplacer, ``cp`` debut|fin, ``trans`` 0|1, ``wrong`` gv|obj|verb."""
    pos = p.get("cp", "debut")
    c = clause(rng, transitive=p.get("trans", "1") == "1", subj_kinds=("name", "gn", "kin"))
    cp = time_cp(rng, "present", ("gn", "prep")) if rng.random() < 0.55 else place_for(rng, c)
    text = sentence(c, cp, pos)
    shown_cp = cap(cp) if pos == "debut" else cp
    subj = low(c["s"].text) if pos == "debut" else c["s"].text
    verb_word = "déplacer" if p.get("verb") == "deplacer" else "effacer"
    wrong = p.get("wrong", "gv")
    if wrong == "obj" and c["obj"]:
        wrongs = [subj, c["obj"]]
    elif wrong == "verb" or not c["obj"]:
        wrongs = [subj, c["verb"]]
    else:
        wrongs = [subj, gv(c)]
    return {"prompt": "Quel groupe peut-on %s ? « %s »" % (verb_word, text), "options": in_order(text, shown_cp, wrongs)}


PRON_OBJ_PRED = {"me": ["fait plaisir", "fait rire", "amuse", "étonne"],
                 "te": ["fait plaisir", "fait rire", "amuse", "étonne"],
                 "nous": ["fait plaisir", "fait rire", "amuse", "étonne"],
                 "vous": ["fait plaisir", "fait rire", "amuse", "étonne"],
                 "les": ["amuse", "étonne", "inquiète"], "lui": ["fait plaisir", "fait peur"],
                 "leur": ["fait plaisir", "fait peur"]}


@register("fr_syntaxe.subject_pronoun_sentence")
def subject_pronoun_sentence(rng, p):
    """« Le sujet : « Cela me fait plaisir. » » — a pronoun subject before an object pronoun."""
    if rng.random() < 0.35:
        subj = pick(rng, ["Cela", "Ça"])
        obj = pick(rng, sorted(PRON_OBJ_PRED))
        pred = pick(rng, PRON_OBJ_PRED[obj])
        if obj in ("me", "te") and fr.starts_with_vowel(pred):
            obj, text = obj[0] + "'", "%s %s'%s." % (subj, obj[0], pred)
        else:
            text = "%s %s %s." % (subj, obj, pred)
        return {"prompt": "Le sujet : « %s »" % text, "options": in_order(text, subj, [obj, pred])}
    s = pronoun_subject(rng)
    v = fr.verb(pick(rng, ["aider", "regarder", "écouter", "chercher", "attendre", "appeler", "réveiller"]))
    form = fr.conjugate(v, "present", s.person)
    objs = {0: ["te", "les", "vous"], 1: ["me", "nous", "les"], 2: ["me", "te", "nous", "vous", "les"],
            3: ["te", "vous", "les"], 4: ["me", "nous", "les"], 5: ["me", "te", "nous", "vous", "les"]}[s.person]
    o = pick(rng, objs)
    if fr.starts_with_vowel(form) and o in ("me", "te"):
        o_text, verb_part = o[0] + "'", o[0] + "'" + form
    else:
        o_text, verb_part = o, "%s %s" % (o, form)
    subj_text = ucfirst_subject(s)
    text = "%s %s." % (subj_text, verb_part)
    return {"prompt": "Le sujet : « %s »" % text, "options": in_order(text, subj_text, [o_text, form])}


# ----------------------------------------------------------------------------- unit 2: le complément de phrase
SI_CLAUSES = ["Si tu veux", "Si tu as le temps", "S'il fait beau", "S'il neige", "Si la pluie cesse",
              "Si nous avons le temps", "S'il ne pleut pas", "Si tu es d'accord"]
SUBS_END = ["quand il fait beau", "quand il pleut", "lorsque la cloche sonne", "lorsqu'il neige",
            "dès que le soleil se lève", "parce qu'il pleut", "parce qu'il fait froid", "quand il fait noir"]


def bare_sub(sub):
    """« quand il fait beau » → « il fait beau »."""
    for conj in ("parce qu'", "lorsqu'", "dès que ", "quand ", "lorsque "):
        if sub.startswith(conj):
            return sub[len(conj):]
    return sub


@register("fr_syntaxe.cp_pick")
def cp_pick(rng, p):
    """« Le complément de phrase : « … » » (``pos`` debut|fin, ``what`` time|place|adv|si|sub;
    ``hint`` for the « et cela se passe » test)."""
    pos, what = p.get("pos", "debut"), p.get("what", "time")
    if what == "si":
        si = pick(rng, SI_CLAUSES)
        persons = (3,) if " tu " in si + " " or si.startswith("Si nous") else (3, 4)
        s = pronoun_subject(rng, persons) if rng.random() < 0.5 else subject(rng, ("name", "kin"))
        c = clause(rng, s=s, transitive=rng.random() < 0.6, tense="futur")
        text = "%s, %s." % (si, low(core_text(c)))
        return {"prompt": "Le complément de phrase : « %s »" % text,
                "options": in_order(text, si, [low(s.text), gv(c)])}
    if what == "sub":
        sub = pick(rng, SUBS_END)
        s = pronoun_subject(rng, (0, 2, 3, 5)) if rng.random() < 0.5 else subject(rng, ("name",))
        c = clause(rng, s=s, transitive=False)
        main = cap(subject_verb(s, c["verb"]))
        text = "%s %s." % (main, sub)
        return {"prompt": "Le complément de phrase : « %s »" % text,
                "options": opts(sub, [main, bare_sub(sub)], [main, sub, bare_sub(sub)])}
    tense = "present" if p.get("hint") else pick(rng, ["present", "passe_compose", "futur"])
    c = clause(rng, transitive=rng.random() < 0.6 and not p.get("hint"), tense=tense)
    if what == "time":
        cp = time_cp(rng, tense, ("gn", "adv", "prep"))
    elif what == "place":
        cp = place_for(rng, c)
    else:
        cp = time_cp(rng, tense, ("gn", "adv", "prep"))
    text = sentence(c, cp, pos)
    shown = cap(cp) if pos == "debut" else cp
    subj = low(c["s"].text) if pos == "debut" else c["s"].text
    if pos == "fin":
        wrongs = [subj, c["obj"]] if c["obj"] else [subj, c["verb"]]
    else:
        wrongs = [subj, gv(c)]
    v = {"prompt": "Le complément de phrase : « %s »" % text, "options": in_order(text, shown, wrongs)}
    if p.get("hint"):
        v["hint"] = "Essaie : %s, et cela se passe %s." % (sentence(c)[:-1], cp)
    return v


@register("fr_syntaxe.cp_move")
def cp_move(rng, p):
    """« Déplace le complément de phrase : « Il neige depuis lundi. » »."""
    tense = pick(rng, ["present", "passe_compose"])
    c = clause(rng, transitive=rng.random() < 0.5, tense=tense, subj_kinds=("name", "gn", "kin"))
    cp = time_cp(rng, tense, ("gn", "prep")) if rng.random() < 0.6 else place_for(rng, c)
    text = sentence(c, cp, "fin")
    right = sentence(c, cp, "debut")
    s = c["s"]
    rest = (" " + c["obj"]) if c["obj"] else ""
    wrong1 = "%s %s%s %s." % (cap(c["verb"]), low(s.text), rest, cp)
    wrong2 = "%s %s %s%s." % (s.text, cp, c["verb"], rest)
    return {"prompt": "Déplace le complément de phrase : « %s »" % text,
            "options": opts(right, [wrong1, wrong2], [wrong1, right, wrong2])}


def scene_sentence(rng, meaning):
    """(sentence core, complément de phrase) with a complément of that meaning."""
    if meaning in ("cause", "but"):
        idx = 3 if meaning == "cause" else 4
        inf, refl, rest, causes, goals = pick(rng, [sc for sc in SCENES if sc[idx]])
        cp = pick(rng, CAUSES[pick(rng, causes)]) if meaning == "cause" else pick(rng, goals)
        if cp in REFLEXIVE_GOALS or rng.random() < 0.6:
            s = subject(rng, ("name", "kin"))
        else:
            s = pronoun_subject(rng, (2, 3, 5))
        form = fr.conjugate(fr.verb(inf), "present", s.person)
        if refl:
            r = ["me", "te", "se", "nous", "vous", "se"][s.person]
            form = (r[0] + "'" + form) if fr.starts_with_vowel(form) and len(r) == 2 else "%s %s" % (r, form)
        return fr.clean("%s %s %s" % (ucfirst_subject(s), form, rest)), cp
    c = clause(rng, transitive=rng.random() < 0.5, subj_kinds=("name", "gn", "kin"))
    if meaning == "temps":
        cp = time_cp(rng, "present", ("gn", "prep", "sub"))
    else:
        cp = pick(rng, PLACE_ADV[:2]) if rng.random() < 0.15 else place_for(rng, c)
    return core_text(c), cp


@register("fr_syntaxe.cp_meaning")
def cp_meaning(rng, p):
    """« Quel sens ? « … » » — lieu, temps, but or cause (``meaning``), at ``pos``."""
    meaning = p.get("meaning", "temps")
    pos = p.get("pos") or pick(rng, ["debut", "fin"])
    core, cp = scene_sentence(rng, meaning)
    if pos == "debut":
        text = "%s, %s." % (cap(cp), low(core))
    else:
        text = "%s %s." % (cap(core), cp)
    order = p.get("order", "lieu,temps,but,cause").split(",")
    return {"prompt": "Quel sens ? « %s »" % text, "options": opts(meaning, order, order)}


@register("fr_syntaxe.cp_class")
def cp_class(rng, p):
    """« Dans « Hier, Zoé a gagné. », « Hier » est… » un groupe du nom / un adverbe / un verbe."""
    kind = p.get("kind", "adv")
    tense = pick(rng, ["present", "passe_compose", "futur"])
    cp = time_cp(rng, tense, ("adv",) if kind == "adv" else ("gn",))
    c = clause(rng, transitive=rng.random() < 0.5, tense=tense)
    text = sentence(c, cp, "debut")
    right = "un adverbe" if kind == "adv" else "un groupe du nom"
    order = ["un groupe du nom", "un adverbe", "un verbe"]
    return {"prompt": "Dans « %s », « %s » est…" % (text, cap(cp)), "options": opts(right, order, order)}


# ----------------------------------------------------------------------------- unit 3: les types de phrases
def imperative_gv(rng, person):
    """An imperative verb for tu / nous / vous with its object (possessive agreed)."""
    vs = [v for v in verbs_for({"person", "kid", "animate"}, True) if v.inf not in ("entendre", "voir", "perdre", "oublier")]
    v = pick(rng, vs)
    form = fr.imperatif(v, person)
    gn = obj_gn(rng, v, Subj("x", person, "m", set()), dets=("def", "poss"))[0]
    return v, form, gn.text


QWORDS = {"lieu": "Où", "moment": "Quand", "cause": "Pourquoi", "manière": "Comment"}


def question(rng, form):
    """A question: ``estceque`` (Est-ce que…), ``inversion`` (Ranges-tu…), ``mot`` (Où vas-tu…)."""
    if form == "estceque":
        s = pronoun_subject(rng, (1, 3, 4)) if rng.random() < 0.5 else subject(rng, ("name", "gn", "kin"))
    else:
        s = pronoun_subject(rng, (1, 4))
    trans = rng.random() < 0.6
    v = pick(rng, [v for v in verbs_for(s.cats, trans) if v.inf != "lever"])
    form_v = fr.conjugate(v, "present", s.person)
    obj = obj_gn(rng, v, s, dets=("def", "poss"))[0].text if trans else ""
    if form == "estceque":
        core = low(fr.clean("%s %s" % (subject_verb(s, form_v), obj)))
        lead = "Est-ce qu'" if fr.starts_with_vowel(core) else "Est-ce que "
        return "%s%s ?" % (lead, core)
    inv = inverted(form_v, s.text)
    if form == "mot":
        return fr.clean("%s %s %s" % (pick(rng, list(QWORDS.values())), inv, obj)) + " ?"
    return fr.clean("%s %s" % (cap(inv), obj)) + " ?"


@register("fr_syntaxe.type")
def ptype(rng, p):
    """« Le type : « … » » — déclaratif / interrogatif / impératif (``type`` decl|int|imp;
    ``form`` estceque|inversion|mot for a question; ``order``)."""
    t = p.get("type", "decl")
    order = p.get("order", ",".join(TYPES)).split(",")
    if t == "imp":
        person = int(p.get("person") or pick(rng, [1, 3, 4]))
        _v, form, obj = imperative_gv(rng, person)
        text = "%s %s%s" % (cap(form), obj, pick(rng, [".", " !"]))
        right = "impératif"
    elif t == "int":
        text = question(rng, p.get("form") or pick(rng, ["estceque", "inversion", "mot"]))
        right = "interrogatif"
    else:
        c = clause(rng, transitive=rng.random() < 0.7)
        text = sentence(c, place_for(rng, c) if rng.random() < 0.3 else None)
        right = "déclaratif"
    return {"prompt": "Le type : « %s »" % text, "options": opts(right, order, order)}


@register("fr_syntaxe.which_sentence")
def which_sentence(rng, p):
    """« Quelle phrase n'a pas de sujet ? / est impérative ? / est interrogative ? » — the
    same groupe verbe written three ways (``ask`` nosubj|imp|int, ``person`` tu|nous|vous)."""
    ask = p.get("ask", "nosubj")
    person = {"tu": 1, "nous": 3, "vous": 4}[p.get("person") or pick(rng, ["tu", "nous", "vous"])]
    v, imp, obj = imperative_gv(rng, person)
    pres = fr.conjugate(v, "present", person)
    pron = fr.subject_pronoun(person)
    decl = fr.clean("%s %s %s" % (cap(pron), pres, obj)) + "."
    imp_s = fr.clean("%s %s" % (cap(imp), obj)) + "."
    inter = fr.clean("%s %s" % (cap(inverted(pres, pron)), obj)) + " ?"
    prompts = {"nosubj": "Quelle phrase n'a pas de sujet ?", "imp": "Quelle phrase est impérative ?",
               "int": "Quelle phrase est interrogative ?"}
    right = inter if ask == "int" else imp_s
    return {"prompt": prompts[ask], "options": opts(right, [decl, imp_s, inter], [decl, imp_s, inter])}


@register("fr_syntaxe.hidden_subject")
def hidden_subject(rng, p):
    """« Le sujet caché de « Mangez vos légumes. » est… » nous / vous / tu (``person``)."""
    who = p.get("person", "vous")
    _v, imp, obj = imperative_gv(rng, {"tu": 1, "nous": 3, "vous": 4}[who])
    text = fr.clean("%s %s" % (cap(imp), obj)) + pick(rng, [".", " !"])
    order = ["nous", "vous", "tu"]
    return {"prompt": "Le sujet caché de « %s » est…" % text, "options": opts(who, order, order)}


@register("fr_syntaxe.imp_punct")
def imp_punct(rng, p):
    """« Quelle phrase impérative est bien ponctuée ? » « Range ta chambre ! » (not
    « Ranges-tu ta chambre ! », not « Range ta chambre ? »)."""
    v, imp, obj = imperative_gv(rng, 1)
    pres = fr.conjugate(v, "present", 1)
    right = fr.clean("%s %s" % (cap(imp), obj)) + " !"
    w1 = fr.clean("%s-tu %s" % (cap(pres), obj)) + " !"
    w2 = fr.clean("%s %s" % (cap(imp), obj)) + " ?"
    return {"prompt": "Quelle phrase impérative est bien ponctuée ?", "options": opts(right, [w1, w2], [w1, right, w2])}


@register("fr_syntaxe.inverted_subject")
def inverted_subject(rng, p):
    """« Dans « Joues-tu au soccer ? », le sujet est… » — the pronoun after the verb."""
    s = pronoun_subject(rng, (1, 2, 3, 4, 5))
    c = clause(rng, s=s, transitive=True)
    text = "%s %s ?" % (cap(inverted(c["verb"], s.text)), c["obj"])
    return {"prompt": "Dans « %s », le sujet est…" % text,
            "options": opts(s.text, [cap(c["verb"]), c["obj"]], [cap(c["verb"]), c["obj"], s.text])}


@register("fr_syntaxe.imp_gv")
def imp_gv(rng, p):
    """« Le groupe verbe : « Après le souper, range tes jouets. » » (an imperative sentence)."""
    _v, imp, obj = imperative_gv(rng, pick(rng, [1, 3, 4]))
    cp = time_cp(rng, "present", ("prep", "gn"))
    g = "%s %s" % (imp, obj)
    text = "%s, %s." % (cap(cp), g)
    return {"prompt": "Le groupe verbe : « %s »" % text, "options": in_order(text, g, [cap(cp), obj])}


@register("fr_syntaxe.excl_decl")
def excl_decl(rng, p):
    """« Le type : « Tu n'aimes pas le chocolat ! » » — déclaratif, even with a « ! »."""
    s = pronoun_subject(rng)
    c = clause(rng, s=s, transitive=True, obj_dets=("def", "poss"))
    neg_ = negate(c["verb"], pick(rng, ["pas", "plus", "jamais"]))
    text = "%s %s %s !" % (ucfirst_subject(s), neg_, c["obj"])
    return {"prompt": "Le type : « %s »" % text, "options": opts("déclaratif", TYPES, TYPES),
            "hint": "Il y a un sujet (%s) et ce n'est pas une question : c'est une phrase déclarative, même avec un !"
                    % s.text}


# ----------------------------------------------------------------------------- unit 4: la phrase interrogative
@register("fr_syntaxe.estceque")
def estceque(rng, p):
    """« ___ tu aimes le sirop d'érable ? » Est-ce que / Est-ce qu' (``vowel`` 0|1)."""
    vowel = p.get("vowel", "0") == "1"
    s = None
    for _i in range(80):
        s = pronoun_subject(rng, (2, 5) if vowel else (1, 3, 4)) if rng.random() < 0.5 else \
            subject(rng, ("name", "gn", "kin"))
        if fr.starts_with_vowel(s.text) == vowel:
            break
    c = clause(rng, s=s, transitive=rng.random() < 0.7)
    rest = gv(c)
    if rng.random() < 0.3:
        rest += " " + time_cp(rng, "present", ("gn",))
    prompt = "___ %s %s ?" % (low(s.text), rest)
    if vowel:
        return {"prompt": prompt, "options": opts("Est-ce qu'", ["Est-ce que", "Qu'est-ce qu'"],
                                                  ["Est-ce que", "Est-ce qu'", "Qu'est-ce qu'"])}
    return {"prompt": prompt, "options": opts("Est-ce que", ["Est-ce", "Qu'est-ce que"],
                                              ["Est-ce", "Est-ce que", "Qu'est-ce que"])}


AVOIR_RESTS = ["faim", "soif", "froid", "chaud", "peur", "sommeil", "raison", "un chien", "un chat", "un vélo",
               "une nouvelle tuque", "le temps", "mal à la tête", "un rhume", "un nouveau ballon", "hâte"]


@register("fr_syntaxe.inversion")
def inversion(rng, p):
    """« Inverse le sujet » / « Quelle question est bien écrite ? » — the trait d'union, and
    the -t- between two vowels (``t``: 0 none, il, elle, avoir; ``mode`` pick|write)."""
    t = p.get("t", "0")
    if t == "0":
        s = pronoun_subject(rng, (1, 3, 4))
        c = clause(rng, s=s, transitive=True)
        form, rest = c["verb"], c["obj"]
        if rng.random() < 0.3:
            rest += " " + time_cp(rng, "present", ("gn",))
        right = "%s-%s %s ?" % (cap(form), s.text, rest)
        w1 = "%s %s %s ?" % (cap(form), s.text, rest)
        w2 = "%s-%s %s ?" % (cap(s.text), form, rest)
        if p.get("mode") == "write":
            return {"prompt": "Quelle question est bien écrite ?", "options": opts(right, [w1, w2], [right, w1, w2])}
        decl = "%s %s %s." % (cap(s.text), form, rest)
        return {"prompt": "Inverse le sujet : « %s »" % decl, "options": opts(right, [w1, w2], [w1, w2, right])}
    if t == "avoir":
        pron, form, rest = pick(rng, ["il", "elle", "on"]), "a", pick(rng, AVOIR_RESTS)
    else:
        pron = t
        s = Subj(pron, 2, "f" if pron == "elle" else "m", {"person", "kid", "animate"})
        v = pick(rng, [v for v in verbs_for(s.cats, None) if v.group == "er" or v.inf in ("aller", "ouvrir")])
        form = fr.conjugate(v, "present", 2)
        if v.transitive:
            rest = obj_gn(rng, v, s, dets=("def", "poss"))[0].text
        elif v.inf in ("tomber", "rêver", "crier", "rester"):
            rest = time_cp(rng, "present", ("gn",))
        else:
            rest = place_for(rng, {"v": v, "s": s})
    decl = "%s %s %s." % (cap(pron), form, rest)
    right = "%s-t-%s %s ?" % (cap(form), pron, rest)
    w1 = "%s-%s %s ?" % (cap(form), pron, rest)
    w2 = "%s-t'%s %s ?" % (cap(form), pron, rest)
    order = [right, w1, w2] if t == "avoir" else ([w1, w2, right] if t == "elle" else [w1, right, w2])
    return {"prompt": "Inverse le sujet : « %s »" % decl, "options": opts(right, [w1, w2], order)}


@register("fr_syntaxe.qword")
def qword(rng, p):
    """« Quel mot demande un lieu ? « ___ joues-tu ? » » — the question word for a meaning."""
    meaning = p.get("meaning", "lieu")
    names = {"lieu": "un lieu", "moment": "un moment", "cause": "une cause", "manière": "une manière"}
    s = pronoun_subject(rng, (1, 4))
    trans = rng.random() < 0.5
    v = pick(rng, [v for v in verbs_for(s.cats, trans) if v.inf != "lever"])
    form = fr.conjugate(v, "present", s.person)
    obj = obj_gn(rng, v, s, dets=("def", "poss"))[0].text if trans else ""
    q = fr.clean("___ %s %s" % (inverted(form, s.text), obj)) + " ?"
    right = QWORDS[meaning]
    order = ["Où", "Quand", "Pourquoi", "Comment", "Qui"]
    others = [w for w in order if w != right]
    rng.shuffle(others)
    return {"prompt": "Quel mot demande %s ? « %s »" % (names[meaning], q),
            "options": opts(right, others[:int(p.get("k", "3")) - 1], order)}


@register("fr_syntaxe.qui_que")
def qui_que(rng, p):
    """« ___ a mangé ma pomme ? » Qui / Que / Où (a person did it)."""
    s = Subj("Qui", 2, "m", {"person", "kid", "animate"})
    v = pick(rng, [v for v in verbs_for(s.cats, True) if v.aux == "avoir"])
    obj = obj_gn(rng, v, Subj("x", 0, "m", set()), dets=("poss", "def"))[0].text
    form = fr.compound(v, "passe_compose", 2) if rng.random() < 0.6 else fr.conjugate(v, "present", 2)
    return {"prompt": "___ %s %s ?" % (form, obj), "options": opts("Qui", ["Que", "Où"], ["Qui", "Que", "Où"])}


QUI_THINGS = [("fait ce bruit", "p"), ("sent si bon", "p"), ("bouge sous le lit", "p"), ("est tombé", "pc"),
              ("a cassé la vitre", "pc"), ("brille dans le ciel", "p"), ("t'a réveillé", "pc"), ("te fait peur", "p"),
              ("t'a fait rire", "pc"), ("bloque la porte", "p"), ("t'inquiète", "p"), ("a renversé le lait", "pc"),
              ("fait tant de fumée", "p"), ("s'est passé", "pc"), ("t'a surpris", "pc"), ("cogne à la fenêtre", "p")]
QUI_CP = {"p": ["", " dans la cuisine", " dans le jardin", " maintenant", " ce matin"],
          "pc": ["", " ce matin", " cette nuit", " hier soir", " dans la cuisine"]}


@register("fr_syntaxe.quest_ce_qui")
def quest_ce_qui(rng, p):
    """« ___ t'a réveillé ce matin ? » Qu'est-ce qui (a thing is the subject)."""
    pred, t = pick(rng, QUI_THINGS)
    cp = pick(rng, QUI_CP[t])
    return {"prompt": "___ %s%s ?" % (pred, cp),
            "options": opts("Qu'est-ce qui", ["Qu'est-ce que", "Quand"], ["Qu'est-ce que", "Qu'est-ce qui", "Quand"])}


@register("fr_syntaxe.question_focus")
def question_focus(rng, p):
    """« Sur quoi porte la question ? » — le sujet (Qui…), le complément de phrase (Quand,
    Où, Pourquoi…), l'attribut (Comment est…), le complément direct (Que…), indirect (À qui…)."""
    focus = p.get("focus", "sujet")
    order = p.get("order", "le sujet,l'attribut du sujet,le complément de phrase").split(",")
    if focus == "sujet":
        c = clause(rng, s=Subj("Qui", 2, "m", {"person", "kid", "animate"}), transitive=rng.random() < 0.6)
        q = fr.clean("Qui %s %s" % (c["verb"], c["obj"])) + " ?"
        right = "le sujet"
    elif focus == "cp":
        s = pronoun_subject(rng, (1, 4))
        v = pick(rng, verbs_for(s.cats, False))
        q = "%s %s ?" % (pick(rng, ["Quand", "Où", "Pourquoi"]),
                         inverted(fr.conjugate(v, pick(rng, ["present", "futur"]), s.person), s.text))
        right = "le complément de phrase"
    elif focus == "attr":
        n = pick(rng, fr.nouns_in("place", "animal", "clothing", "food"))
        if n.cats & {"place", "animal"}:
            num, det = "s", "def"
        else:
            num, det = pick(rng, ["s", "p"]), pick(rng, ["def", "poss2", "poss5"])
        gn = fr.GN(n, num, det)
        q = "Comment %s %s ?" % ("sont" if num == "p" else "est", gn.text)
        right = "l'attribut du sujet"
    elif focus == "cd":
        s = pronoun_subject(rng, (1, 4))
        v = pick(rng, [v for v in verbs_for(s.cats, True)
                       if v.inf not in ("aider", "écouter", "appeler", "promener", "attendre")])
        inv = inverted(fr.conjugate(v, "present", s.person), s.text)
        q = ("Qu'%s ?" if fr.starts_with_vowel(inv) else "Que %s ?") % inv
        right = "le complément direct"
    else:
        s = pronoun_subject(rng, (1, 4))
        poss = {"ton": "ton" if s.person == 1 else "votre", "ta": "ta" if s.person == 1 else "votre"}
        inf = pick(rng, CI_VERBS + ["penser", "prêter %s vélo" % poss["ton"], "donner ce cadeau",
                                    "montrer %s dessin" % poss["ton"], "écrire cette lettre",
                                    "prêter %s tuque" % poss["ta"], "apporter ces fleurs", "lancer la balle",
                                    "rendre ce livre", "téléphoner ce soir", "dire bonjour"])
        verb, _sp, rest = inf.partition(" ")
        inv = inverted(fr.conjugate(fr.verb(verb), "present", s.person), s.text)
        q = fr.clean("À qui %s %s" % (inv, rest)) + " ?"
        right = "le complément indirect"
    return {"prompt": "Sur quoi porte la question ? « %s »" % q, "options": opts(right, order, order)}


# ----------------------------------------------------------------------------- unit 5: la phrase négative
def clause_starting(rng, vowel, transitive=True):
    c = None
    for _i in range(100):
        c = clause(rng, transitive=transitive, subj_kinds=("name", "gn", "kin"), obj_dets=("def", "poss"))
        if fr.starts_with_vowel(c["verb"]) == vowel:
            return c
    return c


@register("fr_syntaxe.neg")
def neg(rng, p):
    """Negation cards (``kind``): first (n' before a vowel), ne_slot (« Il ___ joue plus »),
    rien (Je n'entends rien.), plus (encore → ne… plus), rien_neg (quelque chose → ne… rien),
    jamais (ne… ___ jamais), pc (n'a pas fini), which (the negation is « ne… jamais »)."""
    kind = p.get("kind", "first")
    if kind == "first":
        c = clause_starting(rng, True)
        s = c["s"].text
        right = "%s n'%s pas %s." % (s, c["verb"], c["obj"])
        w1 = "%s %s pas %s." % (s, c["verb"], c["obj"])
        w2 = "%s ne %s pas %s." % (s, c["verb"], c["obj"])
        return {"prompt": "La négation de « %s »" % sentence(c), "options": opts(right, [w1, w2], [w1, right, w2])}
    if kind == "neslot":
        c = clause_starting(rng, False, transitive=rng.random() < 0.5)
        word = pick(rng, ["plus", "pas", "jamais"])
        rest = c["obj"] or place_for(rng, c)
        return {"prompt": fr.clean("%s ___ %s %s %s" % (c["s"].text, c["verb"], word, rest)) + ".",
                "options": opts("ne", ["n'", "ne pas"], ["ne", "n'", "ne pas"])}
    if kind in ("rien", "rienneg"):
        s = pronoun_subject(rng) if rng.random() < 0.6 else subject(rng, ("name", "kin"))
        inf = pick(rng, ["entendre", "voir", "trouver", "manger", "acheter", "dire", "comprendre", "chercher",
                         "oublier", "apporter", "préparer", "regarder"])
        form = fr.conjugate(fr.verb(inf), "present", s.person)
        subj = ucfirst_subject(s)
        right = "%s %s." % (subj, negate(form, "rien"))
        plain = "%s rien." % subject_verb(Subj(subj, s.person, s.gender, s.cats), form)
        double = "%s %s." % (subj, negate(form, "pas rien"))
        if kind == "rien":
            return {"prompt": "Quelle phrase est bien écrite ?", "options": opts(right, [plain, double], [plain, right, double])}
        pos = "%s quelque chose." % subject_verb(Subj(subj, s.person, s.gender, s.cats), form)
        return {"prompt": "La négation de « %s »" % pos, "options": opts(right, [plain, double], [right, plain, double])}
    if kind == "plus":
        c = clause(rng, transitive=rng.random() < 0.4, subj_kinds=("name", "gn", "kin"), obj_dets=("def", "poss"))
        s = c["s"].text
        rest = (" " + c["obj"]) if c["obj"] else ""
        text = "%s %s encore%s." % (s, c["verb"], rest)
        right = "%s %s%s." % (s, negate(c["verb"], "plus"), rest)
        w1 = "%s %s plus%s." % (s, c["verb"], rest)
        w2 = "%s %s%s." % (s, negate(c["verb"], "encore"), rest)
        return {"prompt": "La négation de « %s »" % text, "options": opts(right, [w1, w2], [w1, w2, right])}
    if kind == "jamais":
        c = clause(rng, transitive=False, subj_kinds=("name", "gn", "kin"))
        ne = "n'" if fr.starts_with_vowel(c["verb"]) else "ne "
        return {"prompt": "%s %s%s ___." % (c["s"].text, ne, c["verb"]),
                "options": opts("jamais", ["personne", "aucun"], ["personne", "jamais", "aucun"])}
    if kind == "pc":
        s = pronoun_subject(rng) if rng.random() < 0.5 else subject(rng, ("name", "kin", "gn"))
        c = clause(rng, s=s, transitive=rng.random() < 0.5, tense="passe_compose", obj_dets=("def", "poss"))
        aux, pp = c["verb"].split(" ")
        rest = (" " + c["obj"]) if c["obj"] else ""
        subj = ucfirst_subject(s)
        pos = subject_verb(Subj(subj, s.person, s.gender, s.cats), c["verb"]) + rest + "."
        right = "%s n'%s pas %s%s." % (subj, aux, pp, rest)
        w1 = "%s n'%s %s pas%s." % (subj, aux, pp, rest)
        w2 = "%s pas %s%s." % (subject_verb(Subj(subj, s.person, s.gender, s.cats), aux), pp, rest)
        return {"prompt": "La négation de « %s »" % pos, "options": opts(right, [w1, w2], [w1, w2, right])}
    word = pick(rng, ["pas", "plus", "jamais", "rien"])
    c = clause_starting(rng, False, transitive=word != "rien" and rng.random() < 0.6)
    if word == "rien" and c["obj"]:
        c = dict(c, obj="")
    rest = (" " + c["obj"]) if c["obj"] else ""
    if word == "rien" and not c["v"].transitive:
        word = pick(rng, ["pas", "plus", "jamais"])
    text = "%s %s%s." % (c["s"].text, negate(c["verb"], word), rest)
    return {"prompt": "Dans « %s », la négation est…" % text,
            "options": opts("ne… %s" % word, [word, "ne"], [word, "ne… %s" % word, "ne"])}


AUCUN_FRAMES = ["Il ne reste ___ %s.", "Je ne vois ___ %s.", "Il n'y a ___ %s ici.", "Nous n'avons trouvé ___ %s.",
                "Elle n'a acheté ___ %s.", "Tu n'as oublié ___ %s.", "Il n'y a ___ %s dans la boîte."]


@register("fr_syntaxe.aucun")
def aucun(rng, p):
    """« Il ne reste ___ biscuit. » aucun / aucune (the noun's gender, ``gender`` m|f)."""
    g = p.get("gender", "m")
    n = pick(rng, [n for n in fr.nouns_in("object", "food", "toy", "clothing") if n.gender == g and n.sing != n.plur])
    frame = pick(rng, AUCUN_FRAMES)
    if g == "m":
        return {"prompt": frame % n.sing, "options": opts("aucun", ["aucune", "aucuns"], ["aucun", "aucune", "aucuns"])}
    return {"prompt": frame % n.sing, "options": opts("aucune", ["aucun", "aucunes"], ["aucun", "aucune", "aucunes"])}


CONSIGNES = ["courir", "crier", "sauter sur le lit", "toucher les fils", "toucher la vitre", "entrer sans frapper",
             "entrer avec des bottes", "manger en classe", "parler fort", "marcher sur le gazon",
             "nourrir les animaux", "ouvrir la fenêtre", "jeter les papiers par terre", "dépasser la ligne",
             "plonger", "laisser la porte ouverte", "courir dans le corridor", "grimper aux arbres",
             "lancer de balles de neige", "se pencher par la fenêtre", "boire l'eau du lac", "flatter le chien",
             "déranger", "fumer", "nager seul", "toucher les œuvres", "utiliser le téléphone", "oublier le casque",
             "bouger pendant la photo", "cueillir les fleurs", "parler pendant le film", "écrire sur les murs",
             "monter sur la table", "manger dans l'autobus", "éteindre l'ordinateur", "gaspiller l'eau",
             "laisser traîner les bottes", "ouvrir avant Noël"]


@register("fr_syntaxe.neg_infinitive")
def neg_infinitive(rng, p):
    """« Quelle consigne est bien écrite ? » Ne pas courir. (both words before the infinitive)."""
    first, _sp, rest = pick(rng, CONSIGNES).partition(" ")
    if first == "se":
        r2, _sp2, rest2 = rest.partition(" ")
        first, rest = "se " + r2, rest2
    rest = (" " + rest) if rest else ""
    right = "Ne pas %s%s." % (first, rest)
    if first.startswith("se "):
        w1 = "Ne se %s pas%s." % (first[3:], rest)
    else:
        w1 = "Ne %s pas%s." % (first, rest)
    w2 = "Pas %s%s." % (first, rest)
    return {"prompt": "Quelle consigne est bien écrite ?", "options": opts(right, [w1, w2], [right, w1, w2])}


@register("fr_syntaxe.neg_subject")
def neg_subject(rng, p):
    """A negative word as subject keeps only « ne »: « Personne ___ venu. » / « Rien ___
    fonctionne. » / « Aucun joueur ___ blessé. » (``kind``)."""
    kind = p.get("kind", "personne")
    if kind == "personne":
        cps = {"venir": [" à la fête", " à l'heure", " ce matin", " hier"],
               "arriver": [" à l'heure", " avant moi", " ce matin", " en retard"],
               "partir": [" avant la fin", " tôt", " hier", " sans dire au revoir"],
               "tomber": [" ce matin", " sur la glace", " hier"],
               "rester": [" après le souper", " jusqu'à la fin", " hier soir"],
               "sortir": [" pendant la tempête", " ce matin", " hier soir"],
               "entrer": [" sans frapper", " ce matin", " par la fenêtre"],
               "revenir": [" hier", " avant midi", " de la plage"]}
        v = fr.verb(pick(rng, sorted(cps)))
        cp = pick(rng, [""] + cps[v.inf])
        return {"prompt": "Personne ___ %s%s." % (v.pp, cp),
                "options": opts("n'est", ["n'est pas", "est"], ["n'est pas", "n'est", "est"])}
    if kind == "rien":
        preds = {"fonctionne": [" ce matin", " aujourd'hui", " dans cette maison"],
                 "marche": [" ce matin", " aujourd'hui", " comme prévu"],
                 "bouge": [" dans la forêt", " dans le jardin", " sous le lit"],
                 "change": [" ici", " dans ce village", " depuis l'été"],
                 "pousse": [" dans le jardin", " dans ce pot", " en hiver"],
                 "presse": [" aujourd'hui", " ce matin", " pour l'instant"],
                 "sort": [" de la boîte", " du chapeau", " de la cheminée"],
                 "brille": [" dans le ciel", " ce soir", " dans la nuit"],
                 "manque": [" dans mon sac", " sur la table", " pour la fête"],
                 "traîne": [" dans ta chambre", " sur le plancher", " dans le salon"]}
        pred = pick(rng, sorted(preds))
        cp = pick(rng, [""] + preds[pred]) if pred not in ("pousse", "sort", "traîne", "manque") else pick(rng, preds[pred])
        return {"prompt": "Rien ___ %s%s." % (pred, cp), "options": opts("ne", ["ne pas", "pas"], ["ne pas", "pas", "ne"])}
    n = pick(rng, [n for n in fr.nouns() if n.cats & {"person", "animal", "clothing", "vehicle", "toy"}
                   and n.sing != n.plur and "family" not in n.cats])
    if n.cats & {"person", "animal"}:
        adj = pick(rng, fr.adjectives_in("feeling"))
    else:
        adj = pick(rng, [a for a in fr.adjectives_in("state", "color", "age") if not a.pre])
    det = "Aucun" if n.gender == "m" else "Aucune"
    return {"prompt": "%s %s ___ %s." % (det, n.sing, adj.form(n.gender, "s")),
            "options": opts("n'est", ["est", "n'est pas"], ["n'est", "est", "n'est pas"])}


@register("fr_syntaxe.rien_pc")
def rien_pc(rng, p):
    """« Nous n'avons ___ vu. » rien (before the participle) / aucun / personne."""
    s = pronoun_subject(rng) if rng.random() < 0.6 else subject(rng, ("name", "kin"))
    v = fr.verb(pick(rng, ["voir", "manger", "entendre", "trouver", "acheter", "dire", "faire", "comprendre",
                           "oublier", "préparer", "apporter", "lire", "écrire", "perdre"]))
    aux = fr.conjugate(fr.verb("avoir"), "present", s.person)
    return {"prompt": "%s n'%s ___ %s." % (ucfirst_subject(s), aux, v.pp),
            "options": opts("rien", ["aucun", "personne"], ["aucun", "rien", "personne"])}


# ----------------------------------------------------------------------------- unit 6: la virgule
CP_LONG = {
    "temps": ["Demain matin", "Après le souper", "Ce soir", "Tous les matins", "Pendant les vacances", "Après l'école",
              "Le samedi matin", "Chaque dimanche", "Avant le dîner", "Au printemps", "Pendant la récréation",
              "Dans une heure"],
    "lieu": ["À la cabane à sucre", "Au bord du lac", "Dans la cour d'école", "Au parc du quartier",
             "Dans le jardin de ma tante", "Au chalet de mon oncle", "Sur la plage", "Près de la rivière",
             "Derrière la maison", "Dans la cuisine"],
}
CP_TENSE = {"Demain matin": "futur", "Ce soir": "futur", "Dans une heure": "futur"}


def short_subject(rng):
    return pronoun_subject(rng) if rng.random() < 0.5 else subject(rng, ("name",))


def split_sv(sv):
    """« nous partirons » → (« nous », « partirons »); « j'arrive » → (« j'arrive », « »)."""
    if sv.startswith("j'"):
        return sv, ""
    a, _sp, b = sv.partition(" ")
    return a, b.split(" ")[0]


@register("fr_syntaxe.comma_where")
def comma_where(rng, p):
    """« Où va la virgule ? « Demain matin nous partirons. » » — after the complément de
    phrase placed first (``what`` temps|lieu)."""
    what = p.get("what") or pick(rng, ["temps", "lieu"])
    cp = pick(rng, CP_LONG[what])
    tense = CP_TENSE.get(cp, "present")
    c = None
    for _i in range(30):
        s = short_subject(rng)
        if s.text.lower() == "je":
            continue
        c = clause(rng, s=s, transitive=rng.random() < 0.6, tense=tense)
        if c["v"].inf not in SPECIAL_PLACES or what == "temps":
            break
    s = c["s"]
    sv = subject_verb(Subj(low(s.text), s.person, s.gender, s.cats), c["verb"])
    first, verb_w = split_sv(sv)
    w1, wrest = cp.split(" ", 1)[0], cp.split(" ", 1)[1]
    text = fr.clean("%s %s %s" % (cp, sv, c["obj"])) + "."
    right = "%s, %s…" % (cp, first)
    wrong1 = "%s, %s %s…" % (w1, wrest, first)
    wrong2 = "%s %s, %s…" % (cp, first, verb_w)
    return {"prompt": "Où va la virgule ? « %s »" % text, "options": opts(right, [wrong1, wrong2], [right, wrong1, wrong2])}


@register("fr_syntaxe.comma_yesno")
def comma_yesno(rng, p):
    """« Faut-il une virgule ? » — yes after a complément de phrase placed first; no when it
    ends the sentence (``pos`` debut|fin|sub)."""
    pos = p.get("pos", "fin")
    if pos == "sub":
        core, cp = scene_sentence(rng, pick(rng, ["cause", "but"]))
        last = core.split(" ")[-1]
        yes = "Oui, après « %s »" % last
        return {"prompt": "Faut-il une virgule ? « %s %s. »" % (cap(core), cp), "options": opts("Non", [yes], ["Non", yes])}
    c = clause(rng, transitive=rng.random() < 0.5, subj_kinds=("name", "gn", "kin"))
    cp = time_cp(rng, "present", ("gn", "prep")) if rng.random() < 0.6 else place_for(rng, c)
    core = core_text(c)
    if pos == "fin":
        yes = "Oui, avant « %s »" % cp
        return {"prompt": "Faut-il une virgule ? « %s %s. »" % (cap(core), cp), "options": opts("Non", [yes], [yes, "Non"])}
    yes = "Oui, après « %s »" % cap(cp)
    return {"prompt": "Faut-il une virgule ? « %s %s. »" % (cap(cp), low(core)), "options": opts(yes, ["Non"], [yes, "Non"])}


SUBS_FIRST = ["Quand il pleut", "Quand il fait beau", "Lorsque la cloche sonne", "Si tu veux", "S'il fait beau",
              "Quand la neige tombe", "Lorsqu'il fait noir", "Si nous avons le temps", "Quand le soleil se lève",
              "S'il neige demain"]


@register("fr_syntaxe.comma_sub")
def comma_sub(rng, p):
    """« Où va la virgule ? « Quand il pleut je lis. » » — after the subordinate placed first
    (``style`` full|short)."""
    sub = pick(rng, SUBS_FIRST)
    tense = "futur" if sub.startswith(("Si ", "S'il")) else "present"
    c = None
    for _i in range(30):
        s = short_subject(rng)
        if s.text.lower() != "je":
            break
    c = clause(rng, s=s, transitive=False, tense=tense)
    sv = subject_verb(Subj(low(s.text), s.person, s.gender, s.cats), c["verb"])
    subj_w, verb_w = split_sv(sv)
    rest = (" " + c["obj"]) if c["obj"] else ""
    text = "%s %s%s." % (sub, sv, rest)
    sw0, swr = sub.split(" ", 1)
    if p.get("style", "full") == "full":
        right = "%s, %s%s." % (sub, sv, rest)
        w1 = "%s, %s %s%s." % (sw0, swr, sv, rest)
        w2 = "%s %s, %s%s." % (sub, subj_w, sv.split(" ", 1)[1], rest)
    else:
        right = "%s, %s…" % (sub, subj_w)
        w1 = "%s, %s %s…" % (sw0, swr, subj_w)
        w2 = "%s %s, %s…" % (sub, subj_w, verb_w)
    order = [w1, right, w2] if p.get("style", "full") == "full" else [w1, w2, right]
    return {"prompt": "Où va la virgule ? « %s »" % text, "options": opts(right, [w1, w2], order)}


@register("fr_syntaxe.comma_middle")
def comma_middle(rng, p):
    """« Où vont les virgules ? « Noah ce matin a raté le bus. » » — around a complément de
    phrase in the middle."""
    tense = pick(rng, ["present", "passe_compose"])
    s = subject(rng, ("name", "kin"))
    c = clause(rng, s=s, transitive=True, tense=tense)
    cp = time_cp(rng, tense, ("gn", "adv", "prep"))
    text = "%s %s %s %s." % (s.text, cp, c["verb"], c["obj"])
    right = "%s, %s, %s…" % (s.text, cp, c["verb"])
    w1 = "%s %s, %s…" % (s.text, cp, c["verb"])
    w2 = "%s, %s %s…" % (s.text, cp, c["verb"])
    return {"prompt": "Où vont les virgules ? « %s »" % text, "options": opts(right, [w1, w2], [right, w1, w2])}


PAIRS = [
    (["Il neige", "Il fait froid", "Le vent souffle", "La neige tombe"],
     ["les enfants mettent leur tuque", "le lac gèle", "nous restons à l'intérieur", "les routes sont glissantes",
      "le chat dort près du foyer"]),
    (["Il pleut", "L'orage gronde", "La pluie tombe fort"],
     ["le match est annulé", "nous jouons aux cartes", "les rues sont mouillées", "les oiseaux se cachent",
      "Léa prend son parapluie"]),
    (["Le soleil brille", "Il fait chaud", "C'est l'été"],
     ["les enfants se baignent", "la plage est pleine", "le chien dort à l'ombre", "nous mangeons dehors",
      "la crème glacée fond vite"]),
    (["La cloche sonne", "La récréation finit", "L'autobus arrive"],
     ["les élèves rentrent", "les amis se disent au revoir", "tout le monde se range", "Noah court vers la porte"]),
]


@register("fr_syntaxe.comma_two")
def comma_two(rng, p):
    """Two sentences joined by a comma: « Il neige, le vent souffle. » (``mode`` pick|where)."""
    firsts, seconds = pick(rng, PAIRS)
    a, b = pick(rng, firsts), pick(rng, seconds)
    aw0, awr = a.split(" ", 1)
    bw = b.split(" ")
    if p.get("mode", "pick") == "pick":
        right = "%s, %s." % (a, b)
        w1 = "%s %s." % (a, b)
        w2 = "%s, %s %s." % (aw0, awr, b)
        return {"prompt": "Quelle phrase est bien ponctuée ?", "options": opts(right, [w1, w2], [w1, right, w2])}
    right = "%s, %s…" % (a, bw[0])
    w1 = "%s, %s %s…" % (aw0, awr, bw[0])
    w2 = "%s %s, %s…" % (a, bw[0], bw[1])
    return {"prompt": "Où va la virgule ? « %s %s. »" % (a, b), "options": opts(right, [w1, w2], [w1, w2, right])}


SPEECH = ["J'arrive", "Je suis prêt", "Il fait beau", "On y va", "C'est mon tour", "J'ai gagné", "Le bus est là",
          "Je reviens tout de suite", "Ce n'est pas grave", "Tu as raison", "Je n'ai plus faim", "Merci beaucoup",
          "Le souper est prêt", "Je préfère le bleu", "Nous sommes en retard"]
SPEAK = ["dit", "répond", "annonce", "explique", "murmure", "ajoute"]


@register("fr_syntaxe.comma_speech")
def comma_speech(rng, p):
    """« Où va la virgule ? « J'arrive dit Emma. » » — before the incise after the words."""
    name, g = pick(rng, NAMES)
    sp = pick(rng, SPEECH)
    if g == "f" and sp == "Je suis prêt":
        sp = "Je suis prête"
    verb = pick(rng, SPEAK)
    right = "%s, %s %s." % (sp, verb, name)
    w1 = "%s %s, %s." % (sp, verb, name)
    return {"prompt": "Où va la virgule ? « %s %s %s. »" % (sp, verb, name),
            "options": opts(right, [w1, "Pas de virgule"], [right, w1, "Pas de virgule"])}


def incise_sentence(rng, who):
    """(subject GN, incise, rest) for « Ce jouet, dit-il, est à moi. »."""
    n = pick(rng, fr.nouns_in("toy", "food", "clothing", "pet", "vehicle"))
    gn = fr.GN(n, "s", pick(rng, ["dem", "def", "poss1"]))
    if who == "pron":
        inc = pick(rng, ["dit-il", "dit-elle", "répond-il", "explique-t-elle", "affirme-t-il", "ajoute-t-elle"])
    else:
        inc = "%s %s" % (pick(rng, ["dit", "répond", "affirme", "explique"]), pick(rng, NAMES)[0])
    if "food" in n.cats:
        adj = pick(rng, fr.adjectives_in("taste", "temp"))
    elif "pet" in n.cats:
        adj = pick(rng, fr.adjectives_in("feeling", "trait"))
    else:
        adj = pick(rng, [a for a in fr.adjectives_in("color", "state", "weight", "opinion") if not a.pre])
    a = adj.form(n.gender, "s")
    rest = pick(rng, ["est %s" % a, "est %s" % a, "est à moi", "semble %s" % a])
    return cap(gn.text), inc, rest


@register("fr_syntaxe.comma_incise")
def comma_incise(rng, p):
    """« Où vont les virgules ? « Ce jouet dit-il est à moi. » » (``who`` pron|name)."""
    gn, inc, rest = incise_sentence(rng, p.get("who", "pron"))
    verb = rest.split(" ")[0]
    right = "%s, %s, %s…" % (gn, inc, verb)
    w1 = "%s %s, %s…" % (gn, inc, verb)
    w2 = "%s, %s %s…" % (gn, inc, verb)
    order = [w1, right, w2] if p.get("who", "pron") == "pron" else [w2, w1, right]
    return {"prompt": "Où vont les virgules ? « %s %s %s. »" % (gn, inc, rest), "options": opts(right, [w1, w2], order)}


# ----------------------------------------------------------------------------- unit 7: deux-points et guillemets
SPEECHES = ["J'ai froid.", "Bonjour !", "Il neige !", "Le souper est prêt.", "J'ai faim.", "On joue dehors ?",
            "Rangez vos livres.", "Attention !", "Je n'ai plus de crayon.", "Bravo !", "Où est mon chandail ?",
            "Merci pour le cadeau.", "C'est l'heure.", "Le bus arrive.", "Fermez la porte.", "Il fait beau.",
            "J'ai trouvé un trèfle !", "Tout le monde dehors !"]
SPEECHES_Q = ["Où es-tu ?", "Qui veut jouer ?", "As-tu faim ?", "Quelle heure est-il ?", "Viens-tu au parc ?",
              "Où est le chat ?", "Qui a pris mon crayon ?", "Est-ce que tu viens ?", "Pourquoi pleures-tu ?",
              "Quand partons-nous ?"]
SPEAKERS = ["Léa", "Noah", "Zoé", "Emma", "Samuel", "Olivier", "Jasmine", "Julie", "Le coach", "Ma tante",
            "Mon frère", "La bibliothécaire", "Le prof", "Mon grand-père"]
SPEAK_VERBS = ["dit", "répond", "annonce", "crie", "chuchote", "explique"]


def speech_parts(rng, question=False):
    who = pick(rng, SPEAKERS)
    if question:
        return who, "demande", pick(rng, SPEECHES_Q)
    sp = pick(rng, SPEECHES)
    verb = "demande" if sp.endswith("?") else pick(rng, SPEAK_VERBS)
    return who, verb, sp


@register("fr_syntaxe.dp_missing_sign")
def dp_missing_sign(rng, p):
    """« Le signe qui manque : Léa dit ___ « J'ai froid. » » — the colon (``q`` 0|1)."""
    question_ = p.get("q", "0") == "1"
    who, verb, sp = speech_parts(rng, question_)
    prompt = "Le signe qui manque : %s %s ___ « %s »" % (who, verb, sp)
    if question_:
        return {"prompt": prompt, "options": opts(":", [".", "!"], [".", "!", ":"])}
    return {"prompt": prompt, "options": opts(":", [",", "."], [",", ":", "."])}


@register("fr_syntaxe.dp_well")
def dp_well(rng, p):
    """« Quelle phrase est bien ponctuée ? » Zoé dit : « Bonjour ! »."""
    who, verb, sp = speech_parts(rng)
    right = "%s %s : « %s »" % (who, verb, sp)
    w1 = "%s %s « : %s »" % (who, verb, sp)
    w2 = "%s : %s « %s »" % (who, verb, sp)
    return {"prompt": "Quelle phrase est bien ponctuée ?", "options": opts(right, [w1, w2], [w1, right, w2])}


@register("fr_syntaxe.dp_words")
def dp_words(rng, p):
    """« Quelles sont les paroles ? Samuel répond : « Je suis prêt. » »."""
    who, verb, sp = speech_parts(rng)
    return {"prompt": "Quelles sont les paroles ? %s %s : « %s »" % (who, verb, sp),
            "options": opts(sp, ["%s %s" % (who, verb), verb], ["%s %s" % (who, verb), verb, sp])}


@register("fr_syntaxe.dp_where")
def dp_where(rng, p):
    """« Où vont les deux-points ? Le prof annonce « Rangez vos livres. » »."""
    who, verb, sp = speech_parts(rng)
    while " " not in sp.strip(" .!?"):
        who, verb, sp = speech_parts(rng)
    first = sp.split(" ")[0]
    right = "après « %s »" % verb
    w1, w2 = "après « %s »" % first, "avant « %s »" % who
    return {"prompt": "Où vont les deux-points ? %s %s « %s »" % (who, verb, sp),
            "options": opts(right, [w1, w2], [right, w1, w2])}


@register("fr_syntaxe.dp_what_missing")
def dp_what_missing(rng, p):
    """« Qu'est-ce qui manque ? » — le guillemet fermant / ouvrant, les deux-points (``missing``)."""
    missing = p.get("missing", "close")
    who, verb, sp = speech_parts(rng)
    order = ["les deux-points", "le guillemet fermant", "le guillemet ouvrant"]
    if missing == "close":
        return {"prompt": "Qu'est-ce qui manque ? %s %s : « %s" % (who, verb, sp),
                "options": opts("le guillemet fermant", order, order)}
    if missing == "open":
        return {"prompt": "Qu'est-ce qui manque ? %s %s : %s »" % (who, verb, sp),
                "options": opts("le guillemet ouvrant", order, order)}
    order = ["les deux-points", "le guillemet fermant", "une virgule"]
    return {"prompt": "Qu'est-ce qui manque ? %s %s « %s »" % (who, verb, sp),
            "options": opts("les deux-points", order, order)}


@register("fr_syntaxe.dp_incise_sign")
def dp_incise_sign(rng, p):
    """« Quel signe encadre « dit-il » ? « Ce chien, dit-il, est perdu. » »."""
    gn, inc, rest = incise_sentence(rng, pick(rng, ["pron", "name"]))
    order = ["des guillemets", "des virgules", "des deux-points"]
    return {"prompt": "Quel signe encadre « %s » ? « %s, %s, %s. »" % (inc, gn, inc, rest),
            "options": opts("des virgules", order, order)}


SPLIT = [("Oui", ["je viens.", "c'est moi.", "j'ai fini.", "je suis là."]),
         ("Non", ["je reste ici.", "ce n'est pas moi.", "je n'ai pas faim.", "pas aujourd'hui."]),
         ("Attends", ["je mets mes bottes.", "j'arrive.", "je cherche ma tuque."]),
         ("Regarde", ["il neige !", "un écureuil !", "un arc-en-ciel !"]),
         ("Vite", ["entrez !", "l'autobus part !", "il pleut !"]),
         ("Bon", ["on y va.", "je commence.", "c'est l'heure."]),
         ("D'accord", ["je t'aide.", "on partage.", "je range tout."]),
         ("Écoute", ["c'est notre chanson !", "quelqu'un frappe.", "le vent souffle fort."])]
INCISE_VERBS = ["dit", "répond", "ajoute", "s'écrie", "murmure", "crie"]


def split_speech(rng):
    first, seconds = pick(rng, SPLIT)
    second = pick(rng, seconds)
    verb = pick(rng, INCISE_VERBS)
    if second.endswith("!") and verb in ("murmure", "répond"):
        verb = "s'écrie"
    return first, second, "%s %s" % (verb, pick(rng, NAMES)[0])


@register("fr_syntaxe.dp_incise_words")
def dp_incise_words(rng, p):
    """« Les paroles avec « dit Léa » : » « Oui, dit Léa, je viens. » (``mode`` punct), or
    the words of « Vite, s'écrie Noah, entrez ! » (``mode`` words)."""
    first, second, inc = split_speech(rng)
    if p.get("mode", "punct") == "punct":
        right = "« %s, %s, %s »" % (first, inc, second)
        w1 = "« %s %s, %s »" % (first, inc, second)
        w2 = "« %s, %s %s »" % (first, inc, second)
        return {"prompt": "Les paroles avec « %s » :" % inc, "options": opts(right, [w1, w2], [w1, right, w2])}
    right = "%s… %s" % (first, second)
    w2 = "%s, %s" % (first, inc)
    return {"prompt": "Les paroles dans « %s, %s, %s » :" % (first, inc, second),
            "options": opts(right, [inc, w2], [inc, right, w2])}


@register("fr_syntaxe.dp_comma_end")
def dp_comma_end(rng, p):
    """« Où va la virgule ? « Partons dit Emma. » » — before the incise, inside the guillemets."""
    sp = pick(rng, ["Partons", "Allons-y", "J'arrive", "Je suis là", "On commence", "C'est parti", "Il pleut",
                    "J'ai gagné", "Ça marche", "Je m'en occupe", "On mange", "Viens voir", "C'est à toi"])
    verb = pick(rng, ["dit", "crie", "répond", "annonce", "ajoute"])
    name = pick(rng, NAMES)[0]
    right = "« %s, %s %s. »" % (sp, verb, name)
    w1 = "« %s %s, %s. »" % (sp, verb, name)
    w2 = "« %s %s %s, »" % (sp, verb, name)
    return {"prompt": "Où va la virgule ? « %s %s %s. »" % (sp, verb, name), "options": opts(right, [w1, w2], [w1, w2, right])}


# ----------------------------------------------------------------------------- unit 8: le GN et ses expansions
# noyau, gender (f/m + p when always plural), complements « de… » / « à… »
CONTENTS = [("tasse", "f", ["de chocolat", "de thé", "de lait", "de soupe"]),
            ("boîte", "f", ["de crayons", "de biscuits", "de chocolats", "de carton", "à lunch"]),
            ("verre", "m", ["de lait", "de jus", "d'eau", "de limonade"]),
            ("sac", "m", ["de billes", "de pommes", "de couchage", "d'école", "à dos"]),
            ("tuque", "f", ["de laine", "de hockey"]), ("chandail", "m", ["de laine", "de hockey", "de soccer"]),
            ("pot", "m", ["de confiture", "de miel", "de peinture"]), ("livre", "m", ["de recettes", "de contes", "de sciences"]),
            ("jeu", "m", ["de cartes", "de société", "de ballon"]), ("bottes", "fp", ["de pluie", "de neige"]),
            ("bol", "m", ["de céréales", "de soupe", "de fraises"]), ("panier", "m", ["de fruits", "de linge"]),
            ("film", "m", ["d'hier", "de science-fiction", "de pirates"]), ("table", "f", ["de cuisine", "de pique-nique"]),
            ("bouteille", "f", ["d'eau", "de lait", "de jus"]), ("planche", "f", ["à neige", "à roulettes"])]
FOR_WHAT = {"place": [("billet", "m", ["pour Montréal", "pour Québec", "pour Gaspé", "pour le spectacle", "pour le match"]),
                      ("cadeau", "m", ["pour ma sœur", "pour Léa", "pour le prof", "pour mon frère"]),
                      ("boîte", "f", ["pour les jouets", "pour les crayons", "pour les bijoux"]),
                      ("gâteau", "m", ["pour la fête", "pour grand-maman", "pour mon anniversaire"]),
                      ("lunettes", "fp", ["pour le soleil", "pour la piscine"]),
                      ("lettre", "f", ["pour ma tante", "pour le Père Noël", "pour mon cousin"])],
            "inf": [("foyer", "m", ["pour se réchauffer"]), ("lampe", "f", ["pour lire"]), ("filet", "m", ["pour pêcher"]),
                    ("pelle", "f", ["pour creuser", "pour déneiger"]), ("lunettes", "fp", ["pour nager", "pour lire"]),
                    ("crayon", "m", ["pour dessiner", "pour écrire"]), ("boîte", "f", ["pour ranger les jouets"]),
                    ("corde", "f", ["pour sauter"]), ("sac", "m", ["pour transporter les livres"]),
                    ("ciseaux", "mp", ["pour découper"]), ("tapis", "m", ["pour s'asseoir"]),
                    ("bâton", "m", ["pour jouer au hockey"]), ("seau", "m", ["pour construire un château"])]}
OWNERS = ["de ma sœur", "de mon voisin", "de mon frère", "de ma tante", "de mon oncle", "de Léa", "de Noah",
          "de mon cousin", "de la voisine", "du voisin", "du prof", "de Zoé"]
OWNED = ["soulier", "chat", "chien", "botte", "tuque", "chapeau", "manteau", "vélo", "sac", "crayon", "ballon",
         "livre", "cahier", "jeu", "foulard", "écharpe", "chandail", "lapin", "cerf-volant", "mitaine"]
PAIRS_WORN = {"soulier", "botte", "mitaine"}
COLORS = ["rouge", "bleu", "vert", "jaune", "noir", "blanc", "gris", "brun", "mauve"]
# noyau + complément + an adjective that can only describe the noyau (forms written out)
NOUN_COMP_ADJ = [("tuque", "f", "de laine", ["neuve", "trouée"]), ("chandail", "m", "de hockey", ["neuf", "troué"]),
                 ("sac", "m", "d'école", ["neuf", "lourd"]), ("boîte", "f", "à lunch", ["neuve", "vide"]),
                 ("table", "f", "de cuisine", ["neuve", "ronde"]), ("bottes", "fp", "de pluie", ["neuves", "trouées"]),
                 ("planche", "f", "à neige", ["neuve", "rapide"]), ("livre", "m", "de contes", ["neuf", "usé"]),
                 ("jeu", "m", "de société", ["neuf", "préféré"]), ("pot", "m", "de miel", ["entamé", "vide"]),
                 ("verre", "m", "de lait", ["plein", "renversé"]), ("bol", "m", "de soupe", ["fumant", "plein"]),
                 ("cahier", "m", "de dessins", ["neuf", "déchiré"]), ("tasse", "f", "de chocolat", ["fumante", "pleine"])]
PRE_ADJ = ["petit", "grand", "beau", "vieux", "gros"]
PEOPLE_APPOS = [("cousin", "m"), ("cousine", "f"), ("frère", "m"), ("sœur", "f"), ("amie", "f"), ("ami", "m"),
                ("voisin", "m"), ("voisine", "f")]


def gn_of(head, g, det_kind, before=None):
    gender, num = g[0], "p" if g.endswith("p") else "s"
    return fr.determiner(det_kind, gender, num, before or head)


def owned_gn(rng):
    """« les souliers de ma sœur »: (text, det, noyau, owner noun)."""
    n = fr.noun(pick(rng, OWNED))
    gn = fr.GN(n, "p" if n.sing in PAIRS_WORN else ("s" if n.sing in SINGULAR_ONLY else pick(rng, ["s", "p"])), "def")
    owner = pick(rng, OWNERS)
    return "%s %s" % (gn.text, owner), gn.det, gn.noun_form, owner.split(" ")[-1]


def appos_gn(rng):
    w, g = pick(rng, PEOPLE_APPOS)
    name = pick(rng, [n for n, gg in NAMES if gg == g])
    if g == "m" or fr.starts_with_vowel(w):
        det = pick(rng, ["mon", "ton", "son"])
    else:
        det = pick(rng, ["ma", "ta", "sa"])
    return "%s %s %s" % (det, w, name), det, w, name


def colored_owned(rng, pre=False):
    """« la tuque rouge de mon frère » / « le vieux vélo bleu de Léa »: (text, noyau, color, owner word)."""
    n = fr.noun(pick(rng, [w for w in OWNED if w not in ("chat", "chien", "lapin")]))
    num = "p" if n.sing in PAIRS_WORN else "s"
    color = fr.adjective(pick(rng, COLORS)).form(n.gender, num)
    owner = pick(rng, OWNERS)
    head = n.form(num)
    if pre:
        a = fr.adjective(pick(rng, PRE_ADJ))
        af = a.form(n.gender, num, before_vowel=n.elide)
        text = fr.join_det(fr.determiner("def", n.gender, num, af), "%s %s %s %s" % (af, head, color, owner))
    else:
        text = fr.join_det(fr.determiner("def", n.gender, num, head), "%s %s %s" % (head, color, owner))
    return text, head, color, owner.split(" ")[-1]


@register("fr_syntaxe.gn_noyau")
def gn_noyau(rng, p):
    """« Le noyau : « … » » (``shape`` de|appos|adjde|adjdeadj)."""
    shape = p.get("shape", "de")
    if shape == "de":
        text, det, head, owner = owned_gn(rng)
        return {"prompt": "Le noyau : « %s »" % text, "options": in_order(text, head, [det, owner])}
    if shape == "appos":
        text, det, w, name = appos_gn(rng)
        return {"prompt": "Le noyau : « %s »" % text, "options": in_order(text, w, [name, det])}
    if shape == "adjde":
        text, head, color, owner = colored_owned(rng)
        return {"prompt": "Le noyau : « %s »" % text, "options": in_order(text, head, [color, owner])}
    head, g, comp, adjs = pick(rng, NOUN_COMP_ADJ)
    gender, num = g[0], "p" if g.endswith("p") else "s"
    pre = fr.adjective(pick(rng, PRE_ADJ))
    pf = pre.form(gender, num, before_vowel=fr.starts_with_vowel(head))
    det = "de" if num == "p" else fr.determiner("indef", gender, num, pf)
    post = pick(rng, adjs)
    text = fr.join_det(det, "%s %s %s %s" % (pf, head, comp, post))
    comp_noun = comp.split(" ")[-1].split("'")[-1]
    return {"prompt": "Le noyau : « %s »" % text, "options": in_order(text, head, [comp_noun, post])}


@register("fr_syntaxe.gn_expansion")
def gn_expansion(rng, p):
    """« L'expansion : « … » » (``shape`` de|appos|pour|pourinf; ``ask`` exp|erase|which)."""
    shape, ask = p.get("shape", "de"), p.get("ask", "exp")
    if shape == "appos":
        text, det, w, name = appos_gn(rng)
        return {"prompt": "L'expansion : « %s »" % text, "options": in_order(text, name, [det, w])}
    if shape in ("pour", "pourinf"):
        head, g, comps = pick(rng, FOR_WHAT["inf" if shape == "pourinf" else "place"])
        comp = pick(rng, comps)
        gn = fr.join_det(gn_of(head, g, pick(rng, ["indef", "def"])), head)
        tail = comp.split(" ", 1)[1]
        return {"prompt": "L'expansion : « %s %s »" % (gn, comp), "options": opts(comp, [gn, tail], [gn, tail, comp])}
    head, g, comps = pick(rng, CONTENTS)
    comp = pick(rng, comps)
    det = gn_of(head, g, pick(rng, ["indef", "def", "poss1"]))
    text = "%s %s" % (fr.join_det(det, head), comp)
    if ask == "erase":
        return {"prompt": "Quel groupe peut-on effacer ? « %s »" % text, "options": opts(comp, [head, det], [comp, head, det])}
    if ask == "which":
        order = ["le noyau", "une expansion", "un déterminant"]
        return {"prompt": "Dans « %s », « %s » est…" % (text, comp), "options": opts("une expansion", order, order)}
    return {"prompt": "L'expansion : « %s »" % text, "options": in_order(text, comp, [det, head])}


@register("fr_syntaxe.gn_count")
def gn_count(rng, p):
    """« Combien d'expansions ? « une grande tuque de laine » » (``n`` 2|3)."""
    n_exp = p.get("n", "2")
    if n_exp == "3":
        text = colored_owned(rng, pre=True)[0]
    elif rng.random() < 0.5:
        text = colored_owned(rng)[0]
    else:
        head, g, comp, _adjs = pick(rng, NOUN_COMP_ADJ)
        gender, num = g[0], "p" if g.endswith("p") else "s"
        pre = fr.adjective(pick(rng, PRE_ADJ))
        pf = pre.form(gender, num, before_vowel=fr.starts_with_vowel(head))
        det = fr.determiner(pick(rng, ["indef", "def", "poss1"]), gender, num, pf)
        text = fr.join_det("de" if det == "des" else det, "%s %s %s" % (pf, head, comp))
    order = ["1", "2", "3"]
    return {"prompt": "Combien d'expansions ? « %s »" % text, "options": opts(n_exp, order, order)}


@register("fr_syntaxe.gn_nodet")
def gn_nodet(rng, p):
    """« Quel groupe du nom n'a pas de déterminant ? » (a sign: « Chatons à donner »)."""
    n = fr.noun(pick(rng, ["vélo", "livre", "botte", "chandail", "jeu", "ballon", "manteau", "chapeau", "lapin", "chat",
                           "casse-tête", "roman", "soulier", "mitaine", "tuque"]))
    exp = pick(rng, ["à donner", "à vendre", "en solde", "à échanger"] + (["à adopter"] if n.sing in ("lapin", "chat") else []))
    adj = pick(rng, [a for a in fr.adjectives_in("color", "age") if not a.pre])
    right = "%s %s" % (n.plur, exp)
    w1 = "des %s %s" % (n.plur, exp)
    w2 = "les %s %s" % (n.plur, adj.form(n.gender, "p"))
    return {"prompt": "Quel groupe du nom n'a pas de déterminant ?", "options": opts(right, [w1, w2], [w1, right, w2])}


@register("fr_syntaxe.gn_subject")
def gn_subject(rng, p):
    """« Le groupe du nom sujet : « Le chien du voisin aboie. » »."""
    s, head, _comp = expanded_subject(rng)
    c = clause(rng, s=s, transitive=False)
    return {"prompt": "Le groupe du nom sujet : « %s %s. »" % (s.text, c["verb"]),
            "options": opts(s.text, [head, c["verb"]], [head, s.text, c["verb"]])}


# ----------------------------------------------------------------------------- unit 9: le groupe verbe
CI_PEOPLE = [("son ami", "s"), ("sa tante", "s"), ("son coach", "s"), ("sa grand-mère", "s"), ("son voisin", "s"),
             ("ses amis", "p"), ("ses cousins", "p"), ("ses parents", "p"), ("sa sœur", "s"), ("son frère", "s"),
             ("ses voisines", "p"), ("Léa", "s"), ("Noah", "s"), ("sa cousine", "s"), ("ses grands-parents", "p")]
CI_ALLOWED = {"obéir": {"ses parents", "son coach", "sa grand-mère", "ses grands-parents", "sa tante"},
              "ressembler": {"sa tante", "sa grand-mère", "sa sœur", "son frère", "ses parents", "ses cousins",
                             "sa cousine", "ses grands-parents"}}


def ci_sentence(rng, plural=None, s=None):
    s = s or subject(rng, ("name", "kin"))
    inf = pick(rng, CI_VERBS)
    form = fr.conjugate(fr.verb(inf), "present", s.person)
    head = s.text.split(" ")[-1]
    pool = [x for x in CI_PEOPLE if x[0] in CI_ALLOWED.get(inf, {x[0]}) and x[0] != s.text
            and x[0].split(" ")[-1] != head
            and (plural is None or (x[1] == "p") == plural)]
    if not pool:
        return ci_sentence(rng, plural, s)
    who, num = pick(rng, pool)
    ci = "à " + who
    return "%s %s %s." % (s.text, form, ci), ci, s, form, num


@register("fr_syntaxe.gv")
def gv_card(rng, p):
    """Le groupe verbe (``kind``): noyau, alone, cd, pc, ci, attr, pron, adv (``order``
    a|b), attrgn, cdci."""
    kind = p.get("kind", "cd")
    prompt_gv = "Le groupe verbe : « %s »"
    if kind == "noyau":
        c = clause(rng, s=subject(rng, ("gn", "kin")), transitive=True)
        text = sentence(c)
        obj_noun = c["obj"].split(" ")[-1].split("'")[-1]
        return {"prompt": "Le noyau du groupe verbe : « %s »" % text,
                "options": in_order(text, c["verb"], [c["s"].head, obj_noun])}
    if kind == "alone":
        s = subject(rng, ("gn",), number="p" if rng.random() < 0.6 else "s")
        c = clause(rng, s=s, transitive=False)
        return {"prompt": prompt_gv % sentence(c), "options": opts(c["verb"], [s.text, s.head], [s.text, s.head, c["verb"]])}
    if kind in ("cd", "pc"):
        c = clause(rng, transitive=True, tense="passe_compose" if kind == "pc" else "present")
        text = sentence(c)
        if kind == "pc":
            return {"prompt": prompt_gv % text, "options": opts(gv(c), [c["verb"], c["obj"]], [c["verb"], gv(c), c["obj"]])}
        return {"prompt": prompt_gv % text, "options": opts(gv(c), [c["s"].text, c["verb"]], [c["s"].text, c["verb"], gv(c)])}
    if kind == "ci":
        text, ci, s, form, _n = ci_sentence(rng)
        g = "%s %s" % (form, ci)
        return {"prompt": prompt_gv % text, "options": opts(g, [form, ci], [g, form, ci])}
    if kind == "attr":
        s, v_form, adj_form = attributive(rng)
        g = "%s %s" % (v_form, adj_form)
        return {"prompt": prompt_gv % ("%s %s." % (s.text, g)), "options": opts(g, [s.text, v_form], [s.text, g, v_form])}
    if kind == "pron":
        s = subject(rng, ("name", "kin"))
        if rng.random() < 0.5:
            inf, pron = pick(rng, CI_VERBS), pick(rng, ["lui", "leur"])
        else:
            inf, pron = pick(rng, ["regarder", "chercher", "cacher", "réveiller", "donner", "montrer", "prêter"]), \
                pick(rng, ["le", "la", "les"])
        form = fr.conjugate(fr.verb(inf), "present", s.person)
        g = "%s %s" % (pron, form)
        w2 = "%s %s" % (s.text, pron)
        return {"prompt": prompt_gv % ("%s %s." % (s.text, g)), "options": opts(g, [form, w2], [form, g, w2])}
    if kind == "adv":
        s = subject(rng, ("name", "kin"))
        inf = pick(rng, sorted(ADVERBS))
        form = fr.conjugate(fr.verb(inf), "present", s.person)
        cp = time_cp(rng, "present", ("gn", "prep"))
        g = "%s %s" % (form, pick(rng, ADVERBS[inf]))
        text = "%s, %s %s." % (cap(cp), low(s.text), g)
        if p.get("order") == "b":
            w2 = "%s %s" % (low(s.text), form)
            return {"prompt": prompt_gv % text, "options": opts(g, [cap(cp), w2], [g, cap(cp), w2])}
        return {"prompt": prompt_gv % text, "options": opts(g, [cap(cp), form], [cap(cp), form, g])}
    if kind == "attrgn":
        n = fr.noun(pick(rng, ["ami", "amie", "joueur", "joueuse", "musicienne", "boulanger", "pilote", "voisin",
                                "voisine", "élève"]))
        subj = pick(rng, [t for t, g in KIN if g == n.gender] + [nm for nm, g in NAMES if g == n.gender])
        adj = pick(rng, [a for a in fr.adjectives() if a.ms in ("bon", "nouveau")])
        a = adj.form(n.gender, "s", before_vowel=n.elide)
        attr = fr.join_det(fr.determiner("indef", n.gender, "s", a), "%s %s" % (a, n.sing))
        v = pick(rng, ["est", "devient", "reste"])
        g = "%s %s" % (v, attr)
        return {"prompt": prompt_gv % ("%s %s." % (cap(subj), g)), "options": opts(g, [v, attr], [g, v, attr])}
    s = subject(rng, ("name", "kin"))
    inf = pick(rng, ["donner", "prêter", "montrer", "lancer", "apporter", "rendre"])
    form = fr.conjugate(fr.verb(inf), "present", s.person)
    pron = pick(rng, ["le", "la", "les"])
    if fr.starts_with_vowel(form):
        pron = "les"
    to = "à " + pick(rng, [n for n, _g in NAMES if n != s.text] + ["son frère", "sa sœur", "ses amis"])
    g = "%s %s %s" % (pron, form, to)
    w1, w2 = "%s %s %s" % (s.text, pron, form), "%s %s" % (form, to)
    return {"prompt": prompt_gv % ("%s %s." % (s.text, g)), "options": opts(g, [w1, w2], [w1, g, w2])}


# things and what they can be (forms written out): (GN, gender, number, adjectives)
THING_ATTR = [("la soupe", "f", "s", ["chaude", "froide", "délicieuse"]),
              ("le gâteau", "m", "s", ["délicieux", "chaud", "cuit"]),
              ("les pommes", "f", "p", ["mûres", "délicieuses", "rouges"]),
              ("le lac", "m", "s", ["calme", "froid", "gelé"]),
              ("la neige", "f", "s", ["froide", "mouillée", "lourde"]),
              ("le vent", "m", "s", ["froid", "fort", "doux"]),
              ("mes bottes", "f", "p", ["mouillées", "sales", "neuves"]),
              ("ton chandail", "m", "s", ["mouillé", "sale", "propre"]),
              ("la maison", "f", "s", ["vide", "calme", "propre"]),
              ("les rues", "f", "p", ["glissantes", "mouillées", "calmes"]),
              ("le ciel", "m", "s", ["gris", "bleu", "clair"]),
              ("les fraises", "f", "p", ["mûres", "sucrées", "délicieuses"]),
              ("mon sac", "m", "s", ["lourd", "plein", "vide"]),
              ("la tarte", "f", "s", ["chaude", "délicieuse", "cuite"]),
              ("l'eau", "f", "s", ["froide", "chaude", "calme"])]


def attributive(rng, verbs=("être", "sembler", "devenir", "rester"), number=None):
    """A subject and an agreed adjective after an attributive verb: (Subj, verb, adjective)."""
    if rng.random() < 0.6:
        s = subject(rng, ("name", "kin", "gn"), number=number, cats=("person", "animal"))
        verb_inf = pick(rng, list(verbs))
        adj = pick(rng, [a for a in fr.adjectives_in("feeling", "trait")
                         if not (verb_inf == "devenir" and a.ms in ("surpris", "prêt"))])
        a = adj.form(s.gender, s.number)
        form = fr.conjugate(fr.verb(verb_inf), "present", s.person)
        return s, form, a
    else:
        pool = [t for t in THING_ATTR if number is None or t[2] == number] or THING_ATTR
        gn, g, num, adjs = pick(rng, pool)
        s = Subj(cap(gn), 5 if num == "p" else 2, g, {"thing"})
        a = pick(rng, adjs)
    form = fr.conjugate(fr.verb(pick(rng, list(verbs))), "present", s.person)
    return s, form, a


@register("fr_syntaxe.gv_which")
def gv_which(rng, p):
    """« Quel groupe verbe a seulement un verbe ? / a un verbe attributif ? » (``ask``)."""
    s = Subj("x", 2, "m", {"person", "kid", "animate"})
    intr = [v for v in verbs_for(s.cats, False) if v.inf in ADVERBS]
    v1, v2 = rng.sample(intr, 2)
    if p.get("ask", "alone") == "alone":
        right = fr.conjugate(v1, "present", 2)
        w1 = "%s %s" % (right, pick(rng, ADVERBS[v1.inf]))
        tv = pick(rng, verbs_for(s.cats, True))
        w2 = "%s %s" % (fr.conjugate(tv, "present", 2), obj_gn(rng, tv, s, dets=("indef", "def"))[0].text)
        return {"prompt": "Quel groupe verbe a seulement un verbe ?", "options": opts(right, [w1, w2], [w1, right, w2])}
    w1 = "%s %s" % (fr.conjugate(v1, "present", 2), pick(rng, ADVERBS[v1.inf]))
    w2 = "%s %s" % (fr.conjugate(v2, "present", 2), pick(rng, ADVERBS[v2.inf]))
    av = fr.verb(pick(rng, ["sembler", "devenir", "rester", "être"]))
    right = "%s %s" % (fr.conjugate(av, "present", 2), pick(rng, fr.adjectives_in("feeling", "trait")).ms)
    return {"prompt": "Quel groupe verbe a un verbe attributif ?", "options": opts(right, [w1, w2], [w1, w2, right])}


@register("fr_syntaxe.gv_mandatory")
def gv_mandatory(rng, p):
    """« Dans le groupe verbe « achète du pain », le mot obligatoire : » — the verb."""
    s = Subj("x", 2, "m", {"person", "kid", "adult", "animate"})
    gn = v = None
    for _i in range(40):
        v = pick(rng, verbs_for(s.cats, True))
        gn = obj_gn(rng, v, s, dets=("indef", "def", "poss"))[0]
        if not gn.det.endswith("'"):
            break
    form = fr.conjugate(v, "present", 2)
    return {"prompt": "Dans le groupe verbe « %s %s », le mot obligatoire :" % (form, gn.text),
            "options": opts(form, [gn.det, gn.noun_form], [form, gn.det, gn.noun_form])}


# ----------------------------------------------------------------------------- unit 10: attribut, CD, CI
def cd_sentence(rng, partitive=False):
    if partitive:
        inf, objs = pick(rng, PARTITIVES)
        s = subject(rng, ("name", "kin")) if rng.random() < 0.7 else subject(rng, ("gn",), cats=("person",))
        form = fr.conjugate(fr.verb(inf), "present", s.person)
        o = pick(rng, objs)
        return "%s %s %s." % (s.text, form, o), o
    c = clause(rng, transitive=True)
    return sentence(c), c["obj"]


@register("fr_syntaxe.function")
def function(rng, p):
    """« Dans « … », « X » est… » attribut du sujet / complément direct / complément indirect
    (``role`` attr|attrdev|attrnom|cd|cdpart|ci|cdpro|cipro; ``order``)."""
    r = p.get("role", "attr")
    order = p.get("order", ",".join(FUNCTIONS)).split(",")
    if r in ("attr", "attrdev"):
        s, form, a = attributive(rng, ("devenir",) if r == "attrdev" else ("être", "sembler", "rester"))
        text, x, right = "%s %s %s." % (s.text, form, a), a, FUNCTIONS[0]
    elif r == "attrnom":
        m, f = pick(rng, PROFESSIONS)
        subj, g = pick(rng, KIN + NAMES)
        prof = f if g == "f" else m
        v = pick(rng, ["est", "est", "devient", "reste"])
        text, x, right = "%s %s %s." % (cap(subj), v, prof), prof, FUNCTIONS[0]
    elif r in ("cd", "cdpart"):
        text, x = cd_sentence(rng, partitive=r == "cdpart")
        right = FUNCTIONS[1]
    elif r == "ci":
        text, x, _s, _f, _n = ci_sentence(rng)
        right = FUNCTIONS[2]
    elif r == "cdpro":
        s = subject(rng, ("name", "kin")) if rng.random() < 0.6 else pronoun_subject(rng, (0, 1, 3, 4))
        inf = pick(rng, ["ranger", "regarder", "chercher", "cacher", "laver", "prendre", "porter", "mettre", "finir",
                         "réparer", "vendre", "perdre"])
        form = fr.conjugate(fr.verb(inf), "present", s.person)
        pron = pick(rng, ["le", "la", "les"])
        text, x, right = "%s %s %s." % (ucfirst_subject(s), pron, form), pron, FUNCTIONS[1]
    else:
        s = pronoun_subject(rng) if rng.random() < 0.6 else subject(rng, ("name", "kin"))
        form = fr.conjugate(fr.verb(pick(rng, CI_VERBS)), "present", s.person)
        pron = pick(rng, ["leur", "lui"])
        text, x, right = "%s %s %s." % (ucfirst_subject(s), pron, form), pron, FUNCTIONS[2]
    return {"prompt": "Dans « %s », « %s » est…" % (text, x), "options": opts(right, order, order)}


THINK_OF = ["à ses vacances", "à son anniversaire", "à la fête", "aux vacances", "à son chien", "à l'été",
            "au match de demain", "à ses amis", "au spectacle", "à Noël"]


@register("fr_syntaxe.function_pick")
def function_pick(rng, p):
    """« L'attribut du sujet / Le complément direct / Le complément indirect : « … » »."""
    r = p.get("role", "cd")
    if r == "attr":
        s, form, a = attributive(rng, ("sembler", "devenir", "rester", "être"))
        return {"prompt": "L'attribut du sujet : « %s %s %s. »" % (s.text, form, a),
                "options": opts(a, [s.text, form], [s.text, a, form])}
    if r == "cd":
        c = clause(rng, transitive=True)
        return {"prompt": "Le complément direct : « %s »" % sentence(c),
                "options": opts(c["obj"], [c["s"].text, c["verb"]], [c["s"].text, c["verb"], c["obj"]])}
    if rng.random() < 0.4:
        s = subject(rng, ("name", "kin"))
        form = fr.conjugate(fr.verb("penser"), "present", s.person)
        ci = pick(rng, THINK_OF)
    else:
        _t, ci, s, form, _n = ci_sentence(rng)
    return {"prompt": "Le complément indirect : « %s %s %s. »" % (s.text, form, ci),
            "options": opts(ci, [s.text, form], [ci, s.text, form])}


@register("fr_syntaxe.replace")
def replace(rng, p):
    """« Remplace le complément direct / indirect / l'attribut » (``role`` cd|ci|attr;
    ``number`` s|p for ci)."""
    r = p.get("role", "cd")
    if r == "cd":
        s = subject(rng, ("name", "kin"))
        v = pick(rng, verbs_for(s.cats, True))
        gn, n = obj_gn(rng, v, s)
        form = fr.conjugate(v, "present", s.person)
        pron = "les" if gn.number == "p" else ("la" if n.gender == "f" else "le")
        right_p = "l'" if pron != "les" and fr.starts_with_vowel(form) else pron + " "
        right = "%s %s%s." % (s.text, right_p, form)
        w1 = "%s %s %s." % (s.text, "leur" if pron == "les" else "lui", form)
        w2 = "%s %s %s." % (s.text, form, pron)
        return {"prompt": "Remplace le complément direct : « %s %s %s. »" % (s.text, form, gn.text),
                "options": opts(right, [w1, w2], [w1, right, w2])}
    if r == "ci":
        plural = p.get("number", "p") == "p"
        text, ci, s, form, _num = ci_sentence(rng, plural=plural)
        if plural:
            right, w1, w2 = ("%s leur %s." % (s.text, form), "%s les %s." % (s.text, form),
                             "%s leurs %s." % (s.text, form))
            return {"prompt": "Remplace le complément indirect : « %s »" % text, "options": opts(right, [w1, w2], [w1, w2, right])}
        wrong_cd = "la" if ci.startswith(("à sa ", "à la ")) else "le"
        wrong_cd = "l'" if fr.starts_with_vowel(form) else wrong_cd + " "
        right, w1, w2 = ("%s lui %s." % (s.text, form), "%s %s%s." % (s.text, wrong_cd, form),
                         "%s leur %s." % (s.text, form))
        return {"prompt": "Remplace le complément indirect : « %s »" % text, "options": opts(right, [w1, w2], [w1, right, w2])}
    s, form, a = attributive(rng, ("être", "sembler", "devenir", "rester"), number=pick(rng, ["s", "p"]))
    le = "l'" if fr.starts_with_vowel(form) else "le "
    right = "%s %s%s." % (s.text, le, form)
    if s.number == "p":
        w1 = "%s les %s." % (s.text, form)
    elif fr.starts_with_vowel(form):
        w1 = "%s lui %s." % (s.text, form)
    else:
        w1 = "%s %s %s." % (s.text, "la" if s.gender == "f" else "les", form)
    w2 = "%s %s le." % (s.text, form)
    return {"prompt": "Remplace l'attribut : « %s %s %s. »" % (s.text, form, a),
            "options": opts(right, [w1, w2], [right, w1, w2])}


# ----------------------------------------------------------------------------- concept cards, with an example
@register("fr_syntaxe.dp_concept")
def dp_concept(rng, p):
    """« Quels signes encadrent les paroles ? / Quel signe annonce les paroles ? » with an
    example (``ask`` encadre|annonce)."""
    who, verb, sp = speech_parts(rng)
    example = "%s %s : « %s »" % (who, verb, sp)
    if p.get("ask", "encadre") == "encadre":
        order = ["les guillemets", "les deux-points", "les parenthèses"]
        return {"prompt": "Quels signes encadrent les paroles ? %s" % example, "options": opts("les guillemets", order, order)}
    order = ["les guillemets", "les deux-points", "le point"]
    return {"prompt": "Quel signe annonce les paroles ? %s" % example, "options": opts("les deux-points", order, order)}


@register("fr_syntaxe.typ_end")
def typ_end(rng, p):
    """« Une phrase déclarative, comme « … », finit le plus souvent par… » le point."""
    c = clause(rng, transitive=rng.random() < 0.7)
    order = ["le point d'interrogation", "le point", "le point d'exclamation"]
    return {"prompt": "Une phrase déclarative, comme « %s », finit le plus souvent par…" % sentence(c),
            "options": opts("le point", order, order)}


@register("fr_syntaxe.gv_core")
def gv_core(rng, p):
    """« Dans le groupe verbe « … », le noyau est… » un verbe conjugué."""
    c = clause(rng, transitive=rng.random() < 0.7)
    order = ["un nom", "un verbe conjugué", "un adjectif"]
    return {"prompt": "Dans « %s », le noyau du groupe verbe est…" % sentence(c),
            "options": opts("un verbe conjugué", order, order)}


@register("fr_syntaxe.cp_pronoun")
def cp_pronoun(rng, p):
    """« Peut-on remplacer « Le soir » par un pronom ? » Non: a complément de phrase never is."""
    c = clause(rng, transitive=rng.random() < 0.6, subj_kinds=("name", "gn", "kin"))
    cp = time_cp(rng, "present", ("gn", "prep")) if rng.random() < 0.6 else place_for(rng, c)
    pos = pick(rng, ["debut", "fin"])
    text = sentence(c, cp, pos)
    shown = cap(cp) if pos == "debut" else cp
    return {"prompt": "Le complément de phrase « %s » peut-il être remplacé par un pronom ? « %s »" % (shown, text),
            "options": opts("Non", ["Oui"], ["Oui", "Non"])}


# ----------------------------------------------------------------------------- tap the words (task 143)
TAP = {"sujet": "Touche tous les mots du sujet.", "gv": "Touche tous les mots du groupe verbe.",
       "cp": "Touche tous les mots du complément de phrase."}


def _choice(p, key, default):
    """``ask=sujet,gv``: one of the values listed, drawn for each version."""
    return [x for x in p.get(key, default).replace(" ", ",").split(",") if x]


@register("fr_syntaxe.words")
def words(rng, p):
    """« Touche tous les mots du sujet / du groupe verbe / du complément de phrase. » over a
    sentence built from its groups (so the words to tap are known). ``ask``: sujet | gv | cp
    (a list: one drawn per version); ``cp``: none | debut | fin | milieu (where the complément
    de phrase goes, a list too; « milieu »: « Léa, ce matin, mange une pomme. »); ``what``:
    time | place | sub (« quand il pleut », at the end) | si (« Si tu veux, », at the start);
    ``subj``: name,gn,kin,gnexp (« Le chat de Léa »); ``trans`` 0 | 1 (default: either).
    A place complement only goes with a verb that has its object (« Léa mange une pomme dans
    la cuisine »): after a verb alone, a place can be the verb's own complement (« arriver à
    l'école »)."""
    ask = pick(rng, _choice(p, "ask", "sujet"))
    pos = pick(rng, _choice(p, "cp", "none"))
    what = pick(rng, _choice(p, "what", "time,place"))
    if ask == "cp" and pos == "none":
        pos = pick(rng, ["debut", "fin"])
    if what == "si":
        si = pick(rng, SI_CLAUSES)
        persons = (3,) if " tu " in si + " " or si.startswith("Si nous") else (3, 4)
        s = pronoun_subject(rng, persons) if rng.random() < 0.5 else subject(rng, ("name", "kin"))
        c = clause(rng, s=s, transitive=rng.random() < 0.6, tense="futur")
        segments = [(si + ",", ask == "cp"), (low(s.text), ask == "sujet"), (gv(c) + ".", ask == "gv")]
        return {"prompt": TAP[ask], "words": segments}
    if what == "sub":
        sub = pick(rng, SUBS_END)
        s = subject(rng, ("name", "kin"))  # a person: « Les grenouilles marchent lorsqu'il neige » reads oddly
        c = clause(rng, s=s, transitive=False)
        segments = [(s.text, ask == "sujet"), (gv(c), ask == "gv"), (sub + ".", ask == "cp")]
        return {"prompt": TAP[ask], "words": segments}
    tense = pick(rng, _choice(p, "tense", "present,passe_compose,futur"))
    kinds = tuple(_choice(p, "subj", "name,gn,kin"))
    trans = {"1": True, "0": False}.get(p.get("trans"), rng.random() < 0.6)
    if (what == "place" and pos != "none") or pos == "none":  # no « Emma lira. »: 3 words at least
        trans = True
    if "gnexp" in kinds:
        for _t in range(20):  # not « la voisine de la voisine »
            s, _head, owner = expanded_subject(rng)
            if s.noun.sing not in owner:
                break
        c = clause(rng, s=s, transitive=trans, tense=tense)
    else:
        c = clause(rng, transitive=trans, tense=tense, subj_kinds=kinds)
    s, g = c["s"], gv(c)
    if what == "place" and _is_animal(s.cats):  # not « Les chevaux, dans le salon, mangent… »
        what = "time"
    if pos == "none":
        return {"prompt": TAP[ask], "words": [(s.text, ask == "sujet"), (g + ".", ask == "gv")]}
    cp = place_for(rng, c) if what == "place" else time_cp(rng, tense, ("gn", "prep", "adv"))
    if pos == "debut":
        segments = [(cap(cp) + ",", ask == "cp"), (low(s.text), ask == "sujet"), (g + ".", ask == "gv")]
    elif pos == "milieu":
        segments = [(s.text + ",", ask == "sujet"), (cp + ",", ask == "cp"), (g + ".", ask == "gv")]
    else:
        segments = [(s.text, ask == "sujet"), (g, ask == "gv"), (cp + ".", ask == "cp")]
    out = {"prompt": TAP[ask], "words": segments}
    if ask == "gv":
        out["hint"] = ("Le groupe verbe, c'est le verbe et ses compléments. Le complément de phrase (%s) "
                       "n'en fait pas partie : on peut l'effacer ou le déplacer." % cp)
    return out
