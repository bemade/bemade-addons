# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
{
    "name": "Homeschool Practice",
    "version": "19.0.3.10.0",
    "category": "Education",
    "summary": "Short, frequent retrieval practice with game mechanics and family-defined rewards, "
    "touch-first (iPad).",
    "description": """
Homeschool Practice
===================

Short, frequent retrieval practice for home-schooled learners, with game
mechanics and family-defined rewards. Built for touch devices (iPad first).

Teach first, then practice
--------------------------
Practice items (multiplication facts, spelling, grammar cards…) are grouped in
decks (subject areas) and units (one times table, one grammar concept) linked to
curriculum items (``homeschool.item``). A unit stays locked until an adult has
taught it and unlocks it. Inside an unlocked unit, progression is automatic
(e.g. small multipliers first, larger ones as the first become secure), and
review sessions bring back items from every unlocked unit.

Server-side practice engine
---------------------------
The server chooses the next items (spaced repetition per learner and item),
records every attempt and tracks mastery per item (new → derived → automatic).
Mastery is a verdict for educators only: the learner is rewarded and
celebrated for doing the practice, never told which items he « knows ».
Front ends (the portal lesson screen now, other games later) only display items
and return answers, so learner history and progress are shared across them.

Starter decks a parent loads from the deck list: French grammar (homophones,
grammar, word classes, agreement, conjugation, syntax), math (« Les
fractions »: reading, comparing, fraction of a whole number, equivalent and
reduced fractions, ordering, fraction / decimal / percentage; « Les
conversions »: length, mass, capacity and time units, a fraction of a unit; « La géométrie »: plane
figures and polygons, triangles, quadrilaterals, the circle, angles and lines,
solids) and English (« English
grammar »: irregular plurals, the possessive 's, past tense spelling and
irregular verbs, capitals and end marks, one idea per sentence; hints in
English), linked to the Québec PDA curriculum items they practise. « Additions
et soustractions » is loaded on its own (« Load additions and subtractions »):
generated keypad cards, the addition and subtraction facts up to 20, the
complements to 10 and to 100, then mental calculation with 2-digit numbers
(± 1 digit, ± whole tens, ± 2 digits), half of them crossing a ten. « Tables de
multiplication » is loaded on its own too (« Load times tables »): tables 2 to 12 (× 0 to
× 12), a quest every day, the next table opening on its own at 80 %; nothing is unlocked
(the parent opens the first tables), and a family's existing tables deck only gets its
missing facts.

A card can show a drawn figure (the geometry set): the deck's data gives a short
figure spec (« tri kind=isosceles rot=20 ») and the module draws it as an SVG
image, with the usual marks computed from the drawn geometry (tick marks on equal
sides, right-angle squares, parallel arrows, dashed hidden edges). The lesson
screen shows it as an image, never as markup, and shrinks it with the text so a
card never scrolls.

A card is a pattern with fresh versions: each showing draws a version the learner has
not seen recently, so he practises the rule, not memorized sentences. A card's versions
are its authored variants (its own content is version #1) and, when it names a generator,
any number of generated ones (French sentences built from word lists with their real
agreement and conjugation tables, numbers for math, English word lists); the answer is
judged against the version shown, and mastery stays per card. Times tables never vary:
repetition is their point. In decks whose cards vary, a card answered right in the last
two days waits (unless it is due), a unit round tops up from the deck's other unlocked
units before it brings one back, and a round repeats a card only when there are not
enough (with another version). After answering, a small « Bizarre ? » link lets the
learner flag a card that reads wrong; parents read the reports (Practice › Reports). No
effect on scoring. ``tools/variant_sample.py`` prints sample versions of every card for
proofreading; ``tools/variety_check.py`` checks them.

Each item has an answer mode: a **keypad** (the learner produces the answer —
e.g. multiplication facts), **choices** (the learner picks — e.g. infinitive
or past participle), **ordering** (he puts four tiles in order — fractions,
decimals and percentages, from the smallest or from the largest) or
**matching** (he pairs each tile with its partner — a fraction and its decimal,
a verb and its infinitive, a geometry word and its definition). Tiles move by
dragging or by tapping a tile then its place; « Vérifier » checks the board once
it is full. Ordering and matching are all or nothing: a partly right card counts
as a miss, the right tiles turn green, and the learner corrects the others on the
spot (the correction is not scored, and the card does not come back in that
round); a card with nothing right comes back like any miss. The first card of
each type shows a « Comment jouer » tip, once per learner. Their first cards are
generated (fresh tiles every showing) in « Ordonner des fractions », « Fraction,
nombre décimal, pourcentage », « Les fractions équivalentes », « Infinitif ou
verbe conjugué » and the units of « La géométrie »; an upgrade adds them to every
family's loaded decks.

Two more board cards are drawn on the screen from the card's answer (an interactive
picture, not an image): the **number line** (« Place 3/8 sur la droite. »: a line from 0 to
1, or 0 to 2, cut in equal steps, both ends labelled; the learner taps the tick, taps again
to move it, then « Vérifier »; past 20 steps the small ticks are drawn finer, a tap snaps to
the nearest one and two arrow buttons move it by one) and **shading** (« Colorie 2/5 du
disque. »: a strip, a disc or a grid cut in equal parts; the learner taps parts to colour or
clear them; any parts count, only their number is judged; a card may ask for two strips,
« 2/4 du haut et 1/2 du bas », and is right only when both are). The server judges the tick or
the shaded parts and refuses a tick off the line or a part the shape does not have. A miss
is corrected on the spot like a tile card (« Montre-moi » shows the tick or colours the
parts); a two-strip card with one strip right counts as partly right and does not come back
in the round. « Quelle fraction est coloriée ? » is a choices card under a drawn strip, disc
or grid, its wrong choices the fraction upside down and the white parts. These cards are
generated in « Lire une fraction », « Les fractions équivalentes » and « Ordonner des
fractions », and in a new unit, « Les décimaux sur la droite » (0,3 on a line of tenths, 0,75
on quarters, 0,25 on a line of 100 small steps; decimal comma), locked for every learner
until a parent unlocks it. An upgrade adds them to every family's loaded deck and unlocks
nothing.

**Tap the words** cards show a sentence as word tiles under an instruction (« Touche tous
les mots du sujet », « … du groupe verbe », « … du complément de phrase », « Touche le verbe
conjugué », « Touche tous les noms / déterminants / adjectifs »). The learner taps each word
(a second tap turns it off), then « Vérifier ». Right is exactly the group or the class
asked: a word missing or one too many is a miss, corrected on the spot like a tile card
(the words right stay green, the extra ones turn red, « Montre-moi » lights the group), and
the card does not come back in the round. An elided word is its own tile (« l' » +
« école »); punctuation sticks to the word before it. The server sends the tiles and refuses
a tile the sentence does not have. The sentences are generated from their groups, so the
words to tap are known: a moved complément de phrase (start, middle, end, « quand il
pleut », « Si tu veux, »), a long subject (« Le petit chien de Léa »), coordinated subjects,
the conjugated verb of « Léa aime patiner » (never the infinitive), the groupe verbe with its
complements and without the complément de phrase, and 2 or 3 nouns, determiners or
adjectives. They join « Le verbe », « Le sujet », « Nom, déterminant ou adjectif », « Sujet,
groupe verbe, complément de phrase » and « Le complément de phrase », mixed with the
existing cards; an upgrade adds them to every family's loaded decks and unlocks nothing.

In « Syntaxe et ponctuation », the unit « Des phrases plus complexes » (after « Le
complément de phrase ») asks for the sujet, the groupe verbe, the complément de phrase or
the pronoun that replaces the subject in longer sentences: an expanded subject (adjective,
complément du nom, relative clause), a pronoun subject (on, quelqu'un, chacun…), a subject
placed after its verb, one or two compléments de phrase at the start, two clauses joined by
et, mais, quand or parce que. Its cards are drawn from small word lists with every form
written out and from a hand-written bank whose groups are marked, so the answer and the
wrong choices are the sentence's own groups. Like every concept unit it stays locked until
the lesson is given; an upgrade adds it to every family's loaded copy of the deck.

« Les suites de nombres » is loaded on its own, by a parent, in his family only (« Load
number sequences »; never added to every family): the square numbers up to 144, the
triangular numbers up to 78 and the prime numbers up to 50, in four units (the squares, the
triangular numbers, the primes, then « Tout mélangé »). Each unit's intro comes with a
drawing of dots (in squares, in triangles, in rectangles: a ``dots`` figure). Every card is
generated fresh. In the squares and triangular units: the next number (choices, then the
keypad, with a hint that points at the family) and the one member among look-alikes; he is
never asked to name a family not taught yet. From the primes on: name the sequence
(« Cette suite, c'est… », near-misses for « aucune »), the next term, the one member, the
nature of a number. 1 and 36
are square and triangular, 3 is prime and triangular: their cards take the combined option,
which also shows as a wrong choice on about 3 other cards in 10, so it is never a giveaway.

« Revoir ensemble »: a learner must not grind on what he has not been taught well
enough. On every card of a unit that is not a times table, a small header button
(« 🤝 Revoir ensemble ») asks « Tu veux revoir « … » avec un adulte avant de t'exercer ? »;
the app also offers it, once per round, right after a second card is lost (missed
even on its last retry). « Oui » sets the WHOLE unit aside (« À revoir ensemble »): it
leaves the learner's practice (no picker, quest or session draws it), the round ends as
finished (its quests move, the XP earned is kept, no penalty) and the learner is told
« C'est noté ! On le reverra ensemble. ». « Non » changes nothing. Never on the times
tables. A parent puts it back with « Réactiver » (Practice › À revoir ensemble, or the
learner's practice units), a tutor with « Remettre dans la pratique » on the learner's
progress page; the first unlock date is kept, and auto-unlock never reopens it by itself.
No notification is sent. The fraction-of-a-unit cards of « Les conversions » (1/2 km,
3/4 kg, 1/10 L…) have their own unit, « Une fraction d'une unité »; an upgrade moves them
there in every family and unlocks it for every learner who had « kg et g » or « L et mL »
unlocked.

Response time is measured silently (first touch and submit latency, tagged by
device and input type) and used only to assess automaticity against the
learner's own history on the same input type. It is never shown to the learner,
and the portal API never returns it.

Game mechanics
--------------
* XP and levels for effort and progress. XP is never earned for speed.
* Daily quests (by default 3 a day, together 3 to 5 distinct sessions, varied: a
  session that counts for several quests counts once); the learner chooses the order. A deck may get a quest every day until the learner has
  mastered it (« Une quête chaque jour jusqu'à la maîtrise »: the times tables);
  the other slots rotate among the unlocked decks, least recently quested first,
  never a deck twice a day. About one day in three, « surprise lessons » open a
  unit the app picks among those not practised for a while. Mastery stays a
  backend notion: the learner never sees it. A daily cap rewards spaced practice
  over cramming. Practice days are configured per learner.
* The size of the day is set per learner: how many quests, the range of
  sessions the day asks for, optional subject quests (« 3 séances de math »:
  any deck of the subject counts) and an optional practice-time quest
  (« Pratique 15 minutes aujourd'hui », on some days only, more often after light
  days, never three days in a row). Its « Start » opens a session in a unit
  picked at random at every click: the times tables about a third of the time,
  the other units weighted toward the least practised and longest unseen.
  Practice time counts each answer's
  gap since the previous one, capped at a minute, so an idle screen does not
  count; the learner sees the day's minutes on that quest card only, never
  inside a session. A bigger day makes the quests bigger, not more numerous,
  and it can arrive gradually: a ramp grows the sessions and the practice
  time week by week from the defaults to the learner's settings.
* Short sessions (sitting mode, per learner): the day can be split into a few
  short sessions (« Séance 1, 2, 3 »), each with its own few quests, the next one
  opening a while after the previous one is done (a minimum gap per learner). The
  learner never sees when: a later session says « Plus tard » only (no clock, no
  countdown). Each session asks for a number of rounds sized from the learner's
  median round time (a round = one run of a deck's cards, « ronde » in the learner's
  French); the times tables come back in every session, the other decks rotate and
  never twice a day while there are enough of them. A finished round only counts for
  the open session's quests; quitting a round never moves a session. A reward rule
  may pay per session done (once per session). With one session a day (the default)
  the day is the one list of quests described above, unchanged.
* Long-term goals (per learner, thresholds and amounts set by the family): a perfect
  week (every session of every practice day), a strong week (N sessions), a month
  milestone (N sessions) and a bonus when a unit becomes mastered (once per unit;
  the learner is only told « Bonus! »). They pay into their own reward type, the
  weekend bank « Temps de jeu — fin de semaine », created on demand. Counted, never
  streak-styled; nothing is ever said about a week that did not make it.
* Badges for accomplishments (XP reached, XP in a day, perfect sessions, unit
  proficiency levels…), never for speed or time of day.
* Daily, weekly and monthly goals built from completed quests (the day goal
  may be « all of today's quests »). No streaks.

Family-defined rewards
----------------------
Each family defines reward types per learner (gaming minutes, purchase
credit…) and what each goal pays. Rewards come from goals, not from XP. Earned
rewards go to a ledger, never expire, and are spent through parent-recorded
redemptions. Reward rates can change over time without rewriting history.
The learner always sees what he has in the bank.

Minimum lessons per day
-----------------------
On the learner's Practice tab, « Minimum lessons per day » lists decks with a floor of
lessons (rounds) the day asks for (task 181; e.g. the times tables, 5 a day). In short
sessions the minimum is spread over the day's sessions (5 over 3 → 2, 2, 1), on top of the
sessions' other quests (each still at least one round); in the one-list day the deck's quest
asks for at least the minimum. 0 or no row: the day as before. A deck with no unlocked unit
(locked or set aside) is ignored. Per learner; the learner sees no new text.

Learner preferences
-------------------
Handedness (right / left) per learner: the touch layout puts the keypad and the
choices on the side of the learner's dominant hand.

In the portal app
-----------------
With the homeschool portal on the Bemade portal kit (``homeschool_portal``
19.0.3.0.0, the kit's switch on), practice is part of the app: a « Practice »
nav entry and the day's quests on « Today » (each with « Start »). For the
learner the game stays full screen (its own page, no app chrome) with a ✕ back
to « Today »; the installed app is the kit's (this addon no longer serves a
manifest of its own). For a tutor, « Practice » is a read-only page per learner:
the units unlocked, the proficiency of each and when it was last practised —
never shown to the learner; its dates are in the reader's language (« 4 déc.
2026 », the kit's ``pk_format_date``). Every practice entry belongs to the homeschool
app of the kit (19.0.1.27.0 or later).

Tutors who manage a learner's practice open and close his units from that page
(task 147): on the learner's form, Practice tab, « Tutors who manage practice »
ticks some of his tutors (resource users only; empty by default). For them the
page lists every active deck of the family with all its units, « Close » on the
open ones and « Open » on the others; each asks first in the app's own
confirmation sheet (« Open “Table of 7” for Sam? », Yes / Cancel) and still
posts without a script. Closing keeps the progress; reopening picks up where it
was (the first unlock date is kept). Units set aside « to go over together »
keep their own button. The other tutors read the page as before.

Multi-learner
-------------
Every record belongs to a learner (``homeschool.student``) and to the
learner's family (company). Learners see only their own data in the portal;
timing and mastery data are visible to educators (managers, and resource users
attached to the learner) only.
""",
    "author": "Bemade Inc.",
    "website": "https://www.bemade.org",
    "license": "LGPL-3",
    "depends": ["homeschool", "homeschool_portal", "bemade_portal_kit_dashboard"],
    "data": [
        "security/ir.model.access.csv",
        "security/practice_rules.xml",
        "data/practice_data.xml",
        "views/practice_views.xml",
        "views/portal_templates.xml",
        "views/practice_app.xml",
    ],
    "assets": {
        # task 147: the confirmation of « Open » / « Close » on the tutor's progress page
        "bemade_portal_kit.assets_shell": [
            "homeschool_practice/static/src/js/unit_toggle.js",
        ],
    },
    "installable": True,
    "application": False,
}
