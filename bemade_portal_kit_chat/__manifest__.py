# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
{
    'name': 'Bemade Portal Kit: Chat',
    'version': '19.0.1.7.0',
    'category': 'Website/Portal',
    'summary': 'Portal conversations on Discuss: direct chats and managed announcement groups, '
               'a floating window and e-mail notices each user chooses.',
    'description': """
Bemade Portal Kit: Chat
=======================

Conversations between PEOPLE (not records) in the portal app, stored as
native Discuss channels:

* a direct chat is a ``discuss.channel`` of type ``chat`` (one per pair:
  portal and portal, or portal and internal), made by
  ``_get_or_create_chat``;
* a managed group is a ``group`` channel the consumer keeps in sync
  (membership only: no self-join, no ``group_public_id``), for
  announcements: its posters post, its readers may only reply to a message.

Internal users see whatever vanilla Discuss shows them (they find every
portal user in « start a conversation » and in the invite dialog, and the
avatar card's « Send message » works for portal users). The PORTAL UI talks
only to the kit routes below, which return only what the viewer may see.

The chat is OFF until a consumer turns it on. Who may talk to whom is the
consumer's policy (hooks); the kit does not force any rule.

Hooks (``portal.kit``, extend with ``super()``)
-----------------------------------------------
* ``_pk_chat_enabled(app)``: the chat is on for ``app``. Default: the
  app's registration ``_pk_apps()[app]['chat']`` (``'chat': True``).
* ``_pk_chat_contacts(user)``: the partners ``user`` may START a direct
  chat with (the picker of « New conversation », ``/my/app/chat/start``).
  Per user, never cached. Default: nobody.
* ``_pk_chat_managed_channels()``: ``[{'key': 'team-12', 'name': 'Team
  parents', 'app': 'myapp', 'members': {partner_id: 'poster' |
  'reader'}}]``, optionally ``'closed': True`` and ``'closed_label'``
  (version 1.2, below). Data, never cached; read with
  ``pk_chat_managed_channels(app)``.
* ``_pk_chat_check_post(channel, parent)`` (version 1.5): refuse a post
  (a ``comment`` by the env's user, in any channel, ``parent`` the replied
  message or empty) by raising
  ``odoo.addons.bemade_portal_kit_chat.exceptions.PkChatRefused`` with an
  already-translated message for the poster. It runs on every route (the
  kit's, Discuss's ``/mail/message/post``, ``message_post``), after the
  kit's own rules, never for the superuser. Default: nothing.

Managed channels
----------------
``portal.kit._pk_chat_sync(key=None)`` (public, idempotent) makes the
database match the hook: it creates or renames the group channel of each
key (``discuss.channel.pk_managed_key``, unique), adds and removes members
and sets their role (``discuss.channel.member.pk_role``). It is SILENT: no
« joined » / « invited » posts (the core's ``post_joined_message=False``
path), and a new member starts with the history read and never e-mailed.
A channel whose key the hook no longer returns is archived, never deleted.
A nightly cron runs it; a consumer calls it when its data changes (with
``key`` for one channel). Its memberships are the sync's alone (version
1.6.2): Discuss never joins anyone to a managed group or to a sub-channel
of one (posting, typing, « Join »; Odoo 19.0 joins a post's author since
243f5a4cb4). A non-member internal user still posts there; mute, call and
notification settings on that group answer « not found » to them.

Roles: a ``poster`` posts; a ``reader`` may only REPLY (a ``comment``
whose parent is a message of the same channel). The rule is on the models,
by uid, so it holds on every route (``message_post``, a raw
``mail.message.create``; version 1.3: Discuss's routes are closed to
readers). Posters and internal users are
unrestricted; reactions stay allowed; authors' names are always shown.
A reader never sees the member list in the portal; a poster does.

Gates on the core (minimal; internal users unchanged)
-----------------------------------------------------
* ``/chat/<id>/<uuid>`` never joins a managed channel;
* ``/discuss/channel/<id>`` sends a share member of a chat / group to the
  kit's conversation page (a managed channel: 404 while the chat is off);
* a share user cannot start or join a call (``_rtc_join_call``);
* a share user cannot create a chat through Discuss
  (``_get_or_create_chat``): the kit route does, after the contacts check;
* Discuss's own mention / ``@everyone`` e-mail to share partners is dropped
  in chats and groups: their e-mails follow the kit's preferences only.

Routes (``auth='user'``, JSON, member check; 404 while the chat is off)
-----------------------------------------------------------------------
``GET /my/app/chat/conversations`` (``{conversations: [{id, kind, title,
avatar_url, preview, author_is_me, when, unread}], can_start}``, the latest
activity first; ``can_start``, version 1.4: the viewer has at least one
contact),
``GET /my/app/chat/<id>/messages?before=&after=&limit=`` (comment messages
only: ``{id, author_name, author_avatar_url, body_html, when, own, parent,
can_reply}``; ``members`` for a poster only, never a count for a reader),
``POST /my/app/chat/<id>/post`` (``body`` plain text, ``parent_id``;
version 1.5: refused with 403 ``{error: 'closed', message: <closed
label>}``, 422 ``{error: 'refused', message}`` for a ``PkChatRefused``,
whose text is the only refusal text ever sent, else 403 ``{error:
'forbidden'}`` with no message),
``POST /my/app/chat/<id>/read``, ``GET /my/app/chat/contacts?q=``
(``{contacts, more}``: the first 30 matches, alphabetical; version 1.5.1:
``more`` says more contacts match),
``POST /my/app/chat/start`` (``partner_id``; 403 unless a contact),
``GET /my/app/chat/unread`` (``{count, latest}``, version 1.7), the avatars
``/my/app/chat/<id>/avatar[/<partner_id>]`` and the pages
``/my/app/conversations`` and ``/my/app/conversations/<id>`` (the
e-mails' links). No e-mail or phone in any payload. Dates in the viewer's
time zone: the time today, « Yesterday », the weekday within the week,
else day and month (and year).

Portal UI
---------
The app bar's bubble (``data-pk-chat-bubble``: the unread badge, the
conversations, « New conversation » with the kit's picker; version 1.4:
the button shows only when ``can_start`` is true, so a user without
contacts never opens an empty picker) and ONE
floating window (``data-pk-chat-window``; docked bottom-right from 992 px,
a full-screen sheet below; it follows the user from page to page through
``sessionStorage``). A reader of a managed channel has no composer: each
message has « Reply ». Enter sends on a laptop (Shift+Enter: a new line).
A refused send keeps the draft and toasts why (version 1.5): the
consumer's reason, the closed label, else a generic error.

The block ``bemade_portal_kit_chat.pk_conversation`` shows the same thread
inline on any kit page::

    <t t-call="bemade_portal_kit_chat.pk_conversation">
        <t t-set="channel_id" t-value="channel.id"/>   <!-- or partner_id -->
    </t>

Live updates: Odoo's ``bus_service`` (started by the bubble) only signals
« channel X changed »; the client refetches from the kit routes. Without
the bus, a 20 s poll (backoff, paused while the tab is hidden). Version
1.5.1: the server rebuilds the bus's subscriptions only when the client
asks, so the bubble re-subscribes (``forceUpdateChannels``) when the user
joins a conversation (``discuss.channel/joined``, or the
``mail.record/insert`` of a new chat) and after « New conversation »
starts one: a conversation created while a page is open updates live on
both sides. A reader still gets only ``(group, "pk_reader")``.

« New conversation »'s picker (version 1.5.1) searches every contact on
the server as the user types (debounced; only the latest answer shows),
and says « More contacts exist: refine your search. » when the 30 shown
are not all.

E-mails (kit 1.17 notification preferences)
-------------------------------------------
Kinds: ``chat.direct`` (« Direct messages », default each), and in groups
``chat.announcement`` (« Group announcements ») and ``chat.reply``
(« Replies in groups »), default daily digest. Internal users: off by
default (they have Discuss). « Each »: one e-mail per conversation, at most
every 5 minutes, for messages unread for 10 minutes; « Digest »: one
e-mail at 07:00 in the user's time zone, once per day, listing the unread
conversations; « Never »: nothing.

A consumer's own e-mail can carry the digest (version 1.6), e.g. one
morning e-mail per user. The kit's digest cron runs hourly and sends at the
first run at or after 07:00 in the user's time zone (else the company's),
once per day, unless the user is held. On ``portal.kit``:

* ``_pk_chat_digest_held(user, now)`` (hook, extend with ``super()``):
  True = « I carry this user's digest today, or have not decided yet »;
  the kit skips the user on that run WITHOUT marking them and asks again
  at the next hourly run. ``now``: the run's naive UTC time. Default False;
* ``pk_chat_digest_rows(user, text=True)``: ``[{title, count, author,
  excerpt, url}]``, exactly the rows the kit's digest would list now, in
  the user's language (« digest » kinds only, the closed-channel rule and
  the reader alias applied); ``text=False`` leaves out ``excerpt``, so no
  message text is copied into your e-mail;
* ``pk_chat_digest_done(user, now=None)``: the user's digest is done for
  their local today; the kit sends nothing more that day;
* the template ``bemade_portal_kit_chat.pk_chat_digest_section``
  (``t-call`` with ``rows``): the kit's rows table without the e-mail
  chrome (a row without excerpt shows no text). The kit's digest e-mail
  uses it.

The contract: hold while your own send is pending; call ``done`` after
your e-mail has carried the rows; stop holding if you will not send that
day, and the kit's digest goes out at its next run. A consumer that sends
before 07:00 calls ``done`` and the kit never sends; one that sends later
holds until then. A user you hold, and never release nor mark done, gets
NO chat digest: that is the consumer's responsibility.

New-message alerts (version 1.7)
--------------------------------
While the app is open, a new message from someone else (the unread count
rises; the page's first count is only a baseline) plays a short chime and
toasts « New message from X » (a group's name as the title) whose
« Open » button opens the conversation. ``/my/app/chat/unread`` answers
``latest``: ``{channel_id, message_id, author_name, title, kind}``, the
newest unread comment by someone else (a reader sees the alias), or null.
The user's own messages are silent; the conversation on screen (the window,
not minimised, or an inline block) only refreshes, with a softer chime; a
hidden tab gets nothing (the phone's push covers it); one alert per
message. The chime is synthesised with the Web Audio API (no audio file)
and plays only after the user's first tap, click or key on the page
(browser autoplay rules, iOS Safari included). The bubble's menu has the
switch « New message sound » (``res.users.pk_chat_sound``, on by default,
self-writeable, saved through the kit's ``/my/app/pref``); the toast shows
either way.

Closed managed channels (version 1.2)
-------------------------------------
A spec with ``'closed': True`` is an ended conversation: the sync keeps
the channel active with its members (``discuss.channel.pk_closed``), so it
stays listed and its history reads, but NOBODY may write in it any more:
no post, reply, edit, delete, sub-thread or call, for portal posters,
readers and internal users alike, on every route (the kit's, Discuss's
``/mail/message/post`` and ``/mail/message/update_content``, a raw
``mail.message.create``, ``sudo()`` included); only the superuser
(``__system__``) still can. Refusal: « This conversation is closed. »
(the kit route, version 1.5: the closed label, which the window toasts).
Reactions stay allowed. ``'closed_label'`` (plain text) replaces the chip's
« Ended »; ``'closed': False`` (or no key) reopens it, silently both ways.

The portal lists closed conversations after the open ones, under « Ended
conversations », each with its chip; their thread has the chip and a note
instead of the composer. Discuss hides the composer (and « Reply »,
« Edit », « Pin », sub-threads, calls) and shows the chip next to the name.
Unread messages still count until opened. A message after the closing
notifies nobody (no e-mail, digest, inbox or push); the ones before keep
their notices.

Phone (version 1.1, kit 1.18)
-----------------------------
With ``bemade_portal_kit_pwa`` (Web Push from the installed app), each of
the three kinds has a phone switch (« On the phone », off by default)
beside its e-mail choice; turning the phone on (« Settings ›
Notifications », or the one-time banner after the user's first message)
switches it on for the three kinds. A share member is pushed only when the
chat is on for their app and the switch of THAT message's kind is on for
them (a reader: announcements and the replies in their own threads, as
for the e-mails). The notification opens ``/my/app/conversations/<id>``;
a group's title is its name and the author, never the members. A message
sent to the phone skips its 10-minute « each » e-mail
(``pk_pushed_message_id``); the daily digest still lists it. No registered
phone: nothing changes. Internal members keep Discuss's own push, payload
and all. The app icon's number is the unread count.

Readers' privacy (version 1.3)
------------------------------
In a managed group, a READER (a share user with the ``reader`` role) never
learns who the other members are, through any channel:

* the kit: another reader's message shows as ONE alias with a neutral
  avatar, everywhere a reader sees an author (the thread, a reply's quoted
  parent, each e-mail and the digest, the phone's title and icon); the
  avatar route refuses another reader's picture. The alias is the hook
  ``portal.kit._pk_chat_reader_alias(channel)`` (default « A member »,
  e.g. « A parent »). The reader's own messages and the posters' keep
  their names;
* Odoo's Discuss routes: the group (and its sub-threads) is invisible to
  its readers (global ``ir.rule``): ``/discuss/channel/members``,
  ``/messages``, ``/pinned_messages``, ``/attachments``, typing, read marks,
  join, sub-threads, ``/mail/thread/messages`` and ``/mail/message/post``
  answer 404, and ``/mail/data`` does not list it; the kit's routes are a
  reader's only way in (they reply through « Reply »);
* the ORM (call_kw): of the group's members a reader reads only their own
  row; the group and the other members' messages are unreadable;
  ``/who`` and ``/help`` are refused; a reader's message never mentions
  anyone (``partner_ids``, ``@everyone``);
* the websocket: a reader is subscribed to ``(group, "pk_reader")`` only,
  which carries a content-free ``pk_chat.ping`` ``{channel_id,
  message_id}`` per new message; seen, typing, reactions, edits, members,
  the count and calls reach the posters and staff only. The portal client
  refetches through the kit routes on that ping. A store built for a reader
  never carries the group's members, count, uuid or personas (a backstop).

Out of scope, by design: posters see the members (and their names in the
thread); internal users keep vanilla Discuss; family members who share a
commercial partner may still be mention-suggested (core partner rules); a
poster who writes someone's name, or mentions them, puts it in the body.
Odoo minor versions may add broadcasts: they reach the group's channel,
which readers no longer receive (at worst a reader misses a non-message
event).
""",
    'author': 'Bemade Inc.',
    'maintainers': ['dureposd'],
    'website': 'https://www.bemade.org',
    'license': 'LGPL-3',
    'depends': ['bemade_portal_kit', 'mail', 'bus'],
    'data': [
        'security/pk_chat_reader_rules.xml',
        'data/ir_cron.xml',
        'data/mail_templates.xml',
        'views/pk_chat_templates.xml',
    ],
    'assets': {
        # Task 5585: the kit's slim shell bundle (app pages only), with the
        # bus (its service and worker, as bus lists them in
        # web.assets_frontend): the bubble's live updates.
        'bemade_portal_kit.assets_shell': [
            'bus/static/src/*.js',
            'bus/static/src/services/**/*.js',
            ('remove', 'bus/static/src/services/assets_watchdog_service.js'),
            ('remove', 'bus/static/src/simple_notification_service.js'),
            'bus/static/src/workers/*',
            ('remove', 'bus/static/src/workers/bus_worker_script.js'),
            'bemade_portal_kit_chat/static/src/scss/pk_chat.scss',
            'bemade_portal_kit_chat/static/src/js/pk_chat_push_prompt.js',
            'bemade_portal_kit_chat/static/src/js/pk_chat_client.js',
            'bemade_portal_kit_chat/static/src/js/pk_chat_chime.js',
            'bemade_portal_kit_chat/static/src/js/pk_chat_window.js',
            'bemade_portal_kit_chat/static/src/js/pk_chat_bubble.js',
        ],
        'web.assets_backend': [
            'bemade_portal_kit_chat/static/src/backend/pk_chat_portal_partners.js',
            'bemade_portal_kit_chat/static/src/backend/pk_chat_palette.js',
            'bemade_portal_kit_chat/static/src/backend/pk_chat_avatar_card.xml',
            'bemade_portal_kit_chat/static/src/backend/pk_chat_closed.js',
            'bemade_portal_kit_chat/static/src/backend/pk_chat_closed.xml',
        ],
        'web.assets_unit_tests_setup': [
            'bemade_portal_kit_chat/static/src/js/pk_chat_push_prompt.js',
            'bemade_portal_kit_chat/static/src/js/pk_chat_client.js',
            'bemade_portal_kit_chat/static/src/js/pk_chat_chime.js',
            'bemade_portal_kit_chat/static/src/js/pk_chat_window.js',
            'bemade_portal_kit_chat/static/src/js/pk_chat_bubble.js',
            'bemade_portal_kit_chat/static/src/backend/pk_chat_portal_partners.js',
        ],
        'web.assets_unit_tests': [
            'bemade_portal_kit_chat/static/tests/*.test.js',
        ],
        'web.assets_tests': [
            'bemade_portal_kit_chat/static/tests/tours/*.js',
        ],
    },
    'pre_init_hook': 'pre_init_hook',
    'installable': True,
    'application': False,
}
