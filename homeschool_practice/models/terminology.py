# -*- coding: utf-8 -*-
"""« prédicat » → « groupe verbe » (owner, 2026-12-06): the teaching nomenclature at this age
says « groupe sujet » (de qui ou de quoi on parle ?) and « groupe verbe » (qu'est-ce qu'on en
dit ?). ``rename_predicate`` rewrites a shipped text; the 19.0.3.0.0 migration applies it to
loaded decks (the loader never rewrites a card it already created). Plain Python."""
import re

SP = "[  ]"  # a loaded text has non-breaking spaces before « : » and inside « »

# whole sentences first (no redundant « groupe verbe … groupe du verbe »), then the words
REWRITES = [
    (r"un prédicat \(ce qu'on en dit, le groupe du verbe\)", "un groupe verbe (ce qu'on en dit)"),
    (r"Prédicat%s: le groupe du verbe\." % SP, "Groupe verbe : ce qu'on en dit."),
    (r"Il est le prédicat\.", "C'est ce qu'on dit du sujet."),
    (r"Le groupe du verbe joue le rôle de prédicat\.", "Le groupe verbe, c'est ce qu'on dit du sujet."),
    (r"Dans une phrase, le groupe du verbe joue le rôle de…", "Dans une phrase, ce qu'on dit du sujet, c'est…"),
    (r"Le prédicat(?=%s:)" % SP, "Le groupe verbe"),
    (r"Prédicat(?=%s:)" % SP, "Groupe verbe"),
    (r"\bun prédicat\b", "un groupe verbe"),
    (r"Prédicat", "Groupe verbe"),
    (r"prédicat", "groupe verbe"),
    # « groupe du verbe » → « groupe verbe » too (owner, 2026-12-06: one term throughout)
    (r"Groupes du verbe", "Groupes verbes"),
    (r"groupes du verbe", "groupes verbes"),
    (r"Groupe du verbe", "Groupe verbe"),
    (r"groupe du verbe", "groupe verbe"),
]


# texts to rewrite: « prédicat », and the one card whose answer was « prédicat »
MARKERS = ("rédicat", "joue le rôle de…", "roupe du verbe", "roupes du verbe")
SQL_LIKE = ["%rédicat%", "%joue le rôle de…%", "%roupe du verbe%", "%roupes du verbe%"]


def rename_predicate(text):
    """The text with « prédicat » replaced; unchanged (same object) when absent."""
    if not text or not any(m in text for m in MARKERS):
        return text
    for pattern, new in REWRITES:
        text = re.sub(pattern, lambda _m, new=new: new, text)
    return text
