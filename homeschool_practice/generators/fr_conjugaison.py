# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Generators of the « Conjugaison » cards (task 135): infinitive or conjugated verb, the
-cer / -ger verbs, the verbs that change their stem, prendre / mettre / tenir / venir /
rendre, the imperative, the subjunctive, the passé composé, « avoir » or « être » and the
other compound tenses.

Every right form comes from the conjugation tables of ``fr``; the wrong choices are the
mistakes the cards practise (no ç / ge, the unchanged stem, -s on an -er imperative, the
indicative for the subjunctive, a regularized participle…), built explicitly. Choices come
in a stable order: the screen shuffles them."""
import re

from . import fr
from .core import pick, register
from .fr_accords import (NAMES_F, NAMES_M, PERSON_CATS, mk, name, opts, people, person_forms, predicate,
                         sentence, verbs_for_subject, V)

# ----------------------------------------------------------------------------- helpers
def subject(rng, person, gender=None, names=True):
    """(text, gender) for a person: the pronoun, or for il / ils sometimes a name or a
    noun group."""
    g = gender or pick(rng, "mf")
    if person in (2, 5) and names and rng.random() < 0.45:
        if person == 2:
            return pick(rng, NAMES_F if g == "f" else NAMES_M), g
        if rng.random() < 0.5:
            return people(rng, "p", gender=g)[0].text, g
        a = pick(rng, NAMES_F if g == "f" else NAMES_M + NAMES_F)
        pool = [x for x in (NAMES_F if g == "f" else NAMES_M) if x != a]
        return "%s et %s" % (a, pick(rng, pool)), g
    return fr.subject_pronoun(person, g), g


def lead(subj, answer):
    """« Je » + blank before a vowel → « J'___ »; else « Subject ___ »."""
    s = fr.capitalize(subj)
    if subj.lower() == "je" and fr.starts_with_vowel(answer):
        return "J'___"
    return s + " ___"


FRONTS = ["Ce matin, ", "Aujourd'hui, ", "Le samedi, ", "Chaque jour, ", "Maintenant, ", "Après l'école, ",
          "Ce soir, ", "Souvent, "]


TIME_WORDS = ("soir", "demain", "matin", "dimanche", "samedi", "tard", "bientôt", "hier", "nuit")


PAST_FRONTS = ["Autrefois, ", "Hier, ", "Ce jour-là, ", "Chaque été, ", "Avant, ", "L'an passé, "]


def start(rng, subj, answer, tail="", tense="present"):
    """The sentence's start up to the blank, sometimes after a time complement:
    « J'___ », « Ce matin, j'___ », « Le samedi, Léa ___ »."""
    head = lead(subj, answer)
    if rng.random() < 0.5 or any(w in tail for w in TIME_WORDS):
        return head
    front = pick(rng, PAST_FRONTS if tense == "imparfait" else FRONTS)
    if subj[:1].islower():
        head = head[0].lower() + head[1:]
    return front + head


def poss_fill(text, person):
    """« {son} manteau » → « ton manteau » for « tu » (the possessive of the subject)."""
    def rep(m):
        word = m.group(2)
        g, n = {"son": ("m", "s"), "sa": ("f", "s"), "ses": ("m", "p")}[m.group(1)]
        return "%s %s" % (fr.determiner("poss%d" % (person + 1), g, n, word), word)
    return re.sub(r"\{(son|sa|ses)\} (\S+)", rep, text)


def tail_for(rng, tails, person):
    t = pick(rng, [x for x in tails if not (person == 1 and "toi" in x) and not (person == 3 and "nous" in x)])
    return poss_fill(t, person)


def present_participle(v):
    stem = fr.conjugate(v, "present", 3)[:-3]  # nous-form minus -ons (mangeons → mange)
    return stem + "ant"


# ----------------------------------------------------------------------------- inf: infinitive or conjugated
INF_POOL = ["manger", "chanter", "jouer", "finir", "choisir", "rendre", "attendre", "prendre", "mettre", "faire",
            "aller", "venir", "partir", "lire", "écrire", "dire", "voir", "pouvoir", "vouloir", "boire", "courir",
            "dormir", "ranger", "lancer", "acheter", "appeler", "nettoyer", "grandir", "répondre", "tenir",
            "marcher", "danser", "sauter", "nager", "perdre", "savoir", "devoir", "construire", "ouvrir", "être",
            "avoir", "remplir", "vendre", "regarder"]


@register("fr_conjugaison.inf_or_conj")
def inf_or_conj(rng, p):
    """« Infinitif ou conjugué : « mangez » »."""
    v = V(pick(rng, INF_POOL))
    if p.get("ask", "inf") == "inf" and rng.random() < 0.8 or p.get("ask") == "mix":
        word, right = v.inf, "infinitif"
    else:
        tense = pick(rng, ["present", "present", "imparfait", "futur"])
        word = fr.conjugate(v, tense, pick(rng, range(6)))
        right = "conjugué"
    if p.get("ask") == "conj" and right == "infinitif" and rng.random() < 0.8:
        word, right = fr.conjugate(v, "present", pick(rng, [1, 3, 4, 5])), "conjugué"
    return {"prompt": "Infinitif ou conjugué : « %s »" % word,
            "options": opts(right, ["conjugué" if right == "infinitif" else "infinitif"], order=["infinitif", "conjugué"])}


def fake_infinitive(v):
    """A regularized wrong infinitive (pouvons → pouver, font → fonter)."""
    nous = fr.conjugate(v, "present", 3)
    return nous[:-3] + ("ir" if v.inf.endswith("er") else "er")


@register("fr_conjugaison.inf_of")
def inf_of(rng, p):
    """« L'infinitif de « elle finit » : »."""
    grp = p.get("grp", "irr")
    pool = {"er": ["manger", "chanter", "jouer", "ranger", "regarder", "marcher", "danser", "lancer", "acheter",
                   "nettoyer", "appeler", "sauter", "nager", "chercher", "trouver"],
            "ir": ["finir", "choisir", "grandir", "remplir", "bâtir", "rougir", "applaudir", "réussir", "obéir"],
            "irr": ["aller", "faire", "pouvoir", "vouloir", "prendre", "mettre", "venir", "voir", "boire", "lire",
                    "écrire", "dire", "savoir", "devoir", "tenir", "courir", "dormir", "partir", "être", "avoir"]}[grp]
    inf = pick(rng, pool)
    v = mk(inf, "ir") if inf in ("réussir", "obéir", "applaudir") else V(inf)
    person = pick(rng, range(6))
    tense = pick(rng, ["present", "present", "imparfait", "futur"]) if grp != "irr" else "present"
    form = fr.conjugate(v, tense, person)
    subj = fr.subject_pronoun(person, pick(rng, "mf"))
    shown = fr.with_subject(subj, form)
    wrongs = [form]
    if v.pp not in (form, v.inf):
        wrongs.append(v.pp)
    wrongs.append(fake_infinitive(v))
    return {"prompt": "L'infinitif de « %s » :" % shown, "options": opts(v.inf, wrongs)}


SEMI = [  # conjugated verb, linking word
    ("devoir", ""), ("pouvoir", ""), ("vouloir", ""), ("aller", ""), ("aimer", ""), ("savoir", ""),
    ("préférer", ""), ("commencer", "à"), ("tenir", "à"), ("apprendre", "à"), ("oublier", "de"), ("essayer", "de"),
    ("détester", ""), ("adorer", ""), ("espérer", ""),
]
INF_VERBS = ["patiner", "nager", "jouer", "chanter", "danser", "lire", "écrire", "dessiner", "ranger", "manger",
             "préparer", "courir", "sauter", "travailler", "dormir", "nettoyer", "construire", "acheter", "marcher",
             "partir", "chercher", "laver"]
LOCAL_SEMI = {"préférer": mk("préférer", stem="e_aigu"), "espérer": mk("espérer", stem="e_aigu"),
              "essayer": mk("essayer", stem="y"), "commencer": mk("commencer", stem="c")}


def semi_verb(inf):
    return LOCAL_SEMI.get(inf) or V(inf)


def last_word(text):
    words = [w for w in re.split(r"[\s']+", text) if w and w not in
             ("le", "la", "les", "l", "un", "une", "des", "de", "du", "au", "aux", "à", "dans", "sur", "vers", "en",
              "mon", "ma", "mes", "ton", "ta", "tes", "son", "sa", "ses", "notre", "nos", "votre", "vos", "leur",
              "leurs", "d", "très", "tous", "les", "après", "chaque")]
    return words[-1] if words else ""


@register("fr_conjugaison.inf_find")
def inf_find(rng, p):
    """« Le verbe à l'infinitif : « Nous devons travailler tard. » » (``ask=inf``) or « Le
    verbe conjugué : « Léa aime patiner l'hiver. » » (``ask=conj``)."""
    person = pick(rng, range(6))
    subj, _g = subject(rng, person)
    semi, link = pick(rng, SEMI)
    sv = semi_verb(semi)
    tense = pick(rng, ["present", "present", "present", "futur", "imparfait"])
    conj = fr.conjugate(sv, tense, person)
    v = V(pick(rng, INF_VERBS))
    tail = predicate(rng, v, person)
    if link == "de" and fr.starts_with_vowel(v.inf):
        body = sentence(fr.with_subject(subj, conj), "d'" + v.inf, tail)
    else:
        body = sentence(fr.with_subject(subj, conj), link, v.inf, tail)
    third = last_word(tail) or subj
    if third in (conj, v.inf):
        third = fr.capitalize(subj) if body.startswith(fr.capitalize(subj)) else subj
    if p.get("ask") == "conj":
        return {"prompt": "Le verbe conjugué : « %s »" % body, "options": opts(conj, [v.inf, third])}
    return {"prompt": "Le verbe à l'infinitif : « %s »" % body, "options": opts(v.inf, [conj, third])}


FAMILIES = [  # verb, noun, other noun / person
    ("courir", "course", "coureur"), ("chanter", "chanson", "chanteur"), ("danser", "danse", "danseur"),
    ("nager", "nage", "nageur"), ("jouer", "jeu", "joueur"), ("patiner", "patin", "patineur"),
    ("dessiner", "dessin", "dessinateur"), ("marcher", "marche", "marcheur"), ("lire", "lecture", "lecteur"),
    ("écrire", "écriture", "écrivain"), ("dormir", "sommeil", "dormeur"), ("sauter", "saut", "sauteur"),
    ("voler", "vol", "voleur"), ("pêcher", "pêche", "pêcheur"), ("skier", "ski", "skieur"),
    ("construire", "construction", "constructeur"), ("vendre", "vente", "vendeur"), ("jardiner", "jardin", "jardinier"),
    ("cuisiner", "cuisine", "cuisinier"), ("peindre", "peinture", "peintre"), ("chasser", "chasse", "chasseur"),
    ("voyager", "voyage", "voyageur"), ("travailler", "travail", "travailleur"), ("grimper", "grimpe", "grimpeur"),
    ("rêver", "rêve", "rêveur"), ("acheter", "achat", "acheteur"), ("glisser", "glissade", "glissoire"),
    ("camper", "camping", "campeur"), ("nettoyer", "nettoyage", "nettoyeur"), ("explorer", "exploration", "explorateur"),
]
WHICH_PROMPTS = ["On peut dire « ne pas ___ ». Lequel est un verbe ?", "Lequel est un verbe à l'infinitif ?",
                 "Lequel peut suivre « Je vais… » ?"]


@register("fr_conjugaison.inf_which")
def inf_which(rng, p):
    """« On peut dire « ne pas ___ ». Lequel est un verbe ? » (course, coureur, courir)."""
    verb_, noun_, other = pick(rng, FAMILIES)
    return {"prompt": pick(rng, WHICH_PROMPTS), "options": opts(verb_, [noun_, other])}


FILL_FRAMES = ["Nous allons", "Je vais", "Tu dois", "Elle aime", "Il commence à", "{Name} a oublié de",
               "{Name} veut", "Il faut", "Nous pouvons", "{Name} apprend à", "J'essaie de", "Vous devez",
               "Ils préfèrent", "Tu vas", "On va"]
BEFORE = ["manger", "goûter", "cuisiner", "dîner", "souper"]


@register("fr_conjugaison.inf_fill")
def inf_fill(rng, p):
    """« Nous allons ___ une tuque. »: after a preposition or a conjugated verb, the
    infinitive (not the participle « acheté », nor « achetez »)."""
    if rng.random() < 0.15:
        v = V(pick(rng, BEFORE))
        n = name(rng)[0]
        prompt = "Avant de ___, %s se lave les mains." % n
    else:
        v = pick(rng, [x for x in verbs_for_subject(PERSON_CATS) if x.group == "er"])
        frame = pick(rng, FILL_FRAMES).replace("{Name}", name(rng)[0])
        first = frame.split()[0]
        person = {"Nous": 3, "Je": 0, "J'essaie": 0, "Tu": 1, "Vous": 4, "Ils": 5}.get(first, 2)
        prompt = sentence(frame, "___", predicate(rng, v, person))
    return {"prompt": prompt,
            "options": opts(v.inf, [v.pp, fr.conjugate(v, "present", 4), fr.conjugate(v, "present", 2)])}


# ----------------------------------------------------------------------------- cg: -cer and -ger verbs
CER = {
    "commencer": ["le match", "la partie", "{sa} leçon", "le casse-tête"], "lancer": ["la balle", "le ballon", "des cailloux"],
    "avancer": ["vite", "lentement", "vers la porte", "dans la file"], "placer": ["les chaises", "le sapin", "les assiettes"],
    "effacer": ["le tableau", "la phrase", "{son} dessin"], "tracer": ["une ligne", "un cercle", "un carré"],
    "prononcer": ["le mot", "{son} nom", "la phrase"], "annoncer": ["la nouvelle", "le gagnant", "la météo"],
    "remplacer": ["la pile", "le professeur", "{son} crayon"], "déplacer": ["la table", "les chaises", "le divan"],
    "enfoncer": ["le clou", "le piquet"], "percer": ["le ballon", "un trou"], "pincer": ["la corde", "le bras de {son} frère"],
}
GER = {
    "manger": ["des pommes", "une crêpe", "du pain", "{son} lunch"], "plonger": ["dans le lac", "dans la piscine"],
    "changer": ["{ses} bottes", "de chandail", "la pile"], "ranger": ["{sa} chambre", "{ses} jouets", "la vaisselle"],
    "ronger": ["un os", "une carotte"], "nager": ["vite", "dans le lac", "sous l'eau"], "bouger": ["beaucoup", "sans arrêt"],
    "partager": ["le gâteau", "les biscuits", "{ses} crayons"], "voyager": ["en train", "en avion", "en autobus"],
    "corriger": ["la dictée", "les fautes", "{son} texte"], "mélanger": ["la pâte", "les couleurs", "les cartes"],
    "arranger": ["les fleurs", "{sa} coiffure"], "échanger": ["des cartes", "des autocollants"],
    "charger": ["le camion", "la voiture"], "encourager": ["l'équipe", "les joueurs"], "diriger": ["l'orchestre", "la chorale"],
    "déménager": ["en juillet", "à la campagne"], "allonger": ["la corde", "le pas"],
}
SUBJ_OVERRIDE = {"ronger": ["le chien", "le castor", "la souris", "l'écureuil"]}


def cg_verb(rng, kind):
    table = CER if kind == "cer" else GER
    inf = pick(rng, sorted(table))
    return mk(inf, stem="c" if kind == "cer" else "g"), table[inf]


def no_soft(form, kind, v):
    """The form written without the ç / the e (commencons, mangait)."""
    stem = v.inf[:-2]
    if kind == "cer":
        return form.replace(stem[:-1] + "ç", stem, 1)
    return form.replace(stem + "e", stem, 1)


@register("fr_conjugaison.cg")
def cg(rng, p):
    """« Nous ___ le match. (commencer) »: c → ç and g → ge before a and o."""
    kind = p.get("kind", "cer")
    tense = p.get("tense", "present")
    person = int(p.get("p", 3))
    v, tails = cg_verb(rng, kind)
    hint = ""
    if tense == "participe":
        right = present_participle(v)
        main = pick(rng, ["Il lit", "Elle sourit", "{n} chante", "{n} rêve", "Il siffle", "Elle écoute la radio",
                          "{n} rit", "Il parle"]).replace("{n}", name(rng)[0])
        alone = v.inf in ("nager", "bouger", "avancer", "plonger", "voyager")
        tail = tail_for(rng, tails, 2) if not alone or rng.random() < 0.3 else ""
        prompt = "%s en ___%s. (%s)" % (main, (" " + tail) if tail else "", v.inf)
        return {"prompt": prompt, "options": opts(right, [no_soft(right, kind, v)])}
    if v.inf in SUBJ_OVERRIDE and person in (2, 5):
        subj = pick(rng, SUBJ_OVERRIDE[v.inf])
        if person == 5:
            subj = fr.GN(fr.noun(subj.split()[-1].lstrip("l'")) if subj.split()[-1].lstrip("l'") in [n.sing for n in fr.nouns()] else fr.noun("chien"), "p", "def").text
    else:
        subj, _g = subject(rng, person)
    tense_key = "imparfait" if tense == "imparfait" else "present"
    right = fr.conjugate(v, tense_key, person)
    wrongs = []
    if p.get("trap") == "e":
        # before e, no cedilla: commencent, placez (commençent / plaçez are wrong)
        stem = v.inf[:-2]
        wrongs.append(right.replace(stem, stem[:-1] + "ç", 1))
        hint = "Devant e, pas de cédille : le c fait déjà le son « s »."
    else:
        wrongs.append(no_soft(right, kind, v))
        if tense == "imparfait":
            if kind == "cer" and person not in (1,):
                stem = v.inf[:-2]
                wrongs.append(stem + "e" + fr.ENDINGS["imparfait"][person])
            elif kind == "ger" and person == 5:
                wrongs.append(fr.conjugate(v, "imparfait", 2))
            elif kind == "ger" and person == 2 and p.get("three"):
                wrongs.append(fr.conjugate(v, "imparfait", 5))
    tail = tail_for(rng, tails, person)
    return {"prompt": "%s %s. (%s)" % (start(rng, subj, right, tail, tense_key), tail, v.inf),
            "options": opts(right, wrongs), "hint": hint}


# ----------------------------------------------------------------------------- rad: stem-changing verbs
RAD = {
    "e_grave": {"acheter": ["du pain", "des pommes", "un cadeau", "des billes"], "lever": ["la main", "le bras", "la tête"],
                "peser": ["les pommes", "la farine", "{son} sac"], "promener": ["le chien", "{son} chien", "{sa} petite sœur"],
                "enlever": ["{ses} bottes", "{son} manteau", "{sa} tuque"], "amener": ["{son} ami", "le chien", "{sa} cousine"],
                "emmener": ["{sa} sœur", "les enfants", "{son} frère"], "soulever": ["la boîte", "le sac", "la table"],
                "semer": ["des graines", "des carottes", "des fleurs"], "achever": ["{son} dessin", "{son} travail"],
                "geler": ["dehors", "cette nuit"]},
    "double": {"appeler": ["le chien", "{sa} sœur", "le médecin", "{son} ami", "{sa} grand-mère", "les enfants", "le chat"],
               "jeter": ["les papiers", "la balle", "le ballon", "{son} papier", "les pelures", "un caillou dans le lac", "{son} vieux crayon"],
               "épeler": ["le mot", "{son} nom", "la réponse", "le mot « chat »", "{son} prénom"],
               "rappeler": ["{sa} tante", "le dentiste", "{son} ami", "{son} cousin", "la règle"],
               "feuilleter": ["le livre", "un album", "le journal", "une revue", "le catalogue"],
               "projeter": ["un film", "des images", "des photos"], "ficeler": ["le paquet", "le colis"],
               "étiqueter": ["les pots", "{ses} cahiers"]},
    "y": {"nettoyer": ["la cuisine", "le plancher", "la table", "{sa} chambre", "les fenêtres", "le garage"],
          "essuyer": ["la vaisselle", "la table", "{ses} mains", "les verres", "{ses} bottes"],
          "envoyer": ["un courriel", "une lettre", "un message", "une carte postale", "un colis"],
          "employer": ["un crayon", "des ciseaux", "une règle", "une gomme"],
          "appuyer": ["sur le bouton", "sur la sonnette", "sur la touche"],
          "tutoyer": ["{son} ami", "{son} cousin", "les élèves"], "broyer": ["les noix", "le poivre"]},
    "e_aigu": {"céder": ["{sa} place", "{son} tour"], "préférer": ["le chocolat", "la tire", "les pommes", "le soccer"],
               "répéter": ["la question", "la phrase", "le mot"], "compléter": ["la phrase", "le tableau", "{son} album"],
               "posséder": ["un vélo", "une collection de cartes"], "sécher": ["{ses} cheveux", "la vaisselle"],
               "célébrer": ["{son} anniversaire", "la victoire"], "régler": ["le problème", "le réveil"]},
}


def rad_wrongs(v, person, right):
    """The stem mistakes: the unchanged stem before a silent ending, the changed stem with
    nous / vous, the wrong change (achette, appèle), the -yent ending."""
    stem = v.inf[:-2]
    cls = v.stem_class
    regular = stem + fr.ENDINGS["present"]["er"][person]
    out = []
    end = fr.ENDINGS["present"]["er"][person]
    if person in fr.MUTE:
        out.append(regular)  # achete, appele, nettoye(nt), céde
        if cls == "e_grave" and stem[-1] in "tl":
            out.append(stem + stem[-1] + end)  # achette, gelle
        elif cls == "double":
            i = stem.rfind("e")
            out.append(stem[:i] + "è" + stem[i + 1:] + end)  # appèle
        elif cls == "y" and person in (0, 1, 2):
            out.append(stem[:-1] + "i" + ("t" if person == 2 else "s"))  # envoit, envois
        elif cls == "e_aigu":
            i = stem.rfind("é")
            out.append(stem[:i] + "e" + stem[i + 1:] + end)  # préfere
    else:
        changed = fr._changed_stem(v, stem)
        out.append(changed + end)  # achètons, appellons, nettoions
    return [w for w in out if w != right]


@register("fr_conjugaison.rad")
def rad(rng, p):
    """« J'___ du pain. (acheter) »: the stem changes before a silent ending only."""
    cls = {"grave": "e_grave", "aigu": "e_aigu"}.get(p.get("cls", "grave"), p.get("cls"))
    person = int(p.get("p", 0))
    table = RAD[cls]
    choices = [k for k in table if table[k] and not (k == "geler" and person != 2)]
    if p.get("pron") and person in (0, 3) and rng.random() < 0.6:
        v = mk("appeler", stem="double")
        right = fr.conjugate(v, "present", person)
        refl = {0: "m'", 3: "nous "}[person]
        if person == 0:
            who = name(rng)[0]
            prompt = "Je %s___ %s. (appeler)" % (refl, who)
        else:
            a = name(rng)[0]
            b = pick(rng, [x for x in NAMES_F + NAMES_M if x != a])
            prompt = "Nous %s___ %s et %s. (appeler)" % (refl, a, b)
        return {"prompt": prompt, "options": opts(right, rad_wrongs(v, person, right))}
    inf = pick(rng, choices)
    v = mk(inf, stem=cls)
    right = fr.conjugate(v, "present", person)
    if inf == "geler":
        return {"prompt": "Il ___ %s. (geler)" % pick(rng, table[inf]), "options": opts(right, rad_wrongs(v, person, right))}
    subj, _g = subject(rng, person)
    tail = tail_for(rng, table[inf], person)
    return {"prompt": "%s %s. (%s)" % (start(rng, subj, right, tail), tail, inf),
            "options": opts(right, rad_wrongs(v, person, right))}


# ----------------------------------------------------------------------------- pmt: prendre, mettre, tenir, venir, rendre
PMT = {
    "prendre": {"prendre": ["le bus", "le métro", "l'autobus", "une pomme", "{son} manteau", "{son} temps", "le train",
                            "{sa} tuque", "une photo", "le chemin du parc", "{son} sac", "un bain"],
                "comprendre": ["la question", "la leçon", "le problème", "l'histoire"],
                "apprendre": ["la leçon", "{sa} poésie", "à nager", "l'anglais"],
                "reprendre": ["{sa} place", "du gâteau", "la route"],
                "surprendre": ["{son} ami", "tout le monde"]},
    "mettre": {"mettre": ["{sa} tuque", "{son} manteau", "{ses} bottes", "la table", "{ses} mitaines", "{son} foulard",
                          "du sel dans la soupe", "la lettre à la poste", "{son} pyjama"],
               "remettre": ["{son} devoir", "{son} chandail", "le jeu dans la boîte", "{ses} souliers"],
               "promettre": ["de venir", "un cadeau", "d'être sage", "de ranger", "de revenir tôt"]},
    "tenir": {"tenir": ["la rampe", "le drapeau", "{sa} promesse", "la porte", "la corde", "le parapluie", "la laisse du chien",
                        "le bout de la corde", "{son} crayon"],
              "retenir": ["{sa} leçon", "la porte", "{son} souffle", "le numéro", "la réponse"],
              "obtenir": ["une bonne note", "un prix", "une médaille", "un autographe", "la permission"]},
    "venir": {"venir": ["avec toi", "ce soir", "demain", "à la fête", "avec nous", "à pied", "en autobus", "te voir",
                        "jouer", "dimanche", "plus tard"],
              "revenir": ["de l'école", "du parc", "demain", "ce soir", "de voyage", "du chalet", "à la maison", "bientôt"]},
    "rendre": {"rendre": ["le livre", "la balle", "{son} devoir", "la monnaie", "visite à {sa} tante", "le crayon"],
               "vendre": ["des biscuits", "{son} vélo", "des billets", "de la limonade"],
               "attendre": ["l'autobus", "{son} ami", "la fin du film"], "entendre": ["la musique", "un bruit", "les oiseaux"],
               "répondre": ["à la question", "vite", "au téléphone"], "perdre": ["{sa} tuque", "la partie", "{ses} clés"],
               "descendre": ["l'escalier", "la côte"], "défendre": ["{son} ami", "le but"]},
}
PMT_IRR = {"prendre": "prendre", "comprendre": "prendre", "apprendre": "prendre", "reprendre": "prendre",
           "surprendre": "prendre", "mettre": "mettre", "remettre": "mettre", "promettre": "mettre",
           "tenir": "tenir", "retenir": "tenir", "obtenir": "tenir", "venir": "venir", "revenir": "venir"}


def pmt_verb(inf):
    base = PMT_IRR.get(inf)
    if not base:
        return mk(inf, "re")
    if inf == base or inf in ("comprendre", "apprendre", "revenir"):
        return V(inf)
    prefix = inf[:-len(base)]
    t = fr.verb(base).irr
    irr = {k: ([prefix + f for f in val] if isinstance(val, list) else prefix + val) for k, val in t.items()}
    return mk(inf, "irr", irr=irr)


def pmt_wrongs(v, person, right):
    f = person_forms(v)
    inf_stem = v.inf[:-2] if v.inf.endswith("re") else v.inf[:-2]
    nous_stem, ils_stem = f[3][:-3], f[5][:-3]
    if person in (0, 1):
        cands = [f[2], right[:-1], right[:-2] + "t", f[2] + f[2][-1] + "e"]
    elif person == 2:
        if right.endswith("d"):
            fake = right[:-1] + "t"
        elif right.endswith("et"):
            fake = right + "te"
        else:
            fake = right[:-1]
        cands = [f[0], fake, f[5]]
    elif person == 3:
        cands = [inf_stem + "ons", ils_stem + "ons", right.replace("tt", "t"), right[:-1] + "t", f[4]]
    elif person == 4:
        cands = [inf_stem + "ez", ils_stem + "ez", right.replace("tt", "t"), f[3], f[5]]
    else:
        cands = [nous_stem + "ent", inf_stem + "ent", right.replace("nn", "n"), f[2], f[1]]
    return [c for c in cands if c and c != right]


@register("fr_conjugaison.pmt")
def pmt(rng, p):
    """« Je ___ le bus. (prendre) »: the present of prendre, mettre, tenir, venir, rendre
    and their family (comprendre, remettre, obtenir, revenir, vendre…)."""
    family = PMT[p.get("v", "prendre")]
    person = int(p.get("p", 0))
    inf = pick(rng, sorted(family))
    v = pmt_verb(inf)
    right = fr.conjugate(v, "present", person)
    subj, _g = subject(rng, person)
    tail = tail_for(rng, family[inf], person)
    return {"prompt": "%s %s. (%s)" % (start(rng, subj, right, tail), tail, inf),
            "options": opts(right, pmt_wrongs(v, person, right))}


# ----------------------------------------------------------------------------- imp: imperative
IMP_POOLS = {
    "er": ["ranger", "manger", "fermer", "laver", "porter", "chercher", "apporter", "ramasser", "nettoyer", "lancer",
           "enlever", "écouter", "regarder", "attraper", "essuyer", "préparer", "goûter"],
    "ir": ["finir", "choisir", "remplir", "bâtir"],
    "irr": ["prendre", "mettre", "faire", "lire", "écrire", "dire", "boire", "venir", "partir", "dormir", "courir",
            "tenir", "rendre", "attendre", "répondre", "descendre", "ouvrir"],
}
IMP_TAILS = {
    "fermer": ["la porte", "la fenêtre", "{ton} livre"], "enlever": ["{tes} bottes", "{ton} manteau", "{ta} tuque"],
    "écouter": ["bien", "la consigne", "{ton} professeur"], "regarder": ["le tableau", "devant {toi}"],
    "faire": ["attention", "{ton} lit", "{tes} devoirs", "la vaisselle"], "lire": ["ce texte", "la consigne", "{ton} livre"],
    "écrire": ["{ton} nom", "la date", "une phrase"], "dire": ["merci", "bonjour", "la vérité"],
    "boire": ["{ton} lait", "de l'eau"], "venir": ["vite", "ici", "avec moi"], "partir": ["maintenant", "tôt", "à l'heure"],
    "dormir": ["bien", "un peu"], "courir": ["vite", "jusqu'au parc"], "tenir": ["la rampe", "la porte", "bien la corde"],
    "rendre": ["le livre", "la balle"], "attendre": ["ici", "{ton} tour", "un peu"], "répondre": ["à la question", "vite"],
    "descendre": ["l'escalier", "doucement"], "ouvrir": ["la porte", "la fenêtre", "{ton} cahier"],
    "finir": ["{ton} devoir", "{ton} assiette", "{ton} dessin"], "choisir": ["un livre", "{ta} place", "une couleur"],
    "remplir": ["{ton} verre", "la bouteille", "le seau"], "bâtir": ["une cabane", "un fort de neige"],
    "prendre": ["{ton} manteau", "un parapluie", "{ta} tuque", "le crayon"], "mettre": ["{tes} bottes", "{ta} tuque", "la table"],
}
WHO = {1: ["", "À un ami : ", "À ton frère : ", "À ta sœur : "], 4: ["", "Aux élèves : ", "À tes amis : "],
       3: ["Avec « nous » : "]}


def imp_poss(text, person):
    det = {1: ("ton", "ta", "tes", "toi"), 3: ("notre", "notre", "nos", "nous"), 4: ("votre", "votre", "vos", "vous")}[person]
    for tok, val in zip(("{ton}", "{ta}", "{tes}", "{toi}"), det):
        text = text.replace(tok, val)
    return re.sub(r"\bta (?=[aeéèêiouh])", "ton ", text)


def imp_tail(rng, v, person):
    if v.inf in IMP_TAILS:
        return imp_poss(pick(rng, IMP_TAILS[v.inf]), person)
    return predicate(rng, v, person) if v.transitive else pick(rng, ["vite", "doucement", "maintenant"])


BE_ADJ = [  # (m sing, f sing, m plur, f plur) written out
    ("patient", "patiente", "patients", "patientes"), ("prudent", "prudente", "prudents", "prudentes"),
    ("sage", "sage", "sages", "sages"), ("calme", "calme", "calmes", "calmes"),
    ("gentil", "gentille", "gentils", "gentilles"), ("prêt", "prête", "prêts", "prêtes"),
    ("poli", "polie", "polis", "polies"), ("attentif", "attentive", "attentifs", "attentives"),
    ("courageux", "courageuse", "courageux", "courageuses"), ("sérieux", "sérieuse", "sérieux", "sérieuses"),
    ("à l'heure", "à l'heure", "à l'heure", "à l'heure"),
    ("fier de toi", "fière de toi", "fiers de vous", "fières de vous"),
    ("doux avec le chat", "douce avec le chat", "doux avec le chat", "douces avec le chat"),
]
BE_WHO = {1: [("À ton frère : ", "m"), ("À ta sœur : ", "f"), ("À un ami : ", "m"), ("À une amie : ", "f"),
              ("À ton cousin : ", "m"), ("À ta cousine : ", "f")],
          4: [("Aux élèves : ", "m"), ("Aux filles : ", "f"), ("À tes amis : ", "m"), ("À tes cousines : ", "f"),
              ("Aux joueurs : ", "m")]}
AVOIR_TAILS = ["N'{x} pas peur !", "{X} confiance !", "{X} du courage !", "{X} de la patience !", "N'{x} pas peur du noir !",
               "N'{x} pas honte !", "{X} confiance en {toi} !", "{X} du plaisir !", "{X} une bonne journée !",
               "N'{x} crainte !", "{X} un peu de patience !"]
ALLER_TAILS = ["au parc", "chercher {ton} manteau", "voir dehors", "à l'école", "jouer dehors", "au lit", "à la porte",
               "plus vite", "chez {ta} grand-mère", "à la cuisine", "aider {ton} père", "dans {ta} chambre",
               "au dépanneur", "voir le spectacle"]
IMP_SPECIAL = {
    "être": {1: ["Soit", "Es"], 4: ["Êtes", "Soyiez"], 3: ["Sommes", "Soyions"]},
    "avoir": {1: ["aies", "as"], 4: ["ayiez", "avez"]},
    "aller": {1: ["Vas", "Vais"], 4: ["Aller", "Allé"]},
}


@register("fr_conjugaison.imp_fill")
def imp_fill(rng, p):
    """« « ___ ta chambre ! » (ranger) »: the imperative has no subject; with « tu »,
    -er verbs take no s."""
    person = int(p.get("p", 1))
    special = p.get("v")
    who = pick(rng, WHO[person])
    if special in IMP_SPECIAL:
        wrongs = IMP_SPECIAL[special][person]
        v = V(special)
        right = fr.imperatif(v, person)
        if special == "être":
            who, g = pick(rng, BE_WHO[person])
            forms = pick(rng, BE_ADJ)
            adj = forms[(2 if person == 4 else 0) + (1 if g == "f" else 0)]
            return {"prompt": "%s« ___ %s ! » (être)" % (who, adj),
                    "options": opts(fr.capitalize(right), wrongs)}
        if special == "avoir":
            tail = imp_poss(pick(rng, AVOIR_TAILS), person)
            low = tail.startswith("N'")
            body = tail.replace("{x}", "___").replace("{X}", "___")
            return {"prompt": "%s« %s » (avoir)" % (who, body),
                    "options": opts(right if low else fr.capitalize(right), wrongs if low else [fr.capitalize(w) for w in wrongs])}
        tail = imp_poss(pick(rng, ALLER_TAILS), person)
        return {"prompt": "%s« ___ %s ! » (aller)" % (who, tail), "options": opts(fr.capitalize(right), wrongs)}
    grp = p.get("grp", "er")
    inf = pick(rng, IMP_POOLS[grp])
    v = V(inf) if inf not in ("fermer", "enlever") else mk(inf, stem="e_grave" if inf == "enlever" else "")
    right = fr.imperatif(v, person)
    tail = imp_tail(rng, v, person)
    end = pick(rng, [" !", " !", ", s'il te plaît." if person == 1 else ", s'il vous plaît." if person == 4 else " !"])
    body = "« ___ %s%s »" % (tail, end)
    if person == 1:
        wrongs = [fr.conjugate(v, "present", 1) if grp == "er" else fr.conjugate(v, "present", 2), v.pp, v.inf]
    elif person == 4:
        wrongs = [v.inf, v.pp, fr.conjugate(v, "present", 5)]
    else:
        wrongs = [fr.conjugate(v, "present", 4), fr.conjugate(v, "present", 5)]
    return {"prompt": "%s%s (%s)" % (who, body, inf),
            "options": opts(fr.capitalize(right), [fr.capitalize(w) for w in wrongs])}


@register("fr_conjugaison.imp_pick")
def imp_pick(rng, p):
    """« Quelle phrase est à l'impératif ? »: the one without a subject."""
    inf = pick(rng, IMP_POOLS["er"] + IMP_POOLS["ir"])
    v = V(inf) if inf not in ("fermer", "enlever") else mk(inf, stem="e_grave" if inf == "enlever" else "")
    tail2 = imp_tail(rng, v, 1)
    tail3 = tail2.replace("ton ", "son ").replace("ta ", "sa ").replace("tes ", "ses ")
    imp = sentence(fr.imperatif(v, 1), tail2)
    ind = sentence("Tu", fr.conjugate(v, "present", 1), tail2)
    third = sentence(pick(rng, ["Il", "Elle"]), fr.conjugate(v, "present", 2), tail3)
    question = fr.capitalize(fr.clean("%s-tu %s" % (fr.conjugate(v, "present", 1), tail2))) + " ?"
    return {"prompt": "Quelle phrase est à l'impératif ?",
            "options": opts(imp, [ind, pick(rng, [third, question])])}


# ----------------------------------------------------------------------------- sub: subjunctive
SUB_LEADS = ["Il faut", "Il est important", "Mon père veut", "Ma mère aimerait", "Le professeur demande",
             "Je veux", "J'aimerais", "Nous voulons"]
SUB_SPECIAL = {
    "être": ["à l'heure", "là", "à la maison", "au rendez-vous"],
    "avoir": ["du courage", "du temps", "de la patience", "un bon lunch", "chaud"],
    "aller": ["à l'école", "au lit", "chez le dentiste", "au parc"],
    "faire": ["attention", "{ses} devoirs", "la vaisselle", "un effort", "{son} lit"],
    "prendre": ["{son} lunch", "l'autobus", "{son} temps", "un parapluie"],
    "venir": ["demain", "à la fête", "avec nous", "tôt"],
    "partir": ["tôt", "maintenant", "à l'heure", "avant la nuit"],
    "pouvoir": ["venir", "jouer dehors", "nous aider", "dormir"],
    "savoir": ["la réponse", "nager", "{sa} leçon"],
}
SUB_FAKES = {("avoir", 5): "ayent", ("aller", 1): "alles", ("faire", 4): "fassez", ("partir", 3): "partissions",
             ("être", 4): "soyiez", ("être", 3): "soyions", ("avoir", 4): "ayiez", ("pouvoir", 1): "pouves"}


def sub_lead(rng, person):
    leads = [x for x in SUB_LEADS if not (person == 0 and x.startswith(("Je", "J'")))
             and not (person == 3 and x.startswith("Nous"))]
    return pick(rng, leads)


@register("fr_conjugaison.sub_fill")
def sub_fill(rng, p):
    """« Il faut que je ___ mes devoirs. (finir) »: after « il faut que », the subjunctive."""
    person = int(p.get("p", 1))
    special = p.get("v")
    if special:
        v = V(special)
        tail = poss_fill(pick(rng, [t for t in SUB_SPECIAL[special] if not (person == 3 and "nous" in t)]), person)
        g = pick(rng, "mf")
        if special == "être" and rng.random() < 0.6:
            forms = pick(rng, [f for f in BE_ADJ if "toi" not in f[0] and f[0] != "à l'heure"])
            tail = forms[(2 if person >= 3 else 0) + (1 if g == "f" else 0)]
    elif p.get("grp") == "ir":
        v = V(pick(rng, sorted(IR_TAILS)))
        tail = poss_fill(pick(rng, IR_TAILS[v.inf]), person)
        g = pick(rng, "mf")
    else:
        pool = [x for x in verbs_for_subject(PERSON_CATS) if x.group == "er" and x.aux == "avoir"
                and x.inf not in ("rêver", "crier")]
        v = pick(rng, pool)
        tail = predicate(rng, v, person)
        g = pick(rng, "mf")
    subj, _g = subject(rng, person, g)
    right = fr.subjonctif(v, person)
    que_subj = fr.que(subj)
    body = "%s %s" % (sub_lead(rng, person), que_subj)
    if subj == "je" and fr.starts_with_vowel(right):
        body = body[:-2] + "j'___"
    else:
        body += " ___"
    other = {0: 1, 1: 0, 2: 5, 3: 4, 4: 3, 5: 2}[person]
    cands = [fr.conjugate(v, "present", person), fr.conjugate(v, "imparfait", person), fr.subjonctif(v, other),
             v.inf, SUB_FAKES.get((v.inf, person))]
    first, rest = cands[0], [c for c in cands[1:] if c]
    rng.shuffle(rest)
    return {"prompt": "%s. (%s)" % (fr.clean("%s %s" % (body, tail)), v.inf), "options": opts(right, [first] + rest)}


@register("fr_conjugaison.sub_mode")
def sub_mode(rng, p):
    """« Le mode de « qu'il finisse » : » indicatif, subjonctif or impératif."""
    v = V(pick(rng, ["finir", "chanter", "prendre", "faire", "venir", "partir", "manger", "choisir", "lire", "écrire",
                     "ranger", "dormir", "boire", "mettre", "aller", "être", "avoir"]))
    r = rng.random()
    person = pick(rng, range(6))
    subj = fr.subject_pronoun(person, pick(rng, "mf"))
    if r < 0.5:
        shown, right = "%s %s" % (fr.que(subj), fr.subjonctif(v, person)), "subjonctif"
        if subj == "je" and fr.starts_with_vowel(fr.subjonctif(v, person)):
            shown = "que j'" + fr.subjonctif(v, person)
    elif r < 0.8:
        shown, right = fr.with_subject(subj, fr.conjugate(v, "present", person)), "indicatif"
    else:
        ip = pick(rng, [1, 3, 4])
        shown, right = fr.capitalize(fr.imperatif(v, ip)) + " !", "impératif"
    return {"prompt": "Le mode de « %s » :" % shown,
            "options": opts(right, ["indicatif", "subjonctif", "impératif"], order=["indicatif", "subjonctif", "impératif"])}


# ----------------------------------------------------------------------------- pc: passé composé
MOTION = ["partir", "arriver", "aller", "tomber", "rester", "venir", "revenir", "entrer", "sortir", "monter",
          "descendre"]
MOTION_TAILS = {"partir": ["tôt", "en voyage"], "arriver": ["en retard", "à l'école"], "aller": ["au parc", "au cinéma"],
                "tomber": ["dans la neige", "de l'arbre"], "rester": ["à la maison", "au chalet"],
                "venir": ["hier", "à la fête"], "revenir": ["de l'école", "hier soir"], "entrer": ["dans la classe"],
                "sortir": ["dehors", "tôt"], "monter": ["dans l'autobus"], "descendre": ["au sous-sol"]}


def compound_sentence(rng, person, v, tense="passe_compose", with_tail=True):
    """(sentence, subject, aux form, participle) of a compound tense."""
    subj, g = subject(rng, person)
    n = "p" if person >= 3 else "s"
    aux = fr.conjugate(V(v.aux), fr.COMPOUND[tense], person)
    pp = v.pp_agreed(g, n) if v.aux == "être" else v.pp
    if v.aux == "être":
        tail = pick(rng, MOTION_TAILS.get(v.inf, ["hier"])) if with_tail else ""
    else:
        tail = predicate(rng, v, person) if with_tail and v.transitive else (pick(rng, ["hier", "ce matin"]) if with_tail else "")
    return sentence(fr.with_subject(subj, aux), pp, tail), subj, aux, pp


def first_word(text):
    return re.split(r"[\s']", text)[0]


@register("fr_conjugaison.pc_part")
def pc_part(rng, p):
    """« L'auxiliaire : « Zoé a chanté. » » / « Le participe passé : « Nous avons mangé. » »."""
    aux = p.get("aux", "avoir")
    person = pick(rng, range(6))
    if aux == "être":
        v = V(pick(rng, MOTION))
    else:
        v = pick(rng, [x for x in verbs_for_subject(PERSON_CATS) if x.aux == "avoir"])
    body, subj, a, pp = compound_sentence(rng, person, v)
    s_word = first_word(fr.capitalize(fr.with_subject(subj, a)))
    s_word = "Je" if s_word == "J" else s_word
    if " " in subj and " et " not in subj:
        s_word = subj.split()[-1]  # « mes amis » → amis
    if p.get("ask") == "pp":
        return {"prompt": "Le participe passé : « %s »" % body, "options": opts(pp, [a, s_word])}
    return {"prompt": "L'auxiliaire : « %s »" % body, "options": opts(a, [pp, s_word])}


@register("fr_conjugaison.pc_inf")
def pc_inf(rng, p):
    """« L'infinitif de « Jasmine a chanté » : »."""
    grp = p.get("grp", "er")
    if grp == "être":
        v = V(pick(rng, MOTION))
    else:
        v = pick(rng, [x for x in verbs_for_subject(PERSON_CATS) if x.aux == "avoir" and
                       (x.group == grp if grp in ("er", "ir") else x.group in ("re", "irr"))])
    person = pick(rng, range(6))
    subj, g = subject(rng, person)
    a = fr.conjugate(V(v.aux), "present", person)
    pp = v.pp_agreed(g, "p" if person >= 3 else "s") if v.aux == "être" else v.pp
    shown = "%s %s" % (fr.capitalize(fr.with_subject(subj, a)), pp)
    return {"prompt": "L'infinitif de « %s » :" % shown, "options": opts(v.inf, [v.aux, pp])}


IR_TAILS = {"finir": ["{ses} devoirs", "{son} dessin", "le casse-tête", "{son} assiette", "{son} livre"],
            "choisir": ["un livre", "{sa} place", "un dessert", "une couleur", "un jeu"],
            "remplir": ["{son} verre", "la bouteille", "le seau", "{son} sac"],
            "bâtir": ["une cabane", "un fort de neige", "un château de sable"]}

PP_WRONG = {
    "ouvrir": ["ouvri", "ouvrit"], "prendre": ["prendu", "prit"], "comprendre": ["comprendu", "comprit"],
    "apprendre": ["apprendu", "apprit"], "faire": ["fais", "faire"], "écrire": ["écri", "écrivé"],
    "voir": ["voir", "vue"], "mettre": ["mettu", "mit"], "savoir": ["savu", "sue"], "lire": ["lit", "lisé"],
    "boire": ["boit", "buvé"], "courir": ["couri", "courut"], "dire": ["dis", "disé"],
    "construire": ["construi", "construisé"], "tenir": ["tient", "tenit"], "recevoir": ["recevu", "reçut"],
}
PP_TAILS = {
    "ouvrir": ["la porte", "la fenêtre", "{son} cadeau", "la boîte"], "prendre": ["le bus", "une pomme", "{son} manteau", "des photos"],
    "comprendre": ["la question", "la leçon"], "apprendre": ["{sa} leçon", "à nager"],
    "faire": ["un dessin", "un gâteau", "{ses} devoirs", "la vaisselle"], "écrire": ["une lettre", "un poème", "une histoire"],
    "voir": ["ce film", "un renard", "la mer", "un arc-en-ciel"], "mettre": ["{sa} tuque", "{ses} bottes", "la table"],
    "savoir": ["la réponse", "{sa} leçon par cœur"], "lire": ["un roman", "ce livre", "{son} journal"],
    "boire": ["du lait", "{son} jus", "de l'eau"], "courir": ["très vite", "jusqu'au parc"], "dire": ["la vérité", "bonjour", "merci"],
    "construire": ["une cabane", "un fort de neige", "un château de sable"], "tenir": ["{sa} promesse", "la porte"],
    "recevoir": ["une lettre", "un cadeau", "un prix"],
}


@register("fr_conjugaison.pc_pp")
def pc_pp(rng, p):
    """« J'ai ___ mes devoirs. (finir) »: the past participle after « avoir »."""
    grp = p.get("grp", "er")
    person = int(p.get("p", 0))
    if grp == "irr":
        inf = pick(rng, sorted(PP_WRONG))
        v = V(inf)
        tail = poss_fill(pick(rng, PP_TAILS[inf]), person)
        wrongs = PP_WRONG[inf]
    elif grp == "ir":
        inf = pick(rng, sorted(IR_TAILS))
        v = V(inf)
        tail = poss_fill(pick(rng, IR_TAILS[inf]), person)
        wrongs = [fr.conjugate(v, "present", 2), v.inf]
    else:
        pool = [x for x in verbs_for_subject(PERSON_CATS, transitive=True) if x.group == grp and x.aux == "avoir"]
        v = pick(rng, pool)
        tail = predicate(rng, v, person)
        wrongs = [v.inf, fr.conjugate(v, "present", 4)]
    subj, _g = subject(rng, person)
    aux = fr.conjugate(fr.verb("avoir"), "present", person)
    head = fr.capitalize(fr.with_subject(subj, aux))
    if rng.random() < 0.5:
        front = pick(rng, ["Hier, ", "Ce matin, ", "Samedi, ", "Tout à l'heure, ", "La semaine passée, "])
        head = front + (head[0].lower() + head[1:] if subj[:1].islower() else head)
    return {"prompt": "%s ___ %s. (%s)" % (head, tail, v.inf), "options": opts(v.pp, wrongs)}


@register("fr_conjugaison.pc_transform")
def pc_transform(rng, p):
    """« Au passé composé, « Il mange. » devient… »."""
    person = pick(rng, range(6))
    g = pick(rng, "mf")
    subj = fr.subject_pronoun(person, g)
    v = V(pick(rng, ["manger", "chanter", "finir", "jouer", "partir", "arriver", "lire", "dormir", "courir", "tomber",
                     "danser", "rire", "écrire", "nager", "sortir", "choisir", "boire", "venir", "aller"]))
    now = sentence(fr.with_subject(subj, fr.conjugate(v, "present", person)))
    pc = sentence(fr.with_subject(subj, fr.compound(v, "passe_compose", person, g)))
    imp = sentence(fr.with_subject(subj, fr.conjugate(v, "imparfait", person)))
    fut = sentence(fr.with_subject(subj, fr.conjugate(v, "futur", person)))
    return {"prompt": "Au passé composé, « %s » devient…" % now, "options": opts(pc, [imp, fut])}


# ----------------------------------------------------------------------------- aux: avoir or être
AUX_ETRE = {
    "partir": ["tôt", "en voyage", "hier"], "arriver": ["hier", "en retard", "à l'heure"], "aller": ["au dépanneur", "au parc", "au cinéma"],
    "tomber": ["sur la glace", "dans la neige"], "rester": ["à la maison", "au chalet"], "venir": ["me voir", "à la fête"],
    "revenir": ["de voyage", "de l'école"], "entrer": ["dans la classe", "dans la maison"], "sortir": ["dehors", "jouer"],
    "monter": ["au grenier", "dans l'autobus"], "descendre": ["au sous-sol"], "naître": ["en mai", "en hiver", "à Québec"],
    "parvenir": ["au sommet", "à la ligne d'arrivée"], "rentrer": ["tard", "à la maison"],
}
PARVENIR = mk("parvenir", "irr", aux="être", irr={
    "present": ["parviens", "parviens", "parvient", "parvenons", "parvenez", "parviennent"], "futur": "parviendr",
    "subj": ["parvienne", "parviennes", "parvienne", "parvenions", "parveniez", "parviennent"], "pp": "parvenu"})
DIED = ["Le vieux chêne", "Mon poisson rouge", "La plante", "Le vieil arbre", "La fleur", "Le cactus", "Le hamster",
        "La vieille tortue", "Le rosier", "La tomate du jardin"]


def aux_verb(inf):
    if inf == "parvenir":
        return PARVENIR
    if inf == "rentrer":
        return mk("rentrer", aux="être")
    return V(inf)


@register("fr_conjugaison.aux_fill")
def aux_fill(rng, p):
    """« Elle ___ arrivée hier. »: « être » with a few verbs of movement and change (aller,
    arriver, partir, tomber, naître, mourir…), « avoir » with the others."""
    aux = p.get("aux", "être")
    person = int(p.get("p", 2))
    g = p.get("g") or pick(rng, "mf")
    n = "p" if person >= 3 else "s"
    if aux == "être" and person == 2 and p.get("died"):
        subj = pick(rng, DIED)
        g = "f" if subj.split()[0] in ("La",) else "m"
        pp = "morte" if g == "f" else "mort"
        tail = pick(rng, ["l'an passé", "cet hiver", "pendant l'été", "la semaine dernière", "hier",
                          "pendant les vacances", "au printemps"])
    elif aux == "être":
        inf = pick(rng, sorted(AUX_ETRE))
        v = aux_verb(inf)
        subj, g = subject(rng, person, g)
        pp = v.pp_agreed(g, n)
        tail = pick(rng, AUX_ETRE[inf])
    else:
        v = pick(rng, [x for x in verbs_for_subject(PERSON_CATS, transitive=True) if x.aux == "avoir"])
        subj, g = subject(rng, person, g)
        pp, tail = v.pp, predicate(rng, v, person)
    avoir = fr.conjugate(fr.verb("avoir"), "present", person)
    etre = fr.conjugate(fr.verb("être"), "present", person)
    right = etre if aux == "être" else avoir
    s = fr.capitalize(subj)
    head = "J'___" if subj == "je" and fr.starts_with_vowel(right) else "%s ___" % s
    if subj == "je" and fr.starts_with_vowel(avoir) != fr.starts_with_vowel(etre):
        head = "Je ___" if not fr.starts_with_vowel(right) else head
    return {"prompt": sentence(head, pp, tail), "options": opts(right, [avoir if aux == "être" else etre],
                                                                order=[avoir, etre])}


@register("fr_conjugaison.aux_or_verb")
def aux_or_verb(rng, p):
    """« Auxiliaire ou verbe ? « Zoé est partie. » »: followed by a past participle,
    « est » / « a » is the auxiliary; else it is the verb of the sentence."""
    which = p.get("verb") or pick(rng, ["avoir", "être"])
    is_aux = rng.random() < 0.5
    who, g = name(rng)
    if which == "être":
        form = "est"
        if is_aux:
            inf = pick(rng, sorted(AUX_ETRE))
            v = aux_verb(inf)
            rest = "%s %s" % (v.pp_agreed(g, "s"), pick(rng, AUX_ETRE[inf]))
            hint = "Un auxiliaire est suivi d'un participe passé : est %s." % v.pp_agreed(g, "s")
        else:
            rest = pick(rng, [fr.adjective(a).form(g, "s") for a in ("malade", "content", "fatigué", "fier", "prudent",
                                                                     "curieux", "heureux", "prêt")] +
                        ["au parc", "à l'école", "dans sa chambre", "en retard"])
            hint = "Pas de participe passé après « est » : c'est le verbe de la phrase."
    else:
        form = "a"
        if is_aux:
            v = pick(rng, [x for x in verbs_for_subject(PERSON_CATS, transitive=True) if x.aux == "avoir"])
            rest = "%s %s" % (v.pp, predicate(rng, v, 2))
            hint = "Un auxiliaire est suivi d'un participe passé : a %s." % v.pp
        else:
            rest = pick(rng, ["un chien", "un chat", "un vélo neuf", "faim", "froid", "dix ans", "une sœur", "un frère",
                              "une idée", "raison", "peur des araignées", "une tuque rouge", "les yeux bleus"])
            hint = "Pas de participe passé après « a » : c'est le verbe de la phrase."
    body = sentence(who, form, rest)
    return {"prompt": "Auxiliaire ou verbe ? « %s »" % body,
            "options": opts("auxiliaire" if is_aux else "verbe", ["auxiliaire", "verbe"], order=["auxiliaire", "verbe"]),
            "hint": hint}


# ----------------------------------------------------------------------------- tc: compound tenses
COMPOUNDS = ["passe_compose", "plus_que_parfait", "futur_anterieur", "conditionnel_passe"]
TC_VERBS = ["finir", "manger", "chanter", "jouer", "partir", "arriver", "venir", "rester", "lire", "écrire", "dormir",
            "gagner", "terminer", "tomber", "sortir", "choisir", "courir", "comprendre", "dîner", "patiner"]
AUX_TENSE = {"passe_compose": "au présent", "plus_que_parfait": "à l'imparfait", "futur_anterieur": "au futur",
             "conditionnel_passe": "au conditionnel"}


def tc_sentence(rng, tense, person=None, v=None, g=None):
    person = pick(rng, range(6)) if person is None else person
    g = g or pick(rng, "mf")
    v = v or V(pick(rng, TC_VERBS))
    subj = fr.subject_pronoun(person, g)
    return sentence(fr.with_subject(subj, fr.compound(v, tense, person, g))), person, v, g


@register("fr_conjugaison.tc_name")
def tc_name(rng, p):
    """« « J'avais fini. » est au… »."""
    tense = p.get("tense", "plus_que_parfait").replace(" ", "_")
    body, _p, _v, _g = tc_sentence(rng, tense)
    others = [t for t in COMPOUNDS if t != tense]
    rng.shuffle(others)
    return {"prompt": "« %s » est au…" % body,
            "options": opts(fr.TENSE_NAMES[tense], [fr.TENSE_NAMES[t] for t in others])}


@register("fr_conjugaison.tc_aux")
def tc_aux(rng, p):
    """« Futur antérieur (« j'aurai fini ») : l'auxiliaire est… »."""
    tense = p.get("tense", "plus_que_parfait").replace(" ", "_")
    body, _p, _v, _g = tc_sentence(rng, tense)
    others = [AUX_TENSE[t] for t in COMPOUNDS if t != tense]
    rng.shuffle(others)
    name_ = fr.capitalize(fr.TENSE_NAMES[tense])
    return {"prompt": "%s (« %s ») : l'auxiliaire est…" % (name_, body[:-1]), "options": opts(AUX_TENSE[tense], others)}


@register("fr_conjugaison.tc_pick")
def tc_pick(rng, p):
    """« Le verbe au plus-que-parfait : » — the same sentence in three compound tenses."""
    tense = p.get("tense", "plus_que_parfait").replace(" ", "_")
    body, person, v, g = tc_sentence(rng, tense)
    others = [t for t in COMPOUNDS if t != tense]
    rng.shuffle(others)
    wrongs = [tc_sentence(rng, t, person, v, g)[0] for t in others]
    return {"prompt": "Le verbe au %s :" % fr.TENSE_NAMES[tense], "options": opts(body, wrongs)}


# ----------------------------------------------------------------------------- inf: matching (task 137)
MATCH_REGULAR = ["manger", "chanter", "jouer", "ranger", "regarder", "marcher", "danser", "lancer", "acheter",
                 "nettoyer", "appeler", "sauter", "nager", "chercher", "trouver", "finir", "choisir", "grandir",
                 "remplir", "bâtir", "rougir", "réussir", "obéir"]
MATCH_IRREGULAR = ["aller", "faire", "pouvoir", "vouloir", "prendre", "mettre", "venir", "voir", "boire", "lire",
                   "écrire", "dire", "savoir", "devoir", "tenir", "courir", "dormir", "partir", "être", "avoir"]


@register("fr_conjugaison.match_inf")
def match_inf(rng, p):
    """Matching card: four conjugated verbs (with their subject), each with its infinitive;
    four different verbs, at least two of them irregular. Regular verbs come in the
    present, the imparfait or the futur; irregular ones in the present."""
    for _try in range(50):
        infs = rng.sample(MATCH_IRREGULAR, rng.choice([2, 3]))
        infs += rng.sample(MATCH_REGULAR, 4 - len(infs))
        pairs = []
        for inf in infs:
            v = mk(inf, "ir") if inf in ("réussir", "obéir") else V(inf)
            person = pick(rng, range(6))
            tense = "present" if inf in MATCH_IRREGULAR else pick(rng, ["present", "present", "imparfait", "futur"])
            form = fr.conjugate(v, tense, person)
            pairs.append((fr.with_subject(fr.subject_pronoun(person, pick(rng, "mf")), form), inf))
        if len({left for left, _inf in pairs}) == 4:
            break
    example = pairs[0][1]
    return {"prompt": "Associe chaque verbe conjugué à son infinitif.", "pairs": pairs,
            "hint": "Pour trouver l'infinitif, dis « il faut… » : il faut %s. L'infinitif ne change pas "
                    "selon le sujet." % example}
