# -*- coding: utf-8 -*-
"""The practice API every front end uses (the portal lesson screen now, games later).

Only the learner himself (``student.user_id``) may call it. Every payload is built by hand
from an allowlist: no latency, threshold, timer, time limit or mastery verdict ever leaves
the server (UC-11 §5). The day's practice minutes travel only as the practice-time quest's
progress on the home screen's quest card (UC-28): never in a lesson payload. The item carries its answer so the screen shows right or wrong
without waiting for the network (UC-11 §6); the server still judges and records it."""
from werkzeug.exceptions import Forbidden, NotFound

from odoo import fields, http
from odoo.exceptions import UserError
from odoo.http import request

from ..generators import core as gen_core
from ..generators.core import BOARD_MODES
from ..models.session import InvalidAnswer

API = "/my/homeschool/practice/api"
FORBIDDEN_KEYS = {"first_touch_ms", "submit_ms", "latency", "threshold", "timer", "time_limit", "state", "box",
                  "due_on", "became_automatic", "outlier", "elapsed", "duration", "seconds", "clock", "countdown",
                  "practice_seconds", "practice_minutes", "correction_ms"}
# tile answers carry every label (task 137), shading answers every part shaded (task 142); else 64
# a « tap the words » answer every tile index tapped (task 143)
GIVEN_MAX = {"order": 600, "match": 600, "shade": 600, "words": 200}


def learner_labels(env):
    _ = env._
    return {
        "title": _("Practice"), "level": _("Level"), "xp": _("XP"), "quests": _("Today's quests"),
        "rest_day": _("Rest day! No quests today. You can still practice for fun."),
        "goals": _("Goals"), "day": _("Today"), "week": _("This week"), "month": _("This month"),
        "bank": _("In the bank"), "badges": _("Badges"), "start": _("Start"), "done": _("Done!"),
        "free": _("Free practice"), "check": _("Check"), "erase": _("Erase"), "hint": _("A hint"),
        "continue": _("Continue"), "great": _("Great!"), "almost": _("Almost!"), "answer_is": _("The answer is"),
        "session_done": _("Round finished!"), "answers": _("answers"), "correct": _("correct"),
        "quest_done": _("Quest complete!"), "goal_day": _("Daily goal reached!"),
        "goal_week": _("Weekly goal reached!"), "goal_month": _("Monthly goal reached!"),
        "level_up": _("New level!"), "new_badge": _("New badge!"), "unit_unlocked": _("New unit!"), "reward": _("Reward"),
        "home": _("Back"), "exit": _("Back to today"), "offline": _("Connection lost: your answer is saved, retrying…"),
        "nothing": _("Nothing to practice here yet."), "new_unit": _("Something new!"), "got_it": _("Got it!"),
        "well_done": _("Well done for practicing!"), "pick": _("Choose what to practice"), "all": _("All"),
        "figure": _("The figure"), "min": _("min"),
        # « Bizarre ? » (task 135): after answering only
        "odd": _("Odd?"), "thanks": _("Thanks!"),
        # sitting mode (task 134): « Séance n » cards; a locked one says « Plus tard », never when
        "sitting": _("Session"), "later": _("Later"), "sitting_done": _("Session complete!"),
        "next_later": _("The next session comes a little later."),
        "long_goals": _("This week and this month"),
        "week_sittings": _("{n} sessions out of {total} this week"),
        "week_goal": _("Strong week: {total} sessions"),
        "month_sittings": _("{n} sessions this month (goal: {total})"),
        "month_count": _("{n} sessions this month"),
        "long_perfect_week": _("Perfect week!"), "long_strong_week": _("Strong week!"),
        "long_month_sittings": _("Month challenge done!"), "long_mastery": _("Bonus!"),
        # ordering and matching cards (task 137): the tile board
        "verify": _("Verify"), "show_me": _("Show me"), "next": _("Next"), "how_to_play": _("How to play"),
        "fix_red": _("Fix the tiles in red, then verify again."),
        "turn_tablet": _("Turn your tablet to see it all"),
        "tip_order": _("Drag each tile into a box, or tap a tile and then a box. Put them in the order asked, "
                       "then tap Verify."),
        "tip_match": _("Drag each tile next to its partner, or tap a tile and then the box beside its partner. "
                       "To change a pair, put another tile on it. Then tap Verify."),
        # « Revoir ensemble » (task 144): set a unit aside to go over it with an adult
        "park": _("Go over it together"),
        "park_ask": _("Do you want to go over « {unit} » with an adult before you practise?"),
        "park_offer": _("This one is hard. Shall we go over it together before going on?"),
        "park_yes": _("Yes, let's go over it together"),
        "park_no": _("No, I'll keep going"),
        "parked": _("Got it! We'll go over it together."),
        # number line and shading cards (task 142): drawn boards
        "tip_line": _("Tap the tick where the number goes. To change it, tap another tick. Then tap Verify."),
        "tip_shade": _("Tap the parts to colour them; tap a part again to erase it. Then tap Verify."),
        "fix_line": _("Move the marker, then verify again."),
        "fix_shade": _("Fix the shapes in red, then verify again."),
        "tick_left": _("One tick to the left"), "tick_right": _("One tick to the right"),
        "number_line": _("Number line"), "shape": _("Shape to colour"),
        # « tap the words » cards (task 143): the sentence's word tiles
        "tip_words": _("Tap every word the card asks for: it lights up. Tap it again to turn it off. "
                       "Then tap Verify."),
        "fix_words": _("Fix the words, then verify again."),
        "sentence": _("Sentence"),
    }


class PracticeApi(http.Controller):

    def _student(self):
        uid = request.env.uid
        student = request.env["homeschool.student"].sudo().search([("user_id", "=", uid)], limit=1)
        if not student or request.env.user._is_internal():
            raise Forbidden()
        return student

    def _today(self, student):
        return request.env["homeschool.practice.quest"].sudo()._today(student)

    # ------------------------------------------------------------------
    # serializers (allowlists)
    # ------------------------------------------------------------------
    def _item_payload(self, session):
        item = session._current_item()
        if not item:
            return None
        access = request.env["homeschool.practice.unit.access"].sudo().search(
            [("student_id", "=", session.student_id.id), ("unit_id", "=", item.unit_id.id)], limit=1)
        first_time = bool(access) and not access.first_served
        if first_time:
            access.first_served = True
        version = session._shown_version()  # the card is a pattern: this showing's version (task 135)
        payload = {
            "item_id": item.id, "prompt": version["prompt"], "answer_mode": item.answer_mode,
            "answer": version["answer"],
            "choices": session._display_choices(version),
            "figure": item._figure_uri(version["figure"]) if version["figure"] != item.figure_spec
            else item._figure_data_uri(),
            "hint": version["hint"] or "", "unit": item.unit_id.name, "unit_id": item.unit_id.id,
            # « Revoir ensemble » (task 144): never on a daily deck (the times tables)
            "can_park": not item.unit_id.deck_id.quest_daily,
            "intro": (item.unit_id.intro or "") if first_time else "", "first_time": first_time,
            # the intro's drawing (task 138: dots in a square, a triangle…), an SVG data URI
            "intro_figure": item.unit_id._intro_figure_uri() if first_time else "",
            "index": session.position + 1, "total": len(session._queue()),
        }
        if item.answer_mode in BOARD_MODES:  # the board (tasks 137, 142, 143): the layout drawn for this showing
            if item.answer_mode == "order":
                payload["tiles"] = list(version.get("tiles") or [])
            elif item.answer_mode == "match":
                payload["left"], payload["right"] = list(version.get("left") or []), list(version.get("right") or [])
            elif item.answer_mode == "line":  # the screen draws it: intervals, the labelled ticks, the right tick
                line = gen_core.parse_line(version["answer"])
                payload["line"] = {"n": line["n"], "at": line["at"],
                                   "labels": [[t, lb] for t, lb in sorted(line["labels"].items())]}
            elif item.answer_mode == "words":  # the sentence's tiles, and the ones to tap
                words = gen_core.parse_words(version["answer"])
                payload["words"], payload["want"] = words["tiles"], words["want"]
            else:  # shade: the shapes, and how many parts of each
                payload["shapes"] = [{"kind": sh["kind"], "parts": sh["parts"], "rows": sh["rows"], "cols": sh["cols"],
                                      "want": sh["want"]} for sh in gen_core.parse_shade(version["answer"])]
            # « Comment jouer »: once per card type and learner
            payload["tip"] = session.student_id._practice_tip_once(item.answer_mode)
        return payload

    def _quest_payload(self, q):
        return {"id": q.id, "label": q.label, "kind": q.kind, "progress": q.progress, "target": q.target,
                "done": q.done, "unit": q.unit_id.name or "", "sitting": q.sitting_id.sequence or 0}

    def _sittings_payload(self, quests):
        """Sitting mode: the day's sittings, in order. ``status`` is done / open / locked;
        never when a locked one opens (no clock, no countdown: owner rule)."""
        Ledger = request.env["homeschool.reward.ledger"].sudo()
        out = []
        for sitting in quests.sitting_id.sorted("sequence"):
            earned = Ledger.search([("source", "=", "%s,%s" % (sitting._name, sitting.id))])
            out.append({
                "number": sitting.sequence, "status": sitting.state,
                "quests": sitting.quest_ids.sorted(lambda q: (q.sequence, q.id)).ids,
                "rewards": [{"amount": line.amount, "unit": line.reward_type_id.unit} for line in earned],
            })
        return out

    def _events_payload(self, events, student):
        Quest = request.env["homeschool.practice.quest"].sudo()
        Badge = request.env["homeschool.practice.badge"].sudo()
        out = {"xp": events.get("xp", 0)}
        if events.get("level_up"):
            out["level_up"] = {"from": events["level_up"]["from"], "to": events["level_up"]["to"]}
        # the practice-time quest is celebrated on the home screen, never inside a session (UC-28)
        out["quests_done"] = [q.label for q in Quest.browse(events.get("quests_done", [])) if q.kind != "minutes"]
        out["goals_reached"] = list(events.get("goals_reached", []))
        out["badges"] = [{"name": b.template_id.name, "icon": b.template_id.icon,
                          "unit": b.unit_id.name or ""} for b in Badge.browse(events.get("badges", []))]
        out["rewards"] = [dict(r) for r in events.get("rewards", [])]
        out["units_unlocked"] = request.env["homeschool.practice.unit"].sudo().browse(
            events.get("units_unlocked", [])).mapped("name")
        out["sittings_done"] = [int(n) for n in events.get("sittings_done", [])]
        out["long_goals"] = [str(k) for k in events.get("long_goals", [])]
        if events.get("offer_park"):  # task 144: the screen offers « Revoir ensemble » before the next card
            unit = request.env["homeschool.practice.unit"].sudo().browse(events["offer_park"])
            out["offer_park"] = {"unit_id": unit.id, "unit": unit.name}
        return out

    # ------------------------------------------------------------------
    # routes
    # ------------------------------------------------------------------
    @http.route(API + "/home", type="jsonrpc", auth="user")
    def home(self):
        student = self._student()
        today = self._today(student)
        quests = request.env["homeschool.practice.quest"].sudo()._draw(student, today)
        xp = student.practice_xp
        level = student.practice_level
        badges = request.env["homeschool.practice.badge"].sudo().search([("student_id", "=", student.id)])
        payload = {
            "labels": learner_labels(request.env),
            "name": student.name.split(" ")[0] if student.name else "",
            "handedness": student.practice_handedness,
            "rest_day": not student._practice_is_practice_day(today),
            "level": level, "xp": xp,
            "xp_level_start": student._practice_level_req(level),
            "xp_next_level": student._practice_level_req(level + 1),
            "quests": [self._quest_payload(q) for q in quests],
            "sittings": self._sittings_payload(quests),
            # seconds until the next locked sitting opens (task 141): the screen fetches again
            # then; never drawn (no clock, no countdown)
            "next_open_in": quests.sitting_id._next_open_in(),
            "long_goals": student._practice_long_goal_progress(today) if quests.sitting_id else False,
            "goals": student._practice_goal_progress(today),
            "balances": student._practice_balances(),
            "badges": [{"name": b.template_id.name, "icon": b.template_id.icon, "unit": b.unit_id.name or "",
                        "new": not b.seen} for b in badges[:12]],
            "badge_count": len(badges),
            "decks": [{"id": d.id, "name": d.name, "units": [{"id": u.id, "name": u.name} for u in self._units(student, d)]}
                      for d in self._decks(student)],
        }
        badges.filtered(lambda b: not b.seen).write({"seen": True})
        return payload

    def _decks(self, student):
        return request.env["homeschool.practice.unit.access"].sudo().search(
            [("student_id", "=", student.id), ("state", "=", "unlocked")]).deck_id.sorted(lambda d: (d.sequence, d.id))

    def _units(self, student, deck):
        return deck.unit_ids._unlocked_for(student).sorted(lambda u: (u.sequence, u.id))

    @http.route(API + "/session/start", type="jsonrpc", auth="user")
    def session_start(self, quest_id=None, deck_id=None, unit_ids=None, device=None, input_type="touch",
                      frontend="portal_lesson"):
        student = self._student()
        Session = request.env["homeschool.practice.session"].sudo()
        quest = request.env["homeschool.practice.quest"].sudo().browse(int(quest_id)) if quest_id else None
        if quest and (not quest.exists() or quest.student_id != student):
            raise NotFound()
        if quest and quest.sitting_id and quest.sitting_id.state == "locked":
            raise NotFound()  # sitting mode: a later sitting's quest waits (« Plus tard »)
        decks = self._decks(student)
        if input_type not in ("touch", "mouse", "keyboard"):
            input_type = "touch"
        if quest and quest.kind == "minutes":
            # the practice-time quest: a new random unit at every click (the learner does not choose)
            deck, unit, kind = quest._minutes_unit()
            if not kind or deck not in decks:
                raise NotFound()
            session = Session._start(student, deck, kind=kind, unit=unit or None, quest=quest,
                                     device=(device or "")[:120], input_type=input_type,
                                     frontend=(frontend or "portal_lesson")[:60])
            return {"session_id": session.id, "item": self._item_payload(session)}
        surprise = quest._surprise_unit() if quest and quest.kind == "surprise" else None
        if surprise is not None and not surprise:
            raise NotFound()
        if quest and quest.kind == "subject_sessions":
            deck = quest._subject_deck()
        elif quest:
            deck = surprise.deck_id if surprise else quest.deck_id
        else:
            deck = \
            request.env["homeschool.practice.deck"].sudo().browse(int(deck_id or 0))
        if deck not in decks:
            raise NotFound()
        units = None
        needs = [n for n in student._practice_needs(self._today(student)) if n[0].deck_id == deck]
        if not quest and unit_ids:
            units = request.env["homeschool.practice.unit"].sudo().browse([int(u) for u in unit_ids]).exists()
            if len(units) != len(set(unit_ids)) or units - self._units(student, deck):
                raise NotFound()
            kind, unit = "free", None
        elif surprise:
            kind, unit = "unit", surprise  # the server picks the unit: the learner does not choose
        elif quest and quest.kind == "review_session":
            kind, unit = "review", None
        elif quest:
            kind, unit = "unit", quest.unit_id or (needs[0][0] if needs else None)
        else:
            seen = request.env["homeschool.practice.mastery"].sudo().search_count(
                [("student_id", "=", student.id), ("deck_id", "=", deck.id), ("last_seen", "!=", False)])
            kind, unit = ("unit", needs[0][0]) if needs and needs[0][1] else ("review", None)
            if kind == "review" and not seen and needs:
                kind, unit = "unit", needs[0][0]
        if kind == "unit" and not unit:
            kind = "review"
        session = Session._start(student, deck, kind=kind, unit=unit, units=units, quest=quest, device=(device or "")[:120],
                                 input_type=input_type, frontend=(frontend or "portal_lesson")[:60])
        return {"session_id": session.id, "item": self._item_payload(session)}

    def _session(self, student, session_id):
        session = request.env["homeschool.practice.session"].sudo().browse(int(session_id or 0))
        if not session.exists() or session.student_id != student:
            raise NotFound()
        return session

    @http.route(API + "/session/answer", type="jsonrpc", auth="user")
    def session_answer(self, session_id, item_id, given, hint_used=False, first_touch_ms=0, submit_ms=0,
                       client_ts=None, client_uuid=None):
        student = self._student()
        session = self._session(student, session_id)
        item = request.env["homeschool.practice.item"].sudo().browse(int(item_id))
        ts = None
        if client_ts:
            try:
                ts = fields.Datetime.to_datetime(str(client_ts).replace("T", " ").replace("Z", "")[:19])
            except ValueError:
                ts = None
        try:
            attempt, events = session._answer(item, str(given or "")[:GIVEN_MAX.get(item.answer_mode, 64)],
                                              hint_used=bool(hint_used),
                                              first_touch_ms=first_touch_ms, submit_ms=submit_ms,
                                              client_ts=ts, client_uuid=(client_uuid or None) and str(client_uuid)[:64])
        except InvalidAnswer:  # a tick off the line, a part the shape lacks, a tile not in the sentence: nothing recorded
            return {"error": "invalid", "item": self._item_payload(session), "done": session.state != "open"}
        except UserError:
            return {"error": "stale", "item": self._item_payload(session), "done": session.state != "open"}
        out = {"correct": attempt.correct}
        if not attempt.correct:
            hint = attempt.session_id.sudo()._shown_hint(attempt) or item.hint or ""
            out.update(expected=attempt.shown_answer or item.answer, hint=hint)
            if item.answer_mode in BOARD_MODES:
                out["parts_right"] = [int(i) for i in (attempt.parts_right or "").split(",") if i]
        out.update(self._events_payload(events, student))
        nxt = self._item_payload(session)
        if nxt:
            out["next"] = nxt
        else:
            fin = session._finish()
            out["done"] = True
            out["summary"] = self._summary(session, fin, student)
        return out

    def _summary(self, session, events, student):
        out = {"answers": session.item_count, "correct": session.correct_count}
        ev = self._events_payload(events, student)
        ev["xp_session"] = sum(request.env["homeschool.practice.xp"].sudo().search([
            ("student_id", "=", student.id),
            "|", ("source", "=", "homeschool.practice.session,%s" % session.id),
            ("source", "in", ["homeschool.practice.attempt,%s" % a for a in session.attempt_ids.ids])]).mapped("amount"))
        out.update(ev)
        return out

    @http.route(API + "/session/finish", type="jsonrpc", auth="user")
    def session_finish(self, session_id):
        student = self._student()
        session = self._session(student, session_id)
        events = session._finish()
        return {"summary": self._summary(session, events, student)}

    @http.route(API + "/session/report", type="jsonrpc", auth="user")
    def session_report(self, session_id, item_id):
        """« Bizarre ? » (task 135): the learner flags the card he has just answered. Only
        an answered card can be reported (it is not a way to skip one): the report keeps the
        exact text shown. Once per answer; no effect on anything else."""
        student = self._student()
        session = self._session(student, session_id)
        attempt = request.env["homeschool.practice.attempt"].sudo().search(
            [("session_id", "=", session.id), ("item_id", "=", int(item_id or 0))], order="id desc", limit=1)
        if not attempt:
            raise NotFound()
        Report = request.env["homeschool.practice.report"].sudo()
        if not Report.search_count([("attempt_id", "=", attempt.id)]):
            Report.create({
                "student_id": student.id, "company_id": student.company_id.id, "item_id": attempt.item_id.id,
                "attempt_id": attempt.id, "variant_id": attempt.variant_id.id,
                "prompt": attempt.shown_prompt or attempt.item_id.prompt,
                "answer": attempt.shown_answer or attempt.item_id.answer,
                "options": attempt.shown_options, "given": attempt.given,
            })
        return {"reported": True}

    @http.route(API + "/session/correct", type="jsonrpc", auth="user")
    def session_correct(self, session_id, item_id, given, correction_ms=0, shown=False):
        """Ordering / matching (task 137): the learner corrected the card he has just missed and
        checks it again. Not an answer: nothing is scored, the attempt is only flagged
        ``corrected`` once it is all right (timing kept silently, never returned)."""
        student = self._student()
        session = self._session(student, session_id)
        attempt = request.env["homeschool.practice.attempt"].sudo().search(
            [("session_id", "=", session.id), ("item_id", "=", int(item_id or 0))], order="id desc", limit=1)
        if not attempt:
            raise NotFound()
        try:
            right, parts = session._correct(attempt, str(given or "")[:600], correction_ms=correction_ms,
                                            shown=bool(shown))
        except UserError:
            return {"error": "not_correctable"}
        return {"correct": right, "parts_right": parts}

    @http.route(API + "/session/park", type="jsonrpc", auth="user")
    def session_park(self, session_id, unit_id=None, how="button"):
        """« Oui, on le revoit ensemble » (task 144): the learner sets a unit of HIS round aside
        (``unit_id``, default: the card being served); the round ends as finished. Refused on
        a daily deck (the times tables) and for a unit outside the round. Idempotent."""
        student = self._student()
        session = self._session(student, session_id)
        Unit = request.env["homeschool.practice.unit"].sudo()
        unit = Unit.browse(int(unit_id)).exists() if unit_id else session._current_item().unit_id
        if not unit:
            raise NotFound()
        events = session._park(unit, how="offer" if how == "offer" else "button")
        return {"parked": True, "summary": self._summary(session, events, student)}

    @http.route(API + "/session/quit", type="jsonrpc", auth="user")
    def session_quit(self, session_id):
        """The lesson's ✕: the session is abandoned, not finished (no finished-session credit)."""
        student = self._student()
        session = self._session(student, session_id)
        session._quit()
        return {"quit": True}
