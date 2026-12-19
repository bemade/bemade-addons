# -*- coding: utf-8 -*-
"""The practice engine: a session is a planned queue of items, a number of items and never a
duration. Every front end goes through ``_start`` / ``_serve`` / ``_answer`` / ``_finish`` (or
``_quit`` when the learner leaves before the end)."""
import json
import random
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..generators import core as gen_core

MAX_RETRIES = 2
SECURE_BOX = 3
COOLDOWN_DAYS = 2  # an item answered right this recently waits, unless due (task 135)  [C]
CAP_FACTOR = 2  # x session_size: past it, no new card and a miss comes back right away (task 140)
CEILING_FACTOR = 3  # x session_size: the session ends there (task 140)


class InvalidAnswer(UserError):
    """An answer the card's board cannot produce (a tick off the number line, a part the
    shape does not have): refused before anything is recorded (task 142)."""


class PracticeSession(models.Model):
    _name = "homeschool.practice.session"
    _description = "Practice session"
    _inherit = ["homeschool.company.mixin"]
    _order = "started_at desc, id desc"

    student_id = fields.Many2one("homeschool.student", required=True, ondelete="cascade", index=True, check_company=True)
    deck_id = fields.Many2one("homeschool.practice.deck", required=True, ondelete="cascade", index=True)
    quest_id = fields.Many2one("homeschool.practice.quest", ondelete="set null")
    kind = fields.Selection([("unit", "Unit"), ("review", "Review"), ("free", "Free practice")], required=True, default="review")
    unit_id = fields.Many2one("homeschool.practice.unit", ondelete="set null")
    unit_ids = fields.Many2many("homeschool.practice.unit", "homeschool_practice_session_unit_rel", "session_id", "unit_id",
                                string="Chosen units", help="Free practice: the units the learner picked.")
    started_at = fields.Datetime(default=fields.Datetime.now, required=True)
    ended_at = fields.Datetime()
    state = fields.Selection([("open", "Open"), ("done", "Done"), ("abandoned", "Abandoned")], default="open", required=True)
    device = fields.Char()
    input_type = fields.Selection([("touch", "Touch"), ("mouse", "Mouse"), ("keyboard", "Keyboard")], default="touch", required=True)
    frontend = fields.Char(default="portal_lesson")
    attempt_ids = fields.One2many("homeschool.practice.attempt", "session_id", string="Attempts")
    queue = fields.Text(default="[]", help="Planned item ids (engine state).")
    position = fields.Integer(help="Index of the item being served.")
    retries = fields.Text(default="{}")
    shown = fields.Text(default="{}", help="The version drawn for each position of the queue (engine state).")
    dropped = fields.Text(default="[]", help="Items missed even on their last retry, out of the round (engine state).")
    park_offer_unit_id = fields.Many2one(
        "homeschool.practice.unit", "« Go over together » offered for", ondelete="set null",
        help="The app offered to set this unit aside once 2 cards of the round were lost (task 144): "
             "at most once per round.")
    item_count = fields.Integer(compute="_compute_counts", store=True)
    correct_count = fields.Integer(compute="_compute_counts", store=True)
    miss_count = fields.Integer(compute="_compute_counts", store=True)
    perfect = fields.Boolean(compute="_compute_counts", store=True)

    @api.depends("attempt_ids.correct", "state")
    def _compute_counts(self):
        for s in self:
            s.item_count = len(s.attempt_ids)
            s.correct_count = len(s.attempt_ids.filtered("correct"))
            s.miss_count = s.item_count - s.correct_count
            s.perfect = s.state == "done" and s.item_count > 0 and s.miss_count == 0

    @api.constrains("kind", "unit_id", "unit_ids")
    def _check_unit(self):
        for s in self:
            if s.kind == "unit" and not s.unit_id:
                raise ValidationError(self.env._("A unit session needs a unit."))
            if s.kind == "free" and not s.unit_ids:
                raise ValidationError(self.env._("A free practice session needs at least one unit."))

    # ------------------------------------------------------------------
    # start and plan
    # ------------------------------------------------------------------
    @api.model
    def _start(self, student, deck, kind="review", unit=None, units=None, quest=None, device=None, input_type="touch",
               frontend="portal_lesson"):
        self.sudo().search([("student_id", "=", student.id), ("state", "=", "open")]).write(
            {"state": "abandoned", "ended_at": fields.Datetime.now()})
        session = self.sudo().create({
            "student_id": student.id, "deck_id": deck.id, "kind": kind, "unit_id": unit and unit.id,
            "unit_ids": [fields.Command.set(units.ids if units else [])],
            "quest_id": quest and quest.id, "device": device, "input_type": input_type or "touch", "frontend": frontend,
        })
        session.queue = json.dumps([i.id for i in session._plan()])
        return session

    def _rows(self, units):
        return self.env["homeschool.practice.mastery"].sudo().search(
            [("student_id", "=", self.student_id.id), ("unit_id", "in", units.ids)])

    def _plan(self):
        """The round's queue of items. Decks whose cards vary (task 135) use the varied
        planner; the others (the times tables, any deck of one-version cards) keep the
        classic one unchanged."""
        self.ensure_one()
        if self.deck_id._varied():
            return self._plan_varied()
        return self._plan_classic()

    def _plan_classic(self):
        """Due items first (most overdue), then newly introduced (at most ``max_new``), then
        about 1 in 5 review items from the deck's other unlocked units. Locked units never.
        Free practice draws from the chosen units only, with no review from the others."""
        self.ensure_one()
        deck, size = self.deck_id, self.deck_id.session_size
        today = self.student_id._practice_today()
        unlocked = deck.unit_ids._unlocked_for(self.student_id)
        Item = self.env["homeschool.practice.item"]

        def seen_order(rows):
            return rows.sorted(lambda r: (r.due_on or today, r.last_seen or fields.Datetime.now(), r.id))

        if self.kind == "review":
            rows = self._rows(unlocked).filtered("last_seen")
            due = seen_order(rows.filtered(lambda r: r.due_on <= today))
            rest = (rows - due).sorted(lambda r: (r.last_seen, r.id))
            return self._cycle(list((due + rest)[:size].item_id), size)

        if self.kind == "free":
            rows = self._rows(self.unit_ids & unlocked)
            seen = rows.filtered("last_seen")
            due = seen_order(seen.filtered(lambda r: r.due_on <= today))
            new = rows.filtered(lambda r: not r.last_seen).sorted(lambda r: (r.item_id.step, r.id))[:deck.max_new_per_session]
            core = (due + new)[:size]
            core += seen_order(seen - core)[:size - len(core)]
            return self._cycle(list(core.item_id), size)

        if self.unit_id not in unlocked:
            return []
        rows = self._rows(self.unit_id)
        others = self._rows(unlocked - self.unit_id).filtered("last_seen")
        n_review = size // 5 if others else 0
        core_size = size - n_review
        seen = rows.filtered("last_seen")
        due = seen_order(seen.filtered(lambda r: r.due_on <= today))
        new = rows.filtered(lambda r: not r.last_seen).sorted(lambda r: (r.item_id.step, r.id))[:deck.max_new_per_session]
        core = (due + new)[:core_size]
        if len(core) < core_size:
            core += seen_order(seen - core)[:core_size - len(core)]
        o_due = seen_order(others.filtered(lambda r: r.due_on <= today))
        items = self._cycle(list(core.item_id), core_size)
        n_review = size - len(items) if items else size
        review = (o_due + (others - o_due).sorted(lambda r: (r.last_seen, r.id)))[:n_review]
        for k, r in enumerate(review.item_id):
            items.insert(min(4 + k * 5, len(items)), r)
        return items

    def _split(self, rows, today, max_new):
        """Mastery rows → ``(due, new, fresh, cooled)``: due (most overdue first), newly
        introduced (step order, at most ``max_new``), seen and not due (least recently seen
        first), and *cooled*: answered right at their last showing less than
        ``COOLDOWN_DAYS`` ago and not due — they wait unless nothing else is left."""
        cutoff = fields.Datetime.now() - timedelta(days=COOLDOWN_DAYS)
        seen = rows.filtered("last_seen")
        due = seen.filtered(lambda r: not r.due_on or r.due_on <= today).sorted(
            lambda r: (r.due_on or today, r.last_seen, r.id))
        new = (rows - seen).sorted(lambda r: (r.item_id.step, r.id))[:max(max_new, 0)]
        rest = seen - due
        cooled = rest.filtered(lambda r: r.last_correct and r.last_seen >= cutoff)
        fresh = (rest - cooled).sorted(lambda r: (r.last_seen, r.id))
        return due, new, fresh, cooled.sorted(lambda r: (r.last_seen, r.id))

    def _plan_varied(self):
        """The planner of decks whose cards vary (task 135). Due items first, then new ones
        (at most ``max_new``), then the seen ones not answered right in the last
        ``COOLDOWN_DAYS`` days, least recently seen first; a unit round tops up from the
        deck's other unlocked units before it ever brings back a cooled item, and repeats an
        item inside the round only when the unlocked pool is smaller than the round (a
        repeat draws another version). The order is shuffled; a unit round keeps about 1 in
        5 review items from the other units, interleaved. Free practice stays inside the
        chosen units."""
        self.ensure_one()
        deck, size = self.deck_id, self.deck_id.session_size
        today = self.student_id._practice_today()
        unlocked = deck.unit_ids._unlocked_for(self.student_id)
        rng = random.Random("homeschool_practice/plan/%s" % self.id)
        max_new = deck.max_new_per_session

        def shuffled(rows):
            items = list(rows.item_id)
            rng.shuffle(items)
            return items

        if self.kind in ("review", "free"):
            units = unlocked if self.kind == "review" else self.unit_ids & unlocked
            due, new, fresh, cooled = self._split(self._rows(units), today, max_new)
            if self.kind == "review":
                new = new.browse()
            picked = (due + new + fresh)[:size]
            picked += cooled[:size - len(picked)]
            return self._cycle(shuffled(picked), size)

        if self.unit_id not in unlocked:
            return []
        due, new, fresh, cooled = self._split(self._rows(self.unit_id), today, max_new)
        o_due, o_new, o_fresh, o_cooled = self._split(self._rows(unlocked - self.unit_id), today, max_new)
        reviewable = o_due + o_fresh
        n_review = size // 5 if reviewable else 0
        core = (due + new + fresh)[:size - n_review]
        review = reviewable[:n_review]
        missing = size - len(core) - len(review)
        if missing > 0:  # top up from the other units before any cooled item
            budget = max(max_new - len(new), 0)
            extra = (reviewable - review) + o_new[:budget]
            core += extra[:missing]
            missing = size - len(core) - len(review)
        if missing > 0:
            core += (cooled + o_cooled)[:missing]
        items = shuffled(core)
        for k, item in enumerate(shuffled(review)):
            items.insert(min(4 + k * 5, len(items)), item)
        return self._cycle(items, size)

    @staticmethod
    def _cycle(items, size):
        """Fewer eligible items than the session size: they come back again in the session
        (retrieval practice), never twice in a row. Returns a list of item records."""
        out = list(items)
        if len(items) > 1:
            k = 0
            while len(out) < size:
                nxt = items[k % len(items)]
                if nxt != out[-1]:
                    out.append(nxt)
                k += 1
        return out

    # ------------------------------------------------------------------
    # serve and answer
    # ------------------------------------------------------------------
    def _queue(self):
        return json.loads(self.queue or "[]")

    def _current_item(self):
        self.ensure_one()
        q = self._queue()
        if self.state != "open" or self.position >= len(q):
            return self.env["homeschool.practice.item"]
        return self.env["homeschool.practice.item"].browse(q[self.position])

    def _shown_version(self):
        """The version of the current item shown to the learner (drawn once per position,
        kept in ``shown``): the payload and the answer check use the same one."""
        self.ensure_one()
        item = self._current_item()
        if not item:
            return None
        shown = json.loads(self.shown or "{}")
        pos = str(self.position)
        version = shown.get(pos)
        if not version or version.get("item_id") != item.id:
            rng = random.Random("homeschool_practice/version/%s/%s/%s" % (self.id, self.position, item.id))
            version = dict(item._draw_version(self.student_id, rng), item_id=item.id)
            version["options"] = [list(o) for o in version["options"]]
            version.update(self._tile_layout(item.answer_mode, version["answer"], rng))
            shown[pos] = version
            self.sudo().shown = json.dumps(shown)
        return version

    @staticmethod
    def _tile_layout(mode, answer, rng):
        """Ordering / matching cards (task 137): what the board shows, drawn once per position
        with the position's seeded ``rng`` and kept in ``shown``. Ordering: ``tiles``, the
        labels never in their right order. Matching: ``left`` (fixed, the answer's order) and
        ``right``, the partners shuffled. Other modes: nothing."""
        if mode == "order":
            want = gen_core.parse_order(answer)
            tiles = list(want)
            for _try in range(10):
                rng.shuffle(tiles)
                if tiles != want:
                    break
            return {"tiles": tiles}
        if mode == "match":
            pairs = gen_core.parse_pairs(answer)
            right = [r for _l, r in pairs]
            rng.shuffle(right)
            return {"left": [left for left, _r in pairs], "right": right}
        return {}

    def _shown_hint(self, attempt):
        """The hint of the version this attempt answered (kept in ``shown``)."""
        self.ensure_one()
        for version in json.loads(self.shown or "{}").values():
            if version.get("item_id") == attempt.item_id.id and version.get("key") == attempt.version_key:
                return version.get("hint") or ""
        return ""

    def _display_choices(self, version, rng=None):
        """The labels of a shown version in screen order (UC-24): shuffled, unless every card
        of the unit offers the same options (then the written order)."""
        item = self.env["homeschool.practice.item"].browse(version["item_id"])
        labels = [o[0] for o in version["options"]]
        if labels and not item._fixed_choice_order():
            (rng or random).shuffle(labels)
        return labels

    def _secure_filler(self, exclude):
        rows = self._rows(self.deck_id.unit_ids._unlocked_for(self.student_id)).filtered(
            lambda r: r.correct_count and r.item_id.id not in exclude)
        return rows.sorted(lambda r: (-r.box, r.last_seen or fields.Datetime.now(), r.id)).item_id

    def _answer(self, item, given, hint_used=False, first_touch_ms=0, submit_ms=0, client_ts=None, client_uuid=None):
        """Record one answer and move the queue. Returns ``(attempt, events)``; ``events`` is
        what the front end celebrates (XP, level, quests, goals, badges, rewards)."""
        self.ensure_one()
        Attempt = self.env["homeschool.practice.attempt"].sudo()
        if client_uuid:
            done = Attempt.search([("session_id", "=", self.id), ("client_uuid", "=", client_uuid)], limit=1)
            if done:
                return done, {"replayed": True}
        if self.state != "open":
            raise UserError(self.env._("This session is over."))
        if item != self._current_item():
            raise UserError(self.env._("This is not the item being served."))
        version = self._shown_version()
        if not gen_core.valid_given(item.answer_mode, version.get("answer"), given):
            # a tick off the line, a part the shape does not have (task 142), a tile the sentence
            # does not have (task 143): refused, not recorded
            raise InvalidAnswer(self.env._("This answer does not fit the card."))
        attempt = Attempt.create({
            "session_id": self.id, "item_id": item.id, "given": given, "hint_used": bool(hint_used),
            "variant_id": version.get("variant_id") or False, "version_key": version.get("key") or False,
            "shown_prompt": version.get("prompt"), "shown_answer": version.get("answer"),
            # choices: the options (right one starred); ordering / matching (task 137): the tiles
            # as the board laid them out (the partners' column for a matching card)
            "shown_options": "|".join(("*" if ok else "") + lb for lb, ok in version.get("options") or [])
            or "|".join(version.get("tiles") or version.get("right") or []) or False,
            "first_touch_ms": max(int(first_touch_ms or 0), 0), "submit_ms": max(int(submit_ms or 0), 0),
            "client_ts": client_ts or fields.Datetime.now(), "client_uuid": client_uuid,
        })
        events = {"correct": attempt.correct}
        mastery = self.env["homeschool.practice.mastery"].sudo().search(
            [("student_id", "=", self.student_id.id), ("item_id", "=", item.id)], limit=1)
        if not mastery:
            mastery = mastery.create({"student_id": self.student_id.id, "item_id": item.id})
        events["became_automatic"] = mastery._apply(attempt)
        item.unit_id._progress(self.student_id)
        dropped = self._move_queue(item, attempt)
        if dropped:
            self._offer_park(item, events)
        self._after_answer(attempt, events)
        return attempt, events

    def _offer_park(self, item, events):
        """« Revoir ensemble » offered (task 144): once 2 DIFFERENT cards of the round have
        been lost (dropped out of retries), the reply offers to set the unit of the card just
        dropped aside. At most once per round; never on a daily deck (the times tables) nor
        for a unit that is not unlocked."""
        if self.park_offer_unit_id or len(json.loads(self.dropped or "[]")) < 2:
            return
        unit = item.unit_id
        if unit.deck_id.quest_daily or not unit._unlocked_for(self.student_id):
            return
        self.park_offer_unit_id = unit
        events["offer_park"] = unit.id

    def _park_units(self):
        """The units the learner may set aside from this round: those of its cards."""
        Item = self.env["homeschool.practice.item"].sudo().with_context(active_test=False)
        return (Item.browse(self._queue()).exists() | self.sudo().attempt_ids.item_id).unit_id

    def _park(self, unit, how="button"):
        """« Oui, on le revoit ensemble » (task 144): the unit leaves the learner's practice
        (``parked``) and the round ends as FINISHED (``_finish``: the quests move, the XP
        earned is kept and the session XP paid; nothing is taken back). From an open round,
        a unit of its cards; from a round already over, only the unit the app offered on its
        last card. Never a daily deck (the times tables). Idempotent. Returns the finish's
        events."""
        self.ensure_one()
        Access = self.env["homeschool.practice.unit.access"].sudo()
        row = Access.search([("student_id", "=", self.student_id.id), ("unit_id", "=", unit.id)], limit=1)
        if unit.deck_id.quest_daily:
            raise UserError(self.env._("The times tables are never set aside."))
        if row.state == "parked" and row.parked_session_id == self:
            return self._finish()
        if self.state == "open":
            allowed = unit in self._park_units()
        else:
            allowed = self.state == "done" and unit == self.park_offer_unit_id
        if not allowed or not row:
            raise UserError(self.env._("This unit is not in this round."))
        if how != "offer" or unit != self.park_offer_unit_id:
            how = "button"
        row._park(how, self)
        return self._finish()

    def _cap(self):
        """Cards answered after which no new card enters the session (task 140)."""
        self.ensure_one()
        return CAP_FACTOR * max(self.deck_id.session_size, 1)

    def _ceiling(self):
        """Cards answered after which the session ends, whatever is still queued (task 140)."""
        self.ensure_one()
        return CEILING_FACTOR * max(self.deck_id.session_size, 1)

    @staticmethod
    def _spent(retries):
        """Items whose retry budget is used up: never brought in as a filler (task 140)."""
        return {int(k) for k, v in retries.items() if v >= MAX_RETRIES}

    def _move_queue(self, item, attempt):
        """Move to the next card. A miss comes back (at most ``MAX_RETRIES`` times per item):
        two cards later before the cap, spaced by already-secure fillers near the end while
        the queue is shorter than the cap; right away once the cap is reached, never with a
        filler. Missed once more with its budget used up, the item leaves the session (its
        later cards are dropped; it is never a filler). At the ceiling the rest of the queue
        is dropped: the session is over and finishes through the usual path (no current
        item, then ``_finish``). Returns True when the item has just left the round, lost
        (kept in ``dropped``, task 144)."""
        q = self._queue()
        retries = json.loads(self.retries or "{}")
        lost = False
        pos = self.position + 1
        cap, ceiling = self._cap(), self._ceiling()
        if not attempt.correct and item.answer_mode in gen_core.BOARD_MODES and attempt.parts_right:
            # a partly right ordering / matching card (task 137): the learner corrects it on the
            # spot; it is not re-presented in this session (and is never a filler)
            retries[str(item.id)] = MAX_RETRIES
            q = q[:pos] + [i for i in q[pos:] if i != item.id]
            if pos >= len(q) and len(q) < cap:
                q += self._secure_filler(self._spent(retries))[:1].ids
            lost = True
        elif not attempt.correct:
            count = retries.get(str(item.id), 0)
            if count < MAX_RETRIES:
                retries[str(item.id)] = count + 1
                if pos >= cap:
                    q.insert(pos, item.id)
                else:
                    remaining = q[pos:]
                    if len(remaining) < 2 and len(q) < cap:
                        exclude = set(remaining) | {item.id} | self._spent(retries)
                        filler = self._secure_filler(exclude)[:2 - len(remaining)]
                        remaining += filler.ids
                    remaining.insert(2, item.id) if len(remaining) >= 2 else remaining.append(item.id)
                    q = q[:pos] + remaining
            else:
                # out of budget: the item is dropped for the rest of the session
                q = q[:pos] + [i for i in q[pos:] if i != item.id]
                if pos >= len(q) and len(q) < cap:
                    filler = self._secure_filler(self._spent(retries))[:1]
                    q += filler.ids
                lost = True
        del q[ceiling:]
        vals = {"queue": json.dumps(q), "position": pos, "retries": json.dumps(retries)}
        dropped = json.loads(self.dropped or "[]")
        if lost and item.id not in dropped:
            vals["dropped"] = json.dumps(dropped + [item.id])
        self.write(vals)
        return lost and item.id not in dropped

    def _correct(self, attempt, given, correction_ms=0, shown=False):
        """Ordering / matching (task 137): after a miss the learner corrects the card on the
        spot and checks it again. The correction is not a new attempt: nothing is scored
        (mastery, XP, quests unchanged); once it is all right the attempt is flagged
        ``corrected`` with the correction's silent timing (backend only), and ``shown`` when
        he had the answer shown (« Montre-moi »). Returns the parts right of ``given``."""
        self.ensure_one()
        attempt = attempt.sudo()
        item = attempt.item_id
        if attempt.session_id != self or attempt.correct or item.answer_mode not in gen_core.BOARD_MODES:
            raise UserError(self.env._("Only a missed ordering or matching card can be corrected."))
        answer = attempt.shown_answer or item.answer
        right = item._check_shown(answer, given)
        if right and not attempt.corrected:
            attempt.write({"corrected": True, "correction_ms": max(int(correction_ms or 0), 0),
                           "correction_shown": bool(shown)})
        return right, item._parts_right(answer, given)

    def _after_answer(self, attempt, events):
        """Gamification hook (XP, quests, goals, badges, rewards): extended below in the module."""
        return events

    def _finish(self):
        """Close the session (idempotent). Returns the events of the finish."""
        self.ensure_one()
        events = {}
        if self.state == "open":
            self.write({"state": "done", "ended_at": fields.Datetime.now()})
            self._after_finish(events)
        return events

    def _after_finish(self, events):
        return events

    def _quit(self):
        """The learner leaves before the end (✕): the session is ``abandoned``, not finished
        (idempotent). No ``_after_finish``: no session quest, session XP, badge or unlock; the
        answers already given keep their per-answer credit (``_after_answer``)."""
        self.ensure_one()
        if self.state == "open":
            self.write({"state": "abandoned", "ended_at": fields.Datetime.now()})
        return {}

    def _summary(self):
        self.ensure_one()
        return {"answers": self.item_count, "correct": self.correct_count}


class PracticeAttempt(models.Model):
    """One answer. ``correct`` is decided by the server; the timings are measured on the device
    from the moment the item is displayed and are never shown to the learner."""
    _name = "homeschool.practice.attempt"
    _description = "Practice attempt"
    _order = "client_ts desc, id desc"

    session_id = fields.Many2one("homeschool.practice.session", required=True, ondelete="cascade", index=True)
    student_id = fields.Many2one(related="session_id.student_id", store=True, index=True)
    company_id = fields.Many2one(related="session_id.company_id", store=True, index=True)
    deck_id = fields.Many2one(related="session_id.deck_id", store=True, index=True)
    input_type = fields.Selection(related="session_id.input_type", store=True)
    item_id = fields.Many2one("homeschool.practice.item", required=True, ondelete="cascade", index=True)
    variant_id = fields.Many2one("homeschool.practice.item.variant", ondelete="set null", string="Version")
    version_key = fields.Char(index=True, help="Which version was shown (avoided for a while next time).")
    shown_prompt = fields.Char("Shown card")
    shown_answer = fields.Char("Shown answer", help="The right answer of the version shown: the answer is judged against it.")
    shown_options = fields.Char("Shown choices")
    given = fields.Char()
    correct = fields.Boolean(compute="_compute_correct", store=True)
    parts_right = fields.Char(
        compute="_compute_parts_right", store=True,
        help="Ordering / matching cards: the parts placed right (slots, or left labels), e.g. « 0,2 ».")
    corrected = fields.Boolean(
        help="Ordering / matching cards: after this miss the learner corrected the card on the spot "
             "(not scored).")
    correction_ms = fields.Integer("Correction (ms)", help="Silent: from the miss to the corrected check.")
    correction_shown = fields.Boolean("Answer shown", help="He tapped « Montre-moi » before correcting.")
    hint_used = fields.Boolean()
    first_touch_ms = fields.Integer("First touch (ms)")
    submit_ms = fields.Integer("Submit (ms)")
    outlier = fields.Boolean(compute="_compute_outlier", store=True)
    client_ts = fields.Datetime("On the device", required=True, default=fields.Datetime.now)
    received_at = fields.Datetime(default=fields.Datetime.now, required=True)
    client_uuid = fields.Char(index=True)

    _client_uuid_unique = models.Constraint("unique(session_id, client_uuid)", "An attempt is stored once.")
    _timings_positive = models.Constraint(
        "check(first_touch_ms >= 0 and submit_ms >= 0)", "Timings are positive.")
    _correction_positive = models.Constraint("check(correction_ms >= 0)", "Timings are positive.")

    @api.depends("item_id", "given", "shown_answer")
    def _compute_correct(self):
        """Against the version shown (task 135); attempts from before versions existed have
        no shown answer and keep the item's."""
        for a in self:
            if not a.item_id:
                a.correct = False
            elif a.shown_answer:
                a.correct = a.item_id._check_shown(a.shown_answer, a.given)
            else:
                a.correct = a.item_id._is_correct(a.given)

    @api.depends("item_id", "given", "shown_answer")
    def _compute_parts_right(self):
        for a in self:
            if a.item_id.answer_mode in gen_core.BOARD_MODES:
                parts = a.item_id._parts_right(a.shown_answer or a.item_id.answer, a.given)
                a.parts_right = ",".join(str(i) for i in parts)
            else:
                a.parts_right = False

    @api.depends("first_touch_ms", "submit_ms", "session_id.company_id.practice_outlier_ms")
    def _compute_outlier(self):
        for a in self:
            bound = a.session_id.company_id.practice_outlier_ms or 120000
            a.outlier = a.first_touch_ms > bound or a.submit_ms > bound


class PracticeSessionAutoUnlock(models.Model):
    _inherit = "homeschool.practice.session"

    def _after_finish(self, events):
        res = super()._after_finish(events)
        units = self.sudo().attempt_ids.item_id.unit_id
        opened = units._unlocked_for(self.student_id)._auto_unlock_next(self.student_id)
        if opened:
            events.setdefault("units_unlocked", []).extend(opened.ids)
        return res
