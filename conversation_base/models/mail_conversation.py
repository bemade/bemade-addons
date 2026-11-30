import ast
from datetime import datetime, timezone

from markupsafe import Markup

from odoo import _, api, fields, models, tools
from odoo.exceptions import AccessError, MissingError, UserError
from odoo.tools.mail import html_to_inner_content

from ..tools import mime

SNIPPET_LENGTH = 160
TRIAGE_LIST_LIMIT = 3


class MailConversation(models.Model):
    """A first-class conversation: the triage unit. Independent of any
    single business record -- see ``mail.conversation.link`` for the
    reified, many-to-many relationship to the records a conversation is
    about.

    Owns its messages the ordinary Odoo way (``mail.message.model ==
    'mail.conversation'``, ``res_id == conversation.id``) via
    ``mail.thread``.
    """

    _name = "mail.conversation"
    _description = "Conversation"
    _inherit = [
        "mail.thread",
        "mail.activity.mixin",
        "mail.alias.mixin",
    ]
    _order = "last_message_date desc, id desc"

    name = fields.Char(
        required=True,
        tracking=True,
        help="The conversation's subject/title, used for triage. There is "
        "deliberately no separate 'subject' field: per-message subjects "
        "stay native on mail.message.",
    )
    state = fields.Selection(
        [
            ("open", "Open"),
            ("snoozed", "Snoozed"),
            ("waiting", "Waiting"),
            ("done", "Done"),
        ],
        default="open",
        required=True,
        tracking=True,
    )
    user_id = fields.Many2one(
        "res.users",
        string="Assignee",
        tracking=True,
    )
    team_id = fields.Many2one(
        "mail.conversation.team",
        tracking=True,
    )
    tag_ids = fields.Many2many(
        "mail.conversation.tag",
        "mail_conversation_tag_rel",
        "conversation_id",
        "tag_id",
        string="Tags",
    )
    primary_transport_id = fields.Many2one(
        "conversation.transport",
        help="Soft default transport for this conversation's outbound "
        "replies; individual messages may carry their own transport_id.",
    )
    quiet_email_ingest = fields.Boolean(
        compute="_compute_quiet_email_ingest",
        store=True,
        readonly=False,
        tracking=True,
        help="Messages arriving by email are recorded on the conversation "
        "without in-app alerts (no inbox entry, pop-up or push). Seeded "
        "from the team's default; changing the team re-seeds it.",
    )
    link_ids = fields.One2many(
        "mail.conversation.link",
        "conversation_id",
        string="Linked Records",
    )
    participant_ids = fields.One2many(
        "mail.conversation.participant",
        "conversation_id",
        string="Participants",
    )
    member_ids = fields.One2many(
        "mail.conversation.member",
        "conversation_id",
        string="Members",
    )

    unassigned = fields.Boolean(
        compute="_compute_unassigned",
        store=True,
        index=True,
        help="No assignee. A team alone does not count as assigned.",
    )
    last_message_date = fields.Datetime(
        "Newest Activity",
        compute="_compute_triage_message_state",
        store=True,
        index=True,
        help="Date of the newest message that is real activity (tracking "
        "noise excluded), or the creation date if there is none.",
    )
    unanswered = fields.Boolean(
        compute="_compute_triage_message_state",
        store=True,
        index=True,
        help="An inbound message arrived after the last answer. Independent "
        "of the conversation state.",
    )
    unanswered_since = fields.Datetime(
        compute="_compute_triage_message_state",
        store=True,
        help="Date of the first inbound message after the last answer.",
    )

    last_message_snippet = fields.Char(
        compute="_compute_triage_message_state",
        store=True,
        help="Plain-text preview of the newest message that is real "
        "activity (same classification as the other triage facets).",
    )

    # Row data for the triage list. Non-stored: they depend on who is
    # looking (access rights) or on other models' live state.
    triage_channel = fields.Char(
        compute="_compute_triage_channel",
        help="Provider of the transport the conversation last used; "
        "'internal' when there is none.",
    )
    triage_participants = fields.Json(compute="_compute_triage_participants")
    triage_links = fields.Json(compute="_compute_triage_links")

    # Per-user state, read off the current user's member row.
    my_unread = fields.Boolean(
        compute="_compute_my_state",
        search="_search_my_unread",
        string="Unread by me",
    )
    my_snoozed = fields.Boolean(
        compute="_compute_my_state",
        search="_search_my_snoozed",
        string="Snoozed by me",
    )
    my_hidden = fields.Boolean(
        compute="_compute_my_state",
        search="_search_my_hidden",
        string="Hidden by me",
    )
    my_in_list = fields.Boolean(
        compute="_compute_my_state",
        search="_search_my_in_list",
        string="In my list",
    )
    my_snooze_until = fields.Datetime(
        compute="_compute_my_state",
        string="Snoozed until",
    )

    # ------------------------------------------------------------
    # Triage facets
    # ------------------------------------------------------------

    @api.depends("user_id")
    def _compute_unassigned(self):
        for rec in self:
            rec.unassigned = not rec.user_id

    def _triage_message_kind(self, message):
        """Classify a message for triage: ``False`` (excluded: system
        noise or tracking-only), ``"inbound"``, ``"answer"`` (internal
        author and it went out via a transport / carries an external id)
        or ``"note"`` (internal chatter, never an answer).
        """
        # sudo: classification must not depend on the caller's read rights
        # (``tracking_value_ids`` is admin-only, ``user_ids`` is restricted).
        message = message.sudo()
        if message.message_type in ("user_notification", "auto_comment", "out_of_office"):
            return False
        if message.tracking_value_ids and tools.is_html_empty(message.body):
            return False
        author = message.author_id
        if author:
            internal = author == self.env.ref("base.partner_root") or bool(
                author.user_ids.filtered(lambda u: u.active and not u.share)
            )
        else:
            internal = False
        if not internal:
            return "inbound"
        if message.transport_id or message.external_id:
            return "answer"
        return "note"

    @api.depends(
        "create_date",
        "message_ids",
        "message_ids.date",
        "message_ids.author_id",
        "message_ids.message_type",
        "message_ids.transport_id",
        "message_ids.external_id",
        "message_ids.body",
        "message_ids.tracking_value_ids",
    )
    def _compute_triage_message_state(self):
        for rec in self:
            entries = []
            for message in rec.message_ids.sorted(lambda m: (m.date or fields.Datetime.now(), m.id)):
                kind = rec._triage_message_kind(message)
                if kind:
                    entries.append((message, kind))
            rec.last_message_date = (
                entries[-1][0].date
                if entries
                else (rec.create_date or fields.Datetime.now())
            )
            stretch = []
            for message, kind in entries:
                if kind == "answer":
                    stretch = []
                elif kind == "inbound":
                    stretch.append(message)
            rec.unanswered = bool(stretch)
            rec.unanswered_since = stretch[0].date if stretch else False
            rec.last_message_snippet = (
                rec._triage_snippet(entries[-1][0]) if entries else False
            )

    @api.model
    def _triage_snippet(self, message):
        """Whitespace-collapsed plain text of ``message``'s body, cut to
        about ``SNIPPET_LENGTH`` characters."""
        text = html_to_inner_content(message.sudo().body or "")
        text = " ".join(text.split())
        if len(text) > SNIPPET_LENGTH:
            text = text[:SNIPPET_LENGTH].rstrip() + "\u2026"
        return text or False

    def _message_post_after_hook(self, message, msg_values):
        res = super()._message_post_after_hook(message, msg_values)
        waiting = self.filtered(lambda r: r.state == "waiting")
        kind = self._triage_message_kind(message)
        if waiting and kind == "inbound":
            waiting.write({"state": "open"})
        if kind == "inbound":
            self._triage_mark_unread_for_inbound()
        return res

    def _triage_unread_recipients(self):
        """Users who should see this conversation as unread after an
        inbound message: the assignee, the team's internal members and
        everyone who already has a member row. A user who is filing the
        message themselves (context ``triage_unread_skip_user_id``) has just
        read it, so they are left out."""
        self.ensure_one()
        conversation = self.sudo()
        users = conversation.user_id | conversation.team_id.member_ids
        users = users.filtered(lambda u: u.active and not u.share)
        users |= conversation.member_ids.user_id
        skip_id = self.env.context.get("triage_unread_skip_user_id")
        return users.filtered(lambda u: u.id != skip_id) if skip_id else users

    def _triage_mark_unread_for_inbound(self):
        """Flag the conversation unread for its recipients. Touches only
        ``unread``: ``is_handled``, ``snooze_until`` and the conversation
        ``state`` are never changed, so a hidden conversation stays hidden
        but can be found again through the Unread filter."""
        Member = self.env["mail.conversation.member"].sudo()
        for conversation in self:
            users = conversation._triage_unread_recipients()
            if not users:
                continue
            members = Member._get_or_create_for(conversation, users)
            members.filtered(lambda m: not m.unread).write({"unread": True})

    # ------------------------------------------------------------
    # Row data for the triage list
    # ------------------------------------------------------------

    @api.depends("primary_transport_id.provider", "message_ids.transport_id")
    def _compute_triage_channel(self):
        for rec in self:
            conversation = rec.sudo()
            message = self.env["mail.message"].sudo().search(
                [
                    ("model", "=", rec._name),
                    ("res_id", "=", rec.id),
                    ("transport_id", "!=", False),
                ],
                order="id desc",
                limit=1,
            )
            transport = message.transport_id or conversation.primary_transport_id
            rec.triage_channel = transport.provider or "internal"

    @api.depends("participant_ids", "participant_ids.partner_id")
    def _compute_triage_participants(self):
        for rec in self:
            participants = rec.participant_ids
            items = []
            for participant in participants[:TRIAGE_LIST_LIMIT]:
                name = participant.partner_id.display_name or participant.email or ""
                items.append(
                    {
                        "partner_id": participant.partner_id.id or False,
                        "name": name,
                        "email": participant.email or False,
                        "initials": self._triage_initials(name),
                    }
                )
            rec.triage_participants = {
                "items": items,
                "extra": max(len(participants) - TRIAGE_LIST_LIMIT, 0),
            }

    @api.model
    def _triage_initials(self, name):
        words = [w for w in (name or "").replace("@", " ").replace(".", " ").split() if w]
        return "".join(w[0] for w in words[:2]).upper() or "?"

    @api.depends("link_ids")
    def _compute_triage_links(self):
        for rec in self:
            items = []
            extra = 0
            for link in rec.link_ids:
                item = rec._triage_link_item(link)
                if not item:
                    continue
                if len(items) < TRIAGE_LIST_LIMIT:
                    items.append(item)
                else:
                    extra += 1
            rec.triage_links = {"items": items, "extra": extra}

    def _triage_link_item(self, link):
        """One chip for ``link`` or ``None``. The linked record's name is
        only disclosed when the current user can read it; nothing here
        may raise."""
        try:
            link = link.sudo()
            if link.res_model not in self.env:
                return None
            record = self.env[link.res_model].browse(link.res_id).exists()
            if not record:
                return None
            if record.has_access("read"):
                return {
                    "res_model": link.res_model,
                    "res_id": link.res_id,
                    "name": record.display_name,
                    "restricted": False,
                }
            return {
                "res_model": link.res_model,
                "res_id": link.res_id,
                "name": False,
                "restricted": True,
            }
        except (AccessError, MissingError):
            return {
                "res_model": False,
                "res_id": False,
                "name": False,
                "restricted": True,
            }

    # ------------------------------------------------------------
    # Per-user state (the current user's member row)
    # ------------------------------------------------------------

    @api.depends_context("uid")
    @api.depends(
        "member_ids.user_id",
        "member_ids.is_handled",
        "member_ids.unread",
        "member_ids.snooze_until",
    )
    def _compute_my_state(self):
        now = fields.Datetime.now()
        for rec in self:
            member = rec.sudo().member_ids.filtered(lambda m: m.user_id == self.env.user)[:1]
            snoozed = bool(
                member and member.snooze_until and member.snooze_until > now
            )
            rec.my_unread = bool(member and member.unread)
            rec.my_snoozed = snoozed
            rec.my_hidden = bool(member and member.is_handled and not snoozed)
            rec.my_snooze_until = member.snooze_until if snoozed else False
            rec.my_in_list = not (member and (member.is_handled or snoozed))

    def _my_member_domain(self, *conditions):
        return [
            (
                "member_ids",
                "any",
                [("user_id", "=", self.env.uid), *conditions],
            )
        ]

    def _search_flag(self, operator, value, positive, negative):
        """Domain for a boolean search: ``positive`` when the comparison
        asks for True, ``negative`` otherwise."""
        if operator not in ("=", "!="):
            raise UserError(_("Unsupported search operator."))
        return positive if (operator == "=") == bool(value) else negative

    def _search_my_unread(self, operator, value):
        match = self._my_member_domain(("unread", "=", True))
        return self._search_flag(
            operator, value, match, [("member_ids", "not any", match[0][2])]
        )

    def _search_my_snoozed(self, operator, value):
        match = self._my_member_domain(("snooze_until", ">", fields.Datetime.now()))
        return self._search_flag(
            operator, value, match, [("member_ids", "not any", match[0][2])]
        )

    def _search_my_hidden(self, operator, value):
        now = fields.Datetime.now()
        hidden = [
            ("user_id", "=", self.env.uid),
            ("is_handled", "=", True),
            "|",
            ("snooze_until", "=", False),
            ("snooze_until", "<=", now),
        ]
        return self._search_flag(
            operator,
            value,
            [("member_ids", "any", hidden)],
            [("member_ids", "not any", hidden)],
        )

    def _search_my_in_list(self, operator, value):
        now = fields.Datetime.now()
        out = [
            ("user_id", "=", self.env.uid),
            "|",
            ("is_handled", "=", True),
            ("snooze_until", ">", now),
        ]
        return self._search_flag(
            operator,
            value,
            [("member_ids", "not any", out)],
            [("member_ids", "any", out)],
        )

    @api.depends("team_id")
    def _compute_quiet_email_ingest(self):
        for conversation in self:
            conversation.quiet_email_ingest = conversation.team_id.quiet_email_ingest

    # ------------------------------------------------------------
    # Notification scope. This model is opted into
    # ``mail_notification_scope`` by shipped data, so only internal users are
    # ever notified, in-app. On top of that:
    #  * quiet email ingest drops even the in-app alerts for email-originated
    #    posts;
    #  * moving to Done clears everyone's unread inbox entries.
    # ------------------------------------------------------------

    def _notify_get_recipients(self, message, msg_vals=False, **kwargs):
        recipients_data = super()._notify_get_recipients(
            message, msg_vals=msg_vals, **kwargs
        )
        if not self.quiet_email_ingest:
            return recipients_data
        message_type = (
            msg_vals["message_type"]
            if msg_vals and "message_type" in msg_vals
            else message.sudo().message_type
        )
        if message_type == "email":
            return []
        return recipients_data

    def write(self, vals):
        newly_done = self.browse()
        if vals.get("state") == "done":
            newly_done = self.filtered(lambda c: c.state != "done")
        result = super().write(vals)
        if newly_done:
            newly_done._clear_needaction_notifications()
        return result

    def _clear_needaction_notifications(self):
        """Mark every partner's unread inbox notifications on the messages
        this conversation owns as read. Linked records' and
        reference-imported messages (other ``model``/``res_id``) are left
        alone.
        """
        notifications = (
            self.env["mail.notification"]
            .sudo()
            .search(
                [
                    ("mail_message_id.model", "=", self._name),
                    ("mail_message_id.res_id", "in", self.ids),
                    ("is_read", "=", False),
                ]
            )
        )
        if not notifications:
            return
        notifications.write({"is_read": True})
        for partner in notifications.res_partner_id:
            user = partner.user_ids[:1]
            if not user:
                continue
            message_ids = notifications.filtered(
                lambda n, partner=partner: n.res_partner_id == partner
            ).mail_message_id.ids
            user._bus_send(
                "mail.message/mark_as_read",
                {
                    "message_ids": message_ids,
                    "needaction_inbox_counter": partner._get_needaction_count(),
                },
            )

    # ------------------------------------------------------------
    # Mail Alias Mixin
    # ------------------------------------------------------------

    def _alias_get_creation_values(self):
        values = super()._alias_get_creation_values()
        values["alias_model_id"] = self.env["ir.model"]._get_id("mail.conversation")
        if self.id:
            values["alias_defaults"] = defaults = ast.literal_eval(
                self.alias_defaults or "{}"
            )
            if self.team_id:
                defaults["team_id"] = self.team_id.id
        return values

    # ------------------------------------------------------------
    # Gateway hygiene -- inbound mail creating/threading into a
    # conversation must populate participants, never followers (see
    # mail.conversation.participant docstring / project invariant).
    # ------------------------------------------------------------

    @api.model
    def message_new(self, msg_dict, custom_values=None):
        conversation = super().message_new(msg_dict, custom_values)
        conversation._sync_participants_from_msg_dict(msg_dict)
        return conversation

    def _sync_participants_from_msg_dict(self, msg_dict):
        """Build ``mail.conversation.participant`` rows from a gateway
        ``msg_dict`` (as produced by ``mail.thread.message_parse``/
        ``message_route``: comma-joined ``to_filtered``/``cc_filtered`` strings, a resolved
        ``author_id``). Used by ``message_new`` (real inbound via the
        alias) and by ``_route_via_alias`` (a captured stub routed through
        the gateway).
        """
        self.ensure_one()
        author_id = msg_dict.get("author_id")
        author_partner = (
            self.env["res.partner"].browse(author_id) if author_id else False
        )
        self._sync_participants(
            from_email=msg_dict.get("email_from") or msg_dict.get("from"),
            from_partner=author_partner,
            to_emails=tools.email_split(self._msg_dict_recipients(msg_dict, "to")),
            cc_emails=tools.email_split(self._msg_dict_recipients(msg_dict, "cc")),
        )

    @api.model
    def _msg_dict_recipients(self, msg_dict, key):
        """Comma-joined ``to``/``cc`` addresses of a gateway ``msg_dict``
        without the addresses of Odoo's own aliases (the team's own
        address): ``message_parse`` provides them as ``<key>_filtered``.
        The raw value is used only when that key is absent (a hand-built
        ``msg_dict``), not when it is present and empty -- empty means every
        recipient was an alias.
        """
        filtered = msg_dict.get(f"{key}_filtered")
        if filtered is None:
            filtered = msg_dict.get(key)
        return filtered or ""

    def _sync_participants_from_stub(self, stub):
        """Build ``mail.conversation.participant`` rows from a normalized
        transport stub (as produced by ``conversation.transport._normalize``:
        ``email_from``/``author``, ``to``/``cc`` as lists). Used when a
        human quiet-captures an inbox item (``_capture_stub``).
        """
        self.ensure_one()
        author_id = stub.get("author_id")
        author_partner = (
            self.env["res.partner"].browse(author_id) if author_id else False
        )
        to_emails, cc_emails = self._stub_recipients_without_aliases(stub)
        self._sync_participants(
            from_email=stub.get("email_from") or stub.get("author"),
            from_partner=author_partner,
            to_emails=to_emails,
            cc_emails=cc_emails,
        )

    def _stub_recipients_without_aliases(self, stub):
        """The ``to`` and ``cc`` addresses of a captured stub, as two lists,
        without those of Odoo's own mail aliases (a team inbox, a helpdesk
        alias), as the gateway path does through
        ``to_filtered``/``cc_filtered``. The aliases are looked up once, over
        To and Cc together, the way ``mail.thread.message_parse`` does, with
        the same ``mail.alias.domain`` helper.

        Only Odoo's own addresses are left out. For an alias with
        ``alias_incoming_local`` set, ``_find_aliases`` also matches on the
        local part alone, on any domain, when ``mail.catchall.domain.allowed``
        is unset; so an outside ``sales@customer.example`` would be dropped
        because some alias is called ``sales``. Its result is therefore kept
        only for the bounce, catchall and default-from addresses of an alias
        domain, and for addresses whose domain is one of the instance's alias
        domains.
        """
        to_emails = list(stub.get("to") or [])
        cc_emails = list(stub.get("cc") or [])
        AliasDomain = self.env["mail.alias.domain"].sudo()
        found = AliasDomain._find_aliases(
            tools.email_normalize_all(",".join(to_emails + cc_emails))
        )
        alias_emails = set()
        if found:
            alias_domains = AliasDomain.search([])
            own_domains = {name.lower() for name in alias_domains.mapped("name") if name}
            own_addresses = {
                email.lower()
                for email in alias_domains.mapped("bounce_email")
                + alias_domains.mapped("catchall_email")
                + alias_domains.mapped("default_from_email")
                if email
            }
            alias_emails = {
                email
                for email in found
                if email in own_addresses or email.rpartition("@")[2] in own_domains
            }

        def without_aliases(emails):
            return [
                email
                for email in emails
                if tools.email_normalize(email) not in alias_emails
            ]

        return without_aliases(to_emails), without_aliases(cc_emails)

    def _sync_participants(
        self, from_email=None, from_partner=None, to_emails=None, cc_emails=None
    ):
        """Correct-correspondent mapping (AC8): the From address/partner
        becomes the conversation's ``requester`` participant -- the actual
        correspondent/customer, never the acting/capturing user. To/Cc
        addresses are added as ``to``/``cc`` participants. Dedup and
        partner resolution both key off ``email_normalized``; never calls
        ``message_subscribe``.
        """
        self.ensure_one()
        Participant = self.env["mail.conversation.participant"]
        if from_email:
            partner = from_partner or self._find_partner_by_email(from_email)
            Participant._get_or_create(
                self, from_email, partner=partner, role="requester"
            )
        for email in to_emails or []:
            Participant._get_or_create(
                self, email, partner=self._find_partner_by_email(email), role="to"
            )
        for email in cc_emails or []:
            Participant._get_or_create(
                self, email, partner=self._find_partner_by_email(email), role="cc"
            )

    def _find_partner_by_email(self, email):
        normalized = tools.email_normalize(email)
        if not normalized:
            return self.env["res.partner"]
        return (
            self.env["res.partner"]
            .sudo()
            .search([("email_normalized", "=", normalized)], limit=1)
        )

    # ------------------------------------------------------------
    # Capture / GTD funnel (epic 03, task #3965). Quiet capture posts an
    # internal note (transport_id falsy) so no external party is
    # re-notified -- see the project's notification-safety invariant; the
    # generalized _notify_get_recipients override lands in epic 05 and is
    # deliberately NOT relied on here.
    # ------------------------------------------------------------

    @api.model
    def _capture_stub(self, transport, stub, mode="new", target=None):
        """Quiet-capture an inbox stub (a normalized envelope, as returned
        by ``transport._normalize``/``fetch_envelope``) into the hub,
        without persisting anything on the remote mailbox and without
        re-notifying the original recipients.

        :param transport: the ``conversation.transport`` the stub came
            from.
        :param dict stub: canonical envelope -- ``subject``, ``body``,
            ``email_from``/``author``, ``to``, ``cc``, ``external_id``,
            optionally ``author_id`` (a resolved ``res.partner`` id).
        :param str mode: ``'new'`` (default) creates a new conversation;
            ``'existing'`` threads into ``target`` (a ``mail.conversation``);
            ``'link'`` creates a new conversation and links it to ``target``
            (any business record) via ``mail.conversation.link``.
        :param target: see ``mode``.
        :return: the ``mail.conversation`` the stub was captured into.
        """
        if mode == "existing":
            if not target or target._name != "mail.conversation":
                raise UserError(
                    _("Pick an existing conversation to add this item to.")
                )
            conversation = target
            # Filing the same mail into the same conversation again adds
            # nothing: it is already there, files and all.
            if stub.get("message_id") and self.env["mail.message"].search_count(
                [
                    ("model", "=", self._name),
                    ("res_id", "=", conversation.id),
                    ("message_id", "=", stub["message_id"]),
                ]
            ):
                return conversation
        else:
            # mail_create_nolog: a captured conversation's timeline should
            # show the captured item, not Odoo's generic "Conversation
            # created" boilerplate on top of it. mail_create_nosubscribe:
            # quiet capture must not incidentally auto-follow the filing
            # user either -- conversation assignment is a deliberate
            # action (action_reassign), not a side effect of who happened
            # to triage the inbox.
            conversation = self.with_context(
                mail_create_nolog=True, mail_create_nosubscribe=True
            ).create(
                {
                    "name": stub.get("subject") or _("(no subject)"),
                    "primary_transport_id": transport.id,
                }
            )
            if mode == "link":
                if not target:
                    raise UserError(
                        _("Pick a record to link this captured item to.")
                    )
                self.env["mail.conversation.link"].create(
                    {
                        "conversation_id": conversation.id,
                        "res_model": target._name,
                        "res_id": target.id,
                        "reason": "manual",
                    }
                )

        conversation._sync_participants_from_stub(stub)

        post_kwargs = {
            # stub bodies come from transport._normalize(), already HTML
            # (or plaintext already escaped/converted via
            # odoo.tools.plaintext2html) -- wrap in Markup so
            # message_post doesn't re-escape it a second time.
            "body": Markup(stub.get("body") or ""),
            "subject": stub.get("subject"),
            "subtype_xmlid": "mail.mt_note",
        }
        # The mail's files are filed with it, as a mail received through
        # Odoo's gateway would carry them: ``cid`` ties an inline image to
        # its ``cid:`` reference in the body, which message_post rewrites
        # to the stored attachment.
        attachments = [
            (payload["filename"], payload["content"], {"cid": payload["cid"]})
            if payload.get("cid")
            else (payload["filename"], payload["content"])
            for payload in self._stub_attachment_payloads(transport, stub)
        ]
        if attachments:
            post_kwargs["attachments"] = attachments
        author_id = stub.get("author_id")
        if author_id:
            post_kwargs["author_id"] = author_id
        else:
            # No resolved partner: pass email_from so _message_compute_author
            # can look one up (or fall back to a bare-email author) instead
            # of raising -- passing author_id=False without an email_from
            # would otherwise be treated as "no author at all".
            post_kwargs["email_from"] = stub.get("email_from") or stub.get(
                "author"
            )
        # The user filing the item has just read it: the post must not
        # flag the conversation unread for them (everyone else still is).
        message = conversation.with_context(
            triage_unread_skip_user_id=self.env.uid
        ).message_post(**post_kwargs)
        # transport_id stays FALSY here by design: it is the model-contract
        # marker for "internal note" (mail.message docstring), and the
        # notification-safety invariant this quiet capture leans on is the
        # subtype (mt_note) + a falsy transport_id -- the generalized
        # _notify_get_recipients override that would make a non-falsy
        # transport_id safe too lands in epic 05, not here (see Risks in
        # the task design). external_id still records provenance/dedup;
        # conversation.primary_transport_id records which transport this
        # came from at the conversation level.
        # message_id records the captured email's real RFC822 Message-Id,
        # overwriting the one message_post just minted for an Odoo-native
        # message: it is what a correspondent's client quotes back in
        # In-Reply-To/References, so it is the only id an outbound reply
        # can thread against (see _imap_reply_headers). external_id keeps
        # holding the transport's own native id -- an IMAP UID, which is
        # meaningless outside that one mailbox -- for provenance and
        # capture-idempotency lookups.
        values = {
            "external_id": stub.get("external_id"),
            "message_id": stub.get("message_id") or message.message_id,
        }
        # A filed mail keeps the date it was SENT (the Date header), not the
        # moment it was filed. Missing/unparsable -> keep the filing time.
        sent_date = self._stub_sent_date(stub.get("date"))
        if sent_date:
            values["date"] = sent_date
        message.write(values)
        return conversation

    @api.model
    def _stub_attachment_payloads(self, transport, stub):
        """The files of the mail ``stub`` stands for, read from its
        transport. A stub without an ``external_id`` has no source to read
        them from."""
        external_id = stub.get("external_id")
        if not transport or not external_id:
            return []
        return transport._capture_attachment_payloads(external_id)

    @api.model
    def _stub_sent_date(self, value):
        """A stub ``date`` (aware/naive ``datetime`` or RFC822 string) as a
        naive-UTC ``datetime`` for ``mail.message.date``, or ``False``."""
        if value and isinstance(value, str):
            value = mime.parse_date(value)
        if not isinstance(value, datetime):
            return False
        if value.tzinfo is not None:
            value = value.astimezone(timezone.utc).replace(tzinfo=None)
        return value

    @api.model
    def _find_captured(self, transport, external_id):
        """Idempotent-capture lookup: has this transport's ``external_id``
        already been filed into a conversation? Captured notes carry a
        falsy ``transport_id`` by design (AC7/AC8's notify-safety marker),
        so provenance is matched on ``external_id`` + the conversation's
        ``primary_transport_id`` instead of ``mail.message.transport_id``.
        Returns an empty ``mail.conversation`` recordset if not found.
        """
        message = self.env["mail.message"].search(
            [("model", "=", self._name), ("external_id", "=", external_id)],
            limit=1,
        )
        if message and message.res_id:
            conversation = self.browse(message.res_id)
            if conversation.primary_transport_id == transport:
                return conversation
        return self.browse()

    @api.model
    def _capture_or_find(self, transport, external_id):
        """Fetch+normalize+capture ``external_id`` as a new conversation,
        unless it was already captured earlier -- then return that same
        conversation instead of filing a duplicate. Used by the inbox GTD
        actions (reply/forward/reassign/dismiss) so acting twice on the
        same inbox item never creates two conversations.
        """
        existing = self._find_captured(transport, external_id)
        if existing:
            return existing
        raw = transport._fetch(external_id)
        stub = transport._normalize(raw)
        return self._capture_stub(transport, stub, mode="new")

    def _all_participant_emails(self, roles=("to", "cc", "requester")):
        """Deduplicated participant emails for the given roles, in
        participant order. Used to build an explicit reply-all recipient
        list (roles including ``cc``) as distinct from a plain reply
        (``transport._send``'s own default recipients, to/requester only,
        when no explicit ``recipients`` are passed to ``action_reply``).
        """
        self.ensure_one()
        participants = self.participant_ids.filtered(
            lambda p: p.role in roles and p.email_normalized
        )
        return list(dict.fromkeys(participants.mapped("email_normalized")))

    @api.model
    def _route_via_alias(self, raw_rfc822, model="mail.conversation"):
        """Feed a raw RFC822 message (captured from a browsable transport)
        into the ordinary mail gateway (``mail.thread.message_process``) so
        alias-based routing and In-Reply-To/References threading fire
        exactly as they would for a real inbound -- the 'route through an
        alias' GTD action.
        """
        thread_id = self.env["mail.thread"].message_process(model, raw_rfc822)
        return self.browse(thread_id) if thread_id else self.browse()

    # ------------------------------------------------------------
    # GTD actions -- reply / forward / reassign / archive. Outbound
    # delivery always goes through the transport's explicit _send, never
    # Odoo's notification pipeline (notification-safety invariant).
    # ------------------------------------------------------------

    def _get_sendable_transport(self, transport=None):
        self.ensure_one()
        transport = transport or self.primary_transport_id
        if not transport or not transport.sendable:
            raise UserError(
                _("This conversation has no sendable transport configured.")
            )
        return transport

    def action_reply(
        self,
        body,
        recipients=None,
        transport=None,
        subtype_xmlid="mail.mt_comment",
        *,
        subject=None,
        cc=None,
        bcc=None,
        attachment_ids=None,
        reply_to_message=None,
    ):
        """Reply (or reply-all, when ``recipients`` includes the Cc
        participants) on this conversation's primary transport (or the
        explicit ``transport``). ``recipients``: optional explicit list of
        email strings; defaults to the transport's own recipient
        computation from the conversation's participants.

        ``subject``, ``cc``, ``bcc`` and ``attachment_ids`` are optional
        and additive: ``subject``/``attachment_ids`` are handed to
        ``message_post``; ``cc``/``bcc`` (lists of email strings) are
        passed on to ``transport._send`` only when set, so a transport
        implementing the older ``_send`` signature keeps working for every
        caller that does not use them.

        ``reply_to_message`` (a ``mail.message`` of this conversation)
        makes the reply an answer to that specific message: it is posted
        with it as ``parent_id`` and the transport threads the outgoing
        email against its RFC822 id instead of the default (the newest
        message the correspondent has seen).
        """
        self.ensure_one()
        transport = self._get_sendable_transport(transport)
        # body comes from the composer (rich-text HTML), not a plain
        # string to be escaped -- wrap in Markup to avoid a double-escape.
        post_kwargs = {"body": Markup(body or ""), "subtype_xmlid": subtype_xmlid}
        if subject:
            post_kwargs["subject"] = subject
        if attachment_ids:
            post_kwargs["attachment_ids"] = list(attachment_ids)
        if reply_to_message:
            post_kwargs["parent_id"] = reply_to_message.id
            transport = transport.with_context(
                conversation_reply_to_message_id=reply_to_message.id
            )
        message = self.message_post(**post_kwargs)
        message.write({"transport_id": transport.id})
        send_kwargs = {"recipients": recipients}
        if cc:
            send_kwargs["cc"] = cc
        if bcc:
            send_kwargs["bcc"] = bcc
        external_id = transport._send(self, message, **send_kwargs)
        if external_id:
            message.external_id = external_id
        return message

    def action_forward(self, body, to_emails, transport=None):
        """Forward-like-email: send to any address (partner or not),
        without requiring the recipient to already be a participant. This
        is a lightweight "compose + transport._send" action distinct from
        the conversation-level Forward shipped in epic 08
        (``mail_manual_routing_ux``) -- see task design notes.
        """
        self.ensure_one()
        transport = self._get_sendable_transport(transport)
        if isinstance(to_emails, str):
            to_emails = [to_emails]
        # An empty body is legitimate on a forward: the original alone
        # is the message.
        message = self.message_post(
            body=Markup(body or ""), subtype_xmlid="mail.mt_note"
        )
        message.write({"transport_id": transport.id})
        external_id = transport._send(self, message, recipients=to_emails)
        if external_id:
            message.external_id = external_id
        return message

    def _record_outbound(
        self,
        transport,
        subject,
        body,
        message_id,
        to_emails=None,
        cc_emails=None,
        attachment_ids=None,
    ):
        """Record a message that has ALREADY been sent over ``transport``
        (by ``_send_raw``) onto this conversation, without sending it a
        second time.

        The composer sends first and files second, because filing is
        optional: only the filed path reaches this, and by then the mail
        is on the wire. ``message_id`` is the id that actually went out,
        so a reply quoting it correlates back here.

        ``attachment_ids`` are the files that went out with it, so the
        filed conversation reads as what was actually sent rather than as
        a body whose "see attached" refers to nothing. They are re-homed
        onto this conversation first: ``message_post`` only re-points
        attachments that came from ``mail.compose.message`` or
        ``mail.scheduled.message``, so anything composed elsewhere would
        otherwise stay pointing at a record that is about to cease to
        exist.

        Bcc recipients are deliberately NOT recorded. Filing an exchange
        into a shared hub must not disclose who was blind-copied -- that
        is the one thing a Bcc promises.
        """
        self.ensure_one()
        attachments = self.env["ir.attachment"].browse(attachment_ids or [])
        if attachments:
            attachments.sudo().write({"res_model": self._name, "res_id": self.id})
        message = self.message_post(
            body=Markup(body or ""),
            subject=subject,
            subtype_xmlid="mail.mt_comment",
            attachment_ids=attachments.ids,
        )
        message.write(
            {
                "transport_id": transport.id,
                "message_id": message_id,
                "external_id": (message_id or "").strip("<>") or False,
            }
        )
        self._sync_participants(
            to_emails=list(to_emails or []), cc_emails=list(cc_emails or [])
        )
        return message

    def action_reassign(self, user=None, team=None):
        """Hand this conversation to a colleague and/or a team."""
        self.ensure_one()
        vals = {}
        if user is not None:
            vals["user_id"] = user.id if user else False
        if team is not None:
            vals["team_id"] = team.id if team else False
        if vals:
            self.write(vals)
        return True

    def action_archive(self):
        """Mark the conversation done -- the closest single-item
        equivalent to "archive" on the existing ``state`` field. The
        durable per-user 'handled' checkmark and bulk-archive UX are
        epic 04's (#3966) job.
        """
        self.write({"state": "done"})
        return True

    # ------------------------------------------------------------
    # Triage actions. Each one works on a selection (any number of
    # records) and either touches only the current user's member row or,
    # for Done / Reopen / Assign, the conversation's team-level fields
    # through the ordinary write path.
    # ------------------------------------------------------------

    def _triage_my_members(self):
        self.check_access("read")
        return self.env["mail.conversation.member"]._get_or_create_for(
            self, self.env.user
        )

    def action_triage_hide(self):
        """Take the conversations off *my* list. Nobody else is affected."""
        self._triage_my_members().write({"is_handled": True, "snooze_until": False})
        return True

    def action_triage_unhide(self):
        self._triage_my_members().write({"is_handled": False, "snooze_until": False})
        return True

    def action_triage_snooze(self, until):
        """Take the conversations off *my* list until ``until``; the
        resurface cron clears both flags once it has passed."""
        if isinstance(until, str):
            until = fields.Datetime.to_datetime(until)
        if not until or until <= fields.Datetime.now():
            raise UserError(_("Pick a snooze time in the future."))
        self._triage_my_members().write({"is_handled": True, "snooze_until": until})
        return True

    def action_triage_unsnooze(self):
        self._triage_my_members().write({"is_handled": False, "snooze_until": False})
        return True

    def action_triage_mark_read(self):
        """Mark the conversations read for *me*. Also what opening one in the
        form does: a user without a member row gets one (read), so later
        inbound messages flag them unread like everyone who opened it."""
        self._triage_my_members().filtered("unread").write({"unread": False})
        return True

    def action_triage_mark_unread(self):
        self._triage_my_members().write({"unread": True})
        return True

    def action_triage_done(self):
        """Close the conversations for everyone."""
        self.check_access("write")
        self.write({"state": "done"})
        return True

    def action_triage_reopen(self):
        self.check_access("write")
        self.write({"state": "open"})
        return True

    def action_triage_assign_me(self):
        self.check_access("write")
        for conversation in self:
            conversation.action_reassign(user=self.env.user)
        return True

    def _triage_wizard_action(self, model, name):
        self.check_access("read")
        return {
            "type": "ir.actions.act_window",
            "name": name,
            "res_model": model,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": {"default_conversation_ids": self.ids},
        }

    def action_triage_open_snooze_wizard(self):
        return self._triage_wizard_action(
            "mail.conversation.triage.snooze", _("Snooze")
        )

    def action_triage_open_assign_wizard(self):
        return self._triage_wizard_action(
            "mail.conversation.triage.assign", _("Assign")
        )
